from datetime import datetime

from sqlalchemy import case, exists, func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import ParticipationStatus, UrgentCallStatus
from app.models import Game, Participation, UrgentCall, User, UserSport
from app.models.game import LIVE_GAME_STATUSES
from app.models.participation import ACTIVE_STATUSES
from app.repositories.block_repository import blocked_ids, blocker_ids


class UrgentCallRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, call: UrgentCall) -> None:
        self._session.add(call)

    async def latest(self, game_id: int) -> UrgentCall | None:
        """The game's most recent call, open or not, read fresh."""
        stmt = (
            select(UrgentCall)
            .where(UrgentCall.game_id == game_id)
            .order_by(UrgentCall.id.desc())
            .limit(1)
            .execution_options(populate_existing=True)
        )
        return await self._session.scalar(stmt)

    async def count(self, game_id: int) -> int:
        stmt = select(func.count()).select_from(UrgentCall).where(UrgentCall.game_id == game_id)
        return await self._session.scalar(stmt)

    async def take_seat(self, call_id: int, now: datetime) -> bool:
        """Take one seat of the call if one is left. First come, first served.

        One conditional UPDATE: PostgreSQL re-checks `filled < seats` against the
        latest row when several people accept at once, so a call for one player never
        seats two. The last seat closes the call in the same statement.
        """
        status = UrgentCall.status.type
        stmt = (
            update(UrgentCall)
            .where(
                UrgentCall.id == call_id,
                UrgentCall.status == UrgentCallStatus.OPEN,
                UrgentCall.filled < UrgentCall.seats,
                UrgentCall.closes_at > now,
            )
            .values(
                filled=UrgentCall.filled + 1,
                status=case(
                    (
                        UrgentCall.filled + 1 >= UrgentCall.seats,
                        literal(UrgentCallStatus.FILLED, status),
                    ),
                    else_=literal(UrgentCallStatus.OPEN, status),
                ),
            )
            .execution_options(synchronize_session=False)
        )
        return (await self._session.execute(stmt)).rowcount == 1

    async def close_open(self, game_id: int) -> bool:
        """Close the game's open call. False when there is none."""
        stmt = (
            update(UrgentCall)
            .where(UrgentCall.game_id == game_id, UrgentCall.status == UrgentCallStatus.OPEN)
            .values(status=UrgentCallStatus.CLOSED)
            .execution_options(synchronize_session=False)
        )
        return (await self._session.execute(stmt)).rowcount == 1

    async def waiting_user_ids(self, game_id: int) -> list[int]:
        """Players who applied to the game and never got a seat, first in line first."""
        stmt = (
            select(Participation.user_id)
            .join(User, User.id == Participation.user_id)
            .where(
                Participation.game_id == game_id,
                Participation.status.in_(
                    [ParticipationStatus.WAITLISTED, ParticipationStatus.PENDING]
                ),
                User.deleted_at.is_(None),
            )
            .order_by(Participation.waitlist_no.asc().nulls_last(), Participation.id)
        )
        return list((await self._session.scalars(stmt)).all())

    async def nearby_player_ids(self, game: Game, limit: int) -> list[int]:
        """Players whose home area is the game's and who are free at that time.

        Any sport: players who list the game's sport come first, and the others fill
        the places left under `limit`. Nobody's position is stored, so "nearby" is the
        area on their profile. Left out: anyone who already has a row in this game
        (seated, waiting, turned down or taken out by the host), anyone with another
        live game at the same time, and anyone blocked by the host or blocking them.
        Random within each group, so that a busy area does not always ring the same
        phones.
        """
        if game.area is None:
            return []
        other, theirs = Game.__table__.alias(), Participation.__table__.alias()
        busy = exists().where(
            theirs.c.user_id == User.id,
            theirs.c.status.in_(ACTIVE_STATUSES),
            other.c.id == theirs.c.game_id,
            other.c.id != game.id,
            other.c.status.in_(LIVE_GAME_STATUSES),
            other.c.starts_at < game.ends_at,
            other.c.ends_at > game.starts_at,
        )
        in_this_game = select(Participation.user_id).where(Participation.game_id == game.id)
        stmt = (
            select(User.id)
            .outerjoin(
                UserSport,
                (UserSport.user_id == User.id) & (UserSport.sport_id == game.sport_id),
            )
            .where(
                User.home_area == game.area,
                User.deleted_at.is_(None),
                User.id != game.host_id,
                User.id.not_in(in_this_game),
                User.id.not_in(blocked_ids(game.host_id)),
                User.id.not_in(blocker_ids(game.host_id)),
                ~busy,
            )
            .order_by(UserSport.user_id.is_(None), func.random())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())
