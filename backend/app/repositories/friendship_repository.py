from collections.abc import Collection, Sequence

from sqlalchemy import CompoundSelect, and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.domain.enums import FriendshipState, FriendshipStatus
from app.models import Friendship, User


def friend_ids(user_id: int) -> CompoundSelect:
    """Ids on the other side of the user's accepted friendships, whoever sent the request."""
    accepted = Friendship.status == FriendshipStatus.ACCEPTED
    sent = select(Friendship.friend_id.label("id")).where(Friendship.user_id == user_id, accepted)
    received = select(Friendship.user_id).where(Friendship.friend_id == user_id, accepted)
    return sent.union(received)


def _between(a: int, b: int):
    return or_(
        and_(Friendship.user_id == a, Friendship.friend_id == b),
        and_(Friendship.user_id == b, Friendship.friend_id == a),
    )


class FriendshipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def friend_ids_among(self, user_id: int, candidates: Collection[int]) -> set[int]:
        friends = friend_ids(user_id).subquery()
        stmt = select(friends.c.id).where(friends.c.id.in_(candidates))
        return set((await self._session.scalars(stmt)).all())

    async def list_friends(self, user_id: int) -> Sequence[User]:
        friends = friend_ids(user_id).subquery()
        stmt = (
            select(User)
            .join(friends, User.id == friends.c.id)
            .options(lazyload(User.sports))
            .order_by(User.nickname, User.id)
        )
        return (await self._session.scalars(stmt)).all()

    async def lock_pair(self, a: int, b: int) -> None:
        """Serialize changes between two users until the transaction ends.

        Requests crossing in opposite directions, or a request racing with a block,
        run one after the other. Rows are locked in id order so they cannot deadlock.
        """
        await self._session.execute(
            select(User.id)
            .where(User.id.in_([a, b]))
            .order_by(User.id)
            .with_for_update(key_share=True)
        )

    async def between(self, a: int, b: int) -> Friendship | None:
        """The request or friendship between two users, whoever sent it."""
        stmt = select(Friendship).where(_between(a, b)).execution_options(populate_existing=True)
        return await self._session.scalar(stmt)

    async def state(self, viewer_id: int, other_id: int) -> FriendshipState:
        row = await self.between(viewer_id, other_id)
        if row is None:
            return FriendshipState.NONE
        if row.status == FriendshipStatus.ACCEPTED:
            return FriendshipState.FRIENDS
        if row.user_id == viewer_id:
            return FriendshipState.REQUEST_SENT
        return FriendshipState.REQUEST_RECEIVED

    def add(self, user_id: int, friend_id: int) -> Friendship:
        row = Friendship(user_id=user_id, friend_id=friend_id, status=FriendshipStatus.PENDING)
        self._session.add(row)
        return row

    async def delete(self, row: Friendship) -> None:
        await self._session.delete(row)

    async def delete_between(self, a: int, b: int) -> None:
        await self._session.execute(delete(Friendship).where(_between(a, b)))

    async def incoming_requests(self, user_id: int) -> Sequence[User]:
        """Users whose request is waiting for this user's answer, newest first."""
        stmt = (
            select(User)
            .join(Friendship, Friendship.user_id == User.id)
            .where(Friendship.friend_id == user_id, Friendship.status == FriendshipStatus.PENDING)
            .options(lazyload(User.sports))
            .order_by(Friendship.created_at.desc(), User.id)
        )
        return (await self._session.scalars(stmt)).all()

    async def outgoing_requests(self, user_id: int) -> Sequence[User]:
        stmt = (
            select(User)
            .join(Friendship, Friendship.friend_id == User.id)
            .where(Friendship.user_id == user_id, Friendship.status == FriendshipStatus.PENDING)
            .options(lazyload(User.sports))
            .order_by(Friendship.created_at.desc(), User.id)
        )
        return (await self._session.scalars(stmt)).all()
