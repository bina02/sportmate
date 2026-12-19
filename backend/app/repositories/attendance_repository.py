from collections.abc import Collection, Sequence
from datetime import date, datetime

from sqlalchemy import BigInteger, Date, Select, cast, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import Attendance, CheckInMethod, NotificationKind, ParticipationStatus
from app.domain.time import OKINAWA_TZ_NAME
from app.models import (
    AttendanceConfirmation,
    Game,
    NotificationOutbox,
    Participation,
    User,
)
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.account_key_repository import same_person
from app.repositories.block_repository import blocked_ids


class AttendanceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _same_person(user_id: int) -> Select:
        """Ids of the user's account and of every account that shares one of its keys."""
        person = same_person(select(literal(user_id, BigInteger).label("id"))).subquery()
        return select(person.c.member_id)

    async def record(
        self, game_id: int, confirmer_id: int, target_id: int, *, attended: bool
    ) -> None:
        """One statement per confirmer and target; saying it again replaces the answer."""
        stmt = insert(AttendanceConfirmation).values(
            game_id=game_id, confirmer_id=confirmer_id, target_id=target_id, attended=attended
        )
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["game_id", "confirmer_id", "target_id"],
                set_={"attended": stmt.excluded.attended},
            )
        )

    async def tallies(self, game_id: int) -> dict[int, tuple[int, int]]:
        """(vouches, disputes) per target user in the game."""
        vouches = func.count().filter(AttendanceConfirmation.attended)
        disputes = func.count().filter(~AttendanceConfirmation.attended)
        stmt = (
            select(AttendanceConfirmation.target_id, vouches, disputes)
            .where(AttendanceConfirmation.game_id == game_id)
            .group_by(AttendanceConfirmation.target_id)
        )
        return {target: (v, d) for target, v, d in await self._session.execute(stmt)}

    async def given_by(self, game_id: int, confirmer_id: int) -> dict[int, bool]:
        """What this player has said so far: target user id -> attended."""
        stmt = select(AttendanceConfirmation.target_id, AttendanceConfirmation.attended).where(
            AttendanceConfirmation.game_id == game_id,
            AttendanceConfirmation.confirmer_id == confirmer_id,
        )
        return {target: attended for target, attended in await self._session.execute(stmt)}

    async def peer_reliefs_since(
        self, user_ids: Collection[int], since: datetime
    ) -> dict[int, int]:
        """How often vouching made each user's attendance, in games starting after `since`."""
        # Counted across accounts that share a phone or LINE key (docs/phone-verification.md).
        person = same_person(select(User.id).where(User.id.in_(user_ids))).subquery()
        stmt = (
            select(person.c.owner_id, func.count())
            .select_from(person)
            .join(Participation, Participation.user_id == person.c.member_id)
            .join(Game, Game.id == Participation.game_id)
            .where(
                Participation.attendance == Attendance.ATTENDED,
                Participation.check_in_method == CheckInMethod.PEER,
                Game.starts_at >= since,
            )
            .group_by(person.c.owner_id)
        )
        return {user_id: count for user_id, count in await self._session.execute(stmt)}

    async def block_waivers_since(self, user_id: int, since: datetime) -> int:
        stmt = (
            select(func.count())
            .select_from(Participation)
            .join(Game, Game.id == Participation.game_id)
            .where(
                Participation.user_id.in_(self._same_person(user_id)),
                Participation.late_cancel_waived,
                Game.starts_at >= since,
            )
        )
        return await self._session.scalar(stmt)

    async def blocked_user_seated_after(self, user_id: int, game_id: int) -> bool:
        """True when a user this player blocked was seated after them and is still in.

        "After them" is known from the notification that was queued at that moment.
        """
        notified = select(NotificationOutbox.id).where(
            NotificationOutbox.user_id == user_id,
            NotificationOutbox.game_id == game_id,
            NotificationOutbox.kind == NotificationKind.BLOCKED_USER_JOINED,
        )
        still_in = select(Participation.id).where(
            Participation.user_id.in_(blocked_ids(user_id)),
            Participation.game_id == game_id,
            Participation.status == ParticipationStatus.JOINED,
        )
        stmt = select(notified.exists() & still_in.exists())
        return await self._session.scalar(stmt)

    async def game_ids_to_judge(self, ended_before: datetime) -> list[int]:
        """Games that took place and whose review period is over."""
        stmt = (
            select(Game.id)
            .where(Game.status.in_(LIVE_GAME_STATUSES), Game.ends_at <= ended_before)
            .order_by(Game.id)
        )
        return list((await self._session.scalars(stmt)).all())

    def _attended_by(self, user_id: int) -> Select:
        return (
            select()
            .select_from(Participation)
            .join(Game, Game.id == Participation.game_id)
            .where(
                Participation.user_id == user_id,
                # Leaving early is on the player's record, but they did play.
                Participation.attendance.in_([Attendance.ATTENDED, Attendance.LEFT_EARLY]),
            )
        )

    async def attended_between(
        self, user_id: int, ranges: Sequence[tuple[datetime, datetime]]
    ) -> list[int]:
        """Games the user attended that started in each [from, to) range, in one query."""
        stmt = self._attended_by(user_id).add_columns(
            *(
                func.count().filter(Game.starts_at >= start, Game.starts_at < end)
                for start, end in ranges
            )
        )
        return list((await self._session.execute(stmt)).one())

    async def weeks_attended(self, user_id: int) -> list[date]:
        """The Monday (Okinawa calendar) of every week in which the user attended a game."""
        local = func.timezone(OKINAWA_TZ_NAME, Game.starts_at)
        week = cast(func.date_trunc("week", local), Date)
        stmt = self._attended_by(user_id).add_columns(week).distinct()
        return list((await self._session.scalars(stmt)).all())

    async def counts(self, user_id: int) -> dict[Attendance, int]:
        """The user's attendance record: how many games ended in each result.

        Includes the games of deleted accounts that had the same phone number or LINE
        account, so deleting an account and signing up again does not clear it.
        """
        stmt = (
            select(Participation.attendance, func.count())
            .where(
                Participation.user_id.in_(self._same_person(user_id)),
                Participation.attendance.is_not(None),
            )
            .group_by(Participation.attendance)
        )
        return {attendance: count for attendance, count in await self._session.execute(stmt)}
