"""The host marks the venue booked, for a game posted as 人数が集まり次第予約.

Until then the game shows that its venue is not booked yet, and the worker cancels
it at BOOKING_DEADLINE_BEFORE the start (GameLifecycleService.cancel_unbooked_games).
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import BookingStatus
from app.domain.errors import GameClosedError, GameNotFoundError, NotHostError
from app.models import User
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.game_repository import GameRepository


class GameBookingService:
    def __init__(self, session: AsyncSession, games: GameRepository) -> None:
        self._session = session
        self._games = games

    async def mark_booked(self, game_id: int, host: User, court_no: str | None = None) -> None:
        """PENDING -> BOOKED. Marking a game that is already booked changes nothing.

        `court_no`, when given, replaces the one on the game: it is often only known
        once the court is booked.
        """
        # Locked, so the worker's deadline UPDATE waits for this and then sees BOOKED,
        # or ran first and this sees the game cancelled.
        row = await self._games.host_edit_state(game_id, lock=True)
        if row is None:
            raise GameNotFoundError(game_id)
        if row.host_id != host.id:
            raise NotHostError(game_id)
        if row.status not in LIVE_GAME_STATUSES:
            raise GameClosedError(game_id)
        await self._games.set_booking(
            game_id,
            booking_status=(
                BookingStatus.BOOKED if row.booking_status == BookingStatus.PENDING else None
            ),
            court_no=court_no,
        )
        await self._session.commit()
