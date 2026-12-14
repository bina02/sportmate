from collections.abc import Collection, Sequence

from sqlalchemy import Select, and_, delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.domain.enums import ParticipationStatus
from app.models import Block, Participation, User


def blocked_ids(user_id: int) -> Select[tuple[int]]:
    """Ids of the users this user has blocked."""
    return select(Block.blocked_id).where(Block.blocker_id == user_id)


class BlockRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, blocker_id: int, blocked_id: int) -> None:
        """Blocking someone twice is the same as blocking them once."""
        await self._session.execute(
            insert(Block)
            .values(blocker_id=blocker_id, blocked_id=blocked_id)
            .on_conflict_do_nothing()
        )

    async def remove(self, blocker_id: int, blocked_id: int) -> None:
        await self._session.execute(
            delete(Block).where(Block.blocker_id == blocker_id, Block.blocked_id == blocked_id)
        )

    async def exists_between(self, a: int, b: int) -> bool:
        """True when either of the two has blocked the other."""
        stmt = select(Block.blocker_id).where(
            or_(
                and_(Block.blocker_id == a, Block.blocked_id == b),
                and_(Block.blocker_id == b, Block.blocked_id == a),
            )
        )
        return (await self._session.execute(stmt.limit(1))).first() is not None

    async def blockers_of(self, user_id: int, among: Collection[int]) -> set[int]:
        """Which of `among` have blocked `user_id`."""
        stmt = select(Block.blocker_id).where(
            Block.blocked_id == user_id, Block.blocker_id.in_(among)
        )
        return set((await self._session.scalars(stmt)).all())

    async def blocked_among(self, user_id: int, among: Collection[int]) -> set[int]:
        """Which of `among` this user has blocked."""
        stmt = select(Block.blocked_id).where(
            Block.blocker_id == user_id, Block.blocked_id.in_(among)
        )
        return set((await self._session.scalars(stmt)).all())

    async def list_blocked(self, user_id: int) -> Sequence[User]:
        stmt = (
            select(User)
            .join(Block, Block.blocked_id == User.id)
            .where(Block.blocker_id == user_id)
            .options(lazyload(User.sports))
            .order_by(Block.created_at.desc(), User.id)
        )
        return (await self._session.scalars(stmt)).all()

    async def blocked_user_in_game(self, user_id: int, game_id: int) -> bool:
        """True when someone this user has blocked holds a seat in the game."""
        stmt = select(Participation.id).where(
            Participation.game_id == game_id,
            Participation.status == ParticipationStatus.JOINED,
            Participation.user_id.in_(blocked_ids(user_id)),
        )
        return (await self._session.execute(stmt.limit(1))).first() is not None
