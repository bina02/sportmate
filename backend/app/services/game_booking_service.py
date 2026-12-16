"""The host marks the venue booked, for a game posted as 人数が集まり次第予約.

Until then the game shows that its venue is not booked yet, and the worker cancels
it at BOOKING_DEADLINE_BEFORE the start (GameLifecycleService.cancel_unbooked_games).
"""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import BookingStatus
from app.models import Game, User
from app.models.game import LIVE_GAME_STATUSES
from app.services.game_service import GameNotFoundError
from app.services.participation_service import GameClosedError, NotHostError


class GameBookingService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def mark_booked(self, game_id: int, host: User, court_no: str | None = None) -> None:
        """PENDING -> BOOKED. Marking a game that is already booked changes nothing.

        `court_no`, when given, replaces the one on the game: it is often only known
        once the court is booked.
        """
        # Locked, so the worker's deadline UPDATE waits for this and then sees BOOKED,
        # or ran first and this sees the game cancelled.
        row = (
            await self._session.execute(
                select(Game.host_id, Game.status, Game.booking_status)
                .where(Game.id == game_id)
                .with_for_update()
            )
        ).one_or_none()
        if row is None:
            raise GameNotFoundError(game_id)
        if row.host_id != host.id:
            raise NotHostError(game_id)
        if row.status not in LIVE_GAME_STATUSES:
            raise GameClosedError(game_id)
        values: dict[str, object] = {}
        if row.booking_status == BookingStatus.PENDING:
            values["booking_status"] = BookingStatus.BOOKED
        if court_no:
            values["court_no"] = court_no
        if values:
            # A plain UPDATE, not the ORM: the booking is not seat state, so it must not
            # bump the optimistic-lock version and fail a player's application meanwhile.
            await self._session.execute(update(Game).where(Game.id == game_id).values(**values))
        await self._session.commit()
