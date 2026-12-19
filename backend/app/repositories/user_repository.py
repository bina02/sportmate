from collections.abc import Sequence

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import (
    Block,
    ConversationRead,
    Friendship,
    NotificationOutbox,
    PushSubscription,
    User,
    UserIdentity,
    UserPhoto,
    UserSport,
)
from app.repositories.block_repository import blocked_ids, blocker_ids


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: int, *, with_profile: bool = False) -> User | None:
        """An account that exists and has not been deleted.

        A deleted account keeps its row for the games and messages that point at it,
        but to everything that looks a user up (sign-in, profiles, friends, DMs) it is
        gone. `with_profile` also loads the sports and photos a profile shows.
        """
        if with_profile:
            user = await self._session.scalar(
                select(User)
                .where(User.id == user_id)
                .options(selectinload(User.sports), selectinload(User.photos))
            )
        else:
            user = await self._session.get(User, user_id)
        return None if user is None or user.is_deleted else user

    async def load_profile(self, user: User) -> User:
        """Load the sports and photos of a user already at hand, for a profile response.

        They are never loaded implicitly (`lazy="raise"`), so that the many requests
        that only need the user's own columns do not pay for them.
        """
        await self._session.refresh(user, ["sports", "photos"])
        return user

    async def load_photos(self, user: User) -> None:
        """Load (again) the photos of a user already at hand."""
        await self._session.refresh(user, ["photos"])

    async def get_by_email(self, email: str) -> User | None:
        # A deleted account has no email, so it is never found here.
        return await self._session.scalar(select(User).where(User.email == email))

    async def get_by_handle(self, handle: str) -> User | None:
        # A deleted account has no handle, so it is never found here.
        return await self._session.scalar(select(User).where(User.handle == handle))

    async def lock(self, user_id: int) -> None:
        """Hold the user's row until the transaction ends (`FOR NO KEY UPDATE`).

        The same lock `ScheduleRepository.lock` takes, so a deletion waits for, and
        then shuts out, any application that is putting this user into a game.
        """
        await self._session.execute(
            select(User.id).where(User.id == user_id).with_for_update(key_share=True)
        )

    def add(self, user: User) -> None:
        self._session.add(user)

    async def nickname_of(self, user_id: int) -> str:
        """The name shown for an account, deleted ones included (退会したユーザー)."""
        user = await self._session.get(User, user_id)
        assert user is not None
        return user.nickname

    async def count_photos_locked(self, user_id: int) -> int:
        """How many photos the user shows, counted under a lock on the user's row.

        `FOR UPDATE` until the transaction ends: two uploads at once must not both take
        the last place.
        """
        await self._session.execute(select(User.id).where(User.id == user_id).with_for_update())
        return await self._session.scalar(
            select(func.count()).select_from(UserPhoto).where(UserPhoto.user_id == user_id)
        )

    def add_photo(self, user_id: int, url: str) -> None:
        self._session.add(UserPhoto(user_id=user_id, url=url))

    async def search_by_nickname(self, text: str, viewer_id: int, limit: int) -> Sequence[User]:
        """Other users whose nickname contains `text`, minus blocks in either direction."""
        blocked = blocked_ids(viewer_id)
        blocked_by = blocker_ids(viewer_id)
        stmt = (
            select(User)
            .where(
                User.nickname.icontains(text, autoescape=True),
                User.id != viewer_id,
                User.deleted_at.is_(None),
                User.id.not_in(blocked),
                User.id.not_in(blocked_by),
            )
            .order_by(User.nickname, User.id)
            .limit(limit)
        )
        return (await self._session.scalars(stmt)).all()

    async def find_by_handle(self, handle: str, viewer_id: int) -> User | None:
        """The other user with exactly this handle, unless a block stands between the two."""
        stmt = select(User).where(
            User.handle == handle,
            User.id != viewer_id,
            User.id.not_in(blocked_ids(viewer_id)),
            User.id.not_in(blocker_ids(viewer_id)),
        )
        return await self._session.scalar(stmt)

    async def delete_links(self, user_id: int) -> None:
        """Delete the rows that tie a deleted account to people, devices and logins.

        Friendships, the blocks this account made, LINE/Google links (so the same
        LINE or Google account can sign up afresh), push devices, the notification
        inbox, read markers and sports. Games, results and messages stay, and so do
        blocks made on this account by others: they carry over to a new account of the
        same person (block_repository.py).
        """
        for stmt in (
            delete(Friendship).where(
                or_(Friendship.user_id == user_id, Friendship.friend_id == user_id)
            ),
            delete(Block).where(Block.blocker_id == user_id),
            delete(UserIdentity).where(UserIdentity.user_id == user_id),
            delete(PushSubscription).where(PushSubscription.user_id == user_id),
            delete(NotificationOutbox).where(NotificationOutbox.user_id == user_id),
            delete(ConversationRead).where(ConversationRead.user_id == user_id),
            delete(UserSport).where(UserSport.user_id == user_id),
        ):
            await self._session.execute(stmt.execution_options(synchronize_session=False))
