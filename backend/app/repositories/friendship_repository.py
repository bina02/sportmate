from collections.abc import Collection, Sequence

from sqlalchemy import CompoundSelect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.domain.enums import FriendshipStatus
from app.models import Friendship, User


def _friend_ids(user_id: int) -> CompoundSelect:
    """Ids on the other side of the user's accepted friendships, whoever sent the request."""
    accepted = Friendship.status == FriendshipStatus.ACCEPTED
    sent = select(Friendship.friend_id.label("id")).where(Friendship.user_id == user_id, accepted)
    received = select(Friendship.user_id).where(Friendship.friend_id == user_id, accepted)
    return sent.union(received)


class FriendshipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def friend_ids_among(self, user_id: int, candidates: Collection[int]) -> set[int]:
        friends = _friend_ids(user_id).subquery()
        stmt = select(friends.c.id).where(friends.c.id.in_(candidates))
        return set((await self._session.scalars(stmt)).all())

    async def list_friends(self, user_id: int) -> Sequence[User]:
        friends = _friend_ids(user_id).subquery()
        stmt = (
            select(User)
            .join(friends, User.id == friends.c.id)
            .options(lazyload(User.sports))
            .order_by(User.nickname, User.id)
        )
        return (await self._session.scalars(stmt)).all()
