from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import BigInteger, String, func, literal, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import (
    RESTRICTING_SANCTIONS,
    FriendshipStatus,
    ParticipationStatus,
    ReportReason,
    ReportStatus,
    SanctionKind,
)
from app.models import (
    Friendship,
    Game,
    Message,
    Participation,
    Report,
    Sanction,
    User,
)
from app.repositories.account_key_repository import same_person
from app.repositories.block_repository import accounts_of

# Reports and sanctions are on the person, like blocks: every query reads them through
# `same_person`, so a new account that verified the phone (or LINE account) of a
# deleted one is held, suspended or banned along with it (docs/reports.md).


def _person(user_id: int):
    return accounts_of(select(literal(user_id, BigInteger).label("id")))


@dataclass(frozen=True)
class OpenCase:
    """A reported player with open reports, as the admin list shows them."""

    target: User
    open_reports: int
    reporters: int
    latest_at: datetime
    reasons: list[ReportReason]
    urgent: bool
    held: bool


class ReportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, report: Report) -> None:
        self._session.add(report)

    async def lock_target(self, user_id: int) -> None:
        """Serialise reports on one player until the transaction ends, so two reports
        landing together cannot both place a hold."""
        key = func.hashtextextended(f"report_target:{user_id}", 0)
        await self._session.execute(select(func.pg_advisory_xact_lock(key)))

    async def reported_since(self, reporter_id: int, target_id: int, since: datetime) -> bool:
        stmt = select(Report.id).where(
            Report.reporter_id == reporter_id,
            Report.target_id.in_(_person(target_id)),
            Report.created_at >= since,
        )
        return (await self._session.execute(stmt.limit(1))).first() is not None

    async def count_by_reporter_since(self, reporter_id: int, since: datetime) -> int:
        stmt = select(func.count()).where(
            Report.reporter_id == reporter_id, Report.created_at >= since
        )
        return int(await self._session.scalar(stmt) or 0)

    async def open_reporters(
        self, target_id: int, since: datetime, *, verified_only: bool
    ) -> list[int]:
        """Who reported this player in open reports since `since`, first report first."""
        stmt = (
            select(Report.reporter_id)
            .join(User, User.id == Report.reporter_id)
            .where(
                Report.target_id.in_(_person(target_id)),
                Report.status == ReportStatus.OPEN,
                Report.created_at >= since,
                User.deleted_at.is_(None),
            )
            .group_by(Report.reporter_id)
            .order_by(func.min(Report.created_at), Report.reporter_id)
        )
        if verified_only:
            stmt = stmt.where(User.identity_verified_at.is_not(None))
        return list((await self._session.scalars(stmt)).all())

    async def related_pairs(self, user_ids: Collection[int]) -> set[frozenset[int]]:
        """Pairs among `user_ids` that are friends or the same person (shared account key).

        Their reports count as one: friends could agree to report someone together.
        """
        if len(user_ids) < 2:
            return set()
        friends = select(Friendship.user_id, Friendship.friend_id).where(
            Friendship.status == FriendshipStatus.ACCEPTED,
            Friendship.user_id.in_(user_ids),
            Friendship.friend_id.in_(user_ids),
        )
        pairs = {frozenset(row) for row in (await self._session.execute(friends)).all()}
        people = same_person(select(User.id).where(User.id.in_(user_ids))).subquery()
        shared = select(people.c.owner_id, people.c.member_id).where(
            people.c.member_id.in_(user_ids), people.c.owner_id != people.c.member_id
        )
        pairs |= {frozenset(row) for row in (await self._session.execute(shared)).all()}
        return pairs

    async def open_cases(self) -> list[OpenCase]:
        """Players with open reports, most reporters first."""
        stmt = (
            select(
                Report.target_id,
                func.count(Report.id),
                func.count(func.distinct(Report.reporter_id)),
                func.max(Report.created_at),
                func.array_agg(func.distinct(Report.reason.cast(String))),
                func.bool_or(Report.urgent),
            )
            .where(Report.status == ReportStatus.OPEN)
            .group_by(Report.target_id)
        )
        rows = (await self._session.execute(stmt)).all()
        if not rows:
            return []
        ids = [row[0] for row in rows]
        users = {
            u.id: u for u in (await self._session.scalars(select(User).where(User.id.in_(ids))))
        }
        held = await self._held_among(ids)
        return [
            OpenCase(
                target=users[target_id],
                open_reports=count,
                reporters=reporters,
                latest_at=latest,
                reasons=sorted(ReportReason(r) for r in reasons),
                urgent=urgent,
                held=target_id in held,
            )
            for target_id, count, reporters, latest, reasons, urgent in rows
        ]

    async def _held_among(self, user_ids: Collection[int]) -> set[int]:
        stmt = select(Sanction.user_id).where(
            Sanction.user_id.in_(user_ids),
            Sanction.kind.in_(RESTRICTING_SANCTIONS),
            Sanction.lifted_at.is_(None),
        )
        return set((await self._session.scalars(stmt)).all())

    async def about(self, target_id: int) -> Sequence[Report]:
        """Every report on the person, newest first."""
        stmt = (
            select(Report)
            .where(Report.target_id.in_(_person(target_id)))
            .order_by(Report.created_at.desc(), Report.id.desc())
        )
        return (await self._session.scalars(stmt)).all()

    async def resolve_open(
        self,
        target_id: int,
        *,
        status: ReportStatus,
        admin_id: int,
        sanction_id: int | None,
        now: datetime,
    ) -> int:
        stmt = (
            update(Report)
            .where(Report.target_id.in_(_person(target_id)), Report.status == ReportStatus.OPEN)
            .values(status=status, resolved_at=now, resolved_by=admin_id, sanction_id=sanction_id)
        )
        result = await self._session.execute(stmt)
        return result.rowcount or 0

    async def users(self, user_ids: Collection[int]) -> dict[int, User]:
        if not user_ids:
            return {}
        stmt = select(User).where(User.id.in_(user_ids))
        return {u.id: u for u in (await self._session.scalars(stmt)).all()}

    async def messages_around(self, message_ids: Collection[int], *, context: int) -> dict:
        """For each reported message: it and up to `context` messages before and after
        it in the same conversation, oldest first."""
        out: dict[int, list[Message]] = {}
        for message_id in message_ids:
            message = await self._session.get(Message, message_id)
            if message is None:
                continue
            before = (
                select(Message)
                .where(Message.conversation_id == message.conversation_id, Message.id < message_id)
                .order_by(Message.id.desc())
                .limit(context)
            )
            after = (
                select(Message)
                .where(Message.conversation_id == message.conversation_id, Message.id > message_id)
                .order_by(Message.id)
                .limit(context)
            )
            rows = [
                *reversed((await self._session.scalars(before)).all()),
                message,
                *(await self._session.scalars(after)).all(),
            ]
            out[message_id] = rows
        return out

    async def games(self, game_ids: Collection[int]) -> dict[int, Game]:
        if not game_ids:
            return {}
        stmt = select(Game).where(Game.id.in_(game_ids))
        return {g.id: g for g in (await self._session.scalars(stmt)).all()}

    async def in_game(self, game_id: int, user_ids: Collection[int]) -> set[int]:
        """Which of `user_ids` host the game or ever applied to it."""
        players = select(Participation.user_id).where(
            Participation.game_id == game_id,
            Participation.user_id.in_(user_ids),
            Participation.status != ParticipationStatus.PENDING,
        )
        host = select(Game.host_id).where(Game.id == game_id, Game.host_id.in_(user_ids))
        stmt = players.union(host)
        return set((await self._session.scalars(stmt)).all())


class SanctionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, sanction: Sanction) -> None:
        self._session.add(sanction)

    async def restriction(self, user_id: int, now: datetime) -> Sanction | None:
        """The restricting sanction in force on the person, if any: a ban before a
        suspension or hold, then the one that lasts longest."""
        stmt = (
            select(Sanction)
            .where(
                Sanction.user_id.in_(_person(user_id)),
                Sanction.kind.in_(RESTRICTING_SANCTIONS),
                Sanction.lifted_at.is_(None),
                or_(Sanction.ends_at.is_(None), Sanction.ends_at > now),
            )
            .order_by(Sanction.ends_at.desc().nulls_first(), Sanction.id.desc())
            .limit(1)
        )
        return await self._session.scalar(stmt)

    async def history(self, user_id: int) -> Sequence[Sanction]:
        stmt = (
            select(Sanction)
            .where(Sanction.user_id.in_(_person(user_id)))
            .order_by(Sanction.created_at.desc(), Sanction.id.desc())
        )
        return (await self._session.scalars(stmt)).all()

    async def lift(self, user_id: int, now: datetime, *, holds_only: bool) -> None:
        """End the restricting sanctions in force on the person (only holds, or all)."""
        kinds = {k for k in RESTRICTING_SANCTIONS if not holds_only or k == SanctionKind.HOLD}
        stmt = (
            update(Sanction)
            .where(
                Sanction.user_id.in_(_person(user_id)),
                Sanction.kind.in_(kinds),
                Sanction.lifted_at.is_(None),
                or_(Sanction.ends_at.is_(None), Sanction.ends_at > now),
            )
            .values(lifted_at=now)
        )
        await self._session.execute(stmt)
