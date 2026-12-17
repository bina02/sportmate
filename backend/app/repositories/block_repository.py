from collections.abc import Collection, Sequence

from sqlalchemy import BigInteger, Select, delete, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.domain.enums import ParticipationStatus
from app.models import Block, Participation, User
from app.repositories.account_key_repository import same_person

# A block is on the person, not only on the account. The row stays when the blocked
# account is deleted (only the blocker's own rows go with theirs), and every check
# below reads it through `same_person`: a new account that verified the same phone or
# LINE account as a blocked one is blocked too (docs/social.md#blocking).


def blocked_ids(user_id: int) -> Select[tuple[int]]:
    """Ids of the users this user has blocked, with every account of the same person."""
    people = same_person(select(Block.blocked_id).where(Block.blocker_id == user_id)).subquery()
    return select(people.c.member_id)


def accounts_of(user_ids: Select) -> Select[tuple[int]]:
    """These users and every account (deleted ones too) that shares a key with them."""
    people = same_person(user_ids).subquery()
    return select(people.c.member_id)


def blocker_ids(user_id: int) -> Select[tuple[int]]:
    """Ids of the users who have blocked this user, or an earlier account of theirs."""
    mine = accounts_of(select(literal(user_id, BigInteger).label("id")))
    return select(Block.blocker_id).where(Block.blocked_id.in_(mine))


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
        """Lift the block on the person: on this account and on their earlier ones."""
        accounts = accounts_of(select(literal(blocked_id, BigInteger).label("id")))
        await self._session.execute(
            delete(Block).where(Block.blocker_id == blocker_id, Block.blocked_id.in_(accounts))
        )

    async def exists_between(self, a: int, b: int) -> bool:
        """True when either of the two has blocked the other."""
        stmt = select(
            or_(
                literal(b, BigInteger).in_(blocked_ids(a)),
                literal(a, BigInteger).in_(blocked_ids(b)),
            )
        )
        return bool(await self._session.scalar(stmt))

    async def blockers_of(self, user_id: int, among: Collection[int]) -> set[int]:
        """Which of `among` have blocked `user_id`."""
        stmt = blocker_ids(user_id).where(Block.blocker_id.in_(among)).distinct()
        return set((await self._session.scalars(stmt)).all())

    async def blocked_among(self, user_id: int, among: Collection[int]) -> set[int]:
        """Which of `among` this user has blocked."""
        people = same_person(select(User.id).where(User.id.in_(among))).subquery()
        stmt = (
            select(people.c.owner_id)
            .join(Block, Block.blocked_id == people.c.member_id)
            .where(Block.blocker_id == user_id)
            .distinct()
        )
        return set((await self._session.scalars(stmt)).all())

    async def list_blocked(self, user_id: int) -> Sequence[User]:
        """Accounts that are not deleted, blocked directly or as a deleted one's successor."""
        people = same_person(select(Block.blocked_id).where(Block.blocker_id == user_id)).subquery()
        stmt = (
            select(User)
            .join(people, people.c.member_id == User.id)
            .join(
                Block,
                (Block.blocker_id == user_id) & (Block.blocked_id == people.c.owner_id),
            )
            .where(User.deleted_at.is_(None))
            .group_by(User.id)
            .options(lazyload(User.sports))
            .order_by(func.max(Block.created_at).desc(), User.id)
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
