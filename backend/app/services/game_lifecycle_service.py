from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import CancelReason, NotificationKind
from app.domain.notifications import Notification
from app.domain.schedule import BOOKING_DEADLINE_BEFORE, MIN_PLAYERS_CHECK_BEFORE
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository


class GameLifecycleService:
    """Status changes driven by the clock rather than by a request. Run by the worker."""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._notifications = notifications

    async def cancel_underfilled_games(self, now: datetime | None = None) -> list[int]:
        """Cancel games that are 24 hours away and short of `min_players`.

        Nobody is charged a late cancellation or a no-show for a game cancelled this
        way: those are only judged for games that take place. Players keep their
        participation rows, so the game still shows up in their history.
        Returns the ids of the cancelled games.
        """
        now = now or datetime.now(UTC)
        cancelled = await self._games.check_minimum_players(now, now + MIN_PLAYERS_CHECK_BEFORE)
        recipients = await self._participations.active_user_ids(cancelled)
        # Everyone who was in the game, waiting for a seat or for the host's answer.
        await self._notifications.enqueue(
            Notification(
                user_id=user_id,
                kind=NotificationKind.GAME_CANCELLED,
                game_id=game_id,
                dedupe_key=f"game-cancelled:{game_id}:{user_id}",
                data={"reason": CancelReason.NOT_ENOUGH_PLAYERS.value},
            )
            for game_id in cancelled
            for user_id in recipients[game_id]
        )
        await self._session.commit()
        return cancelled

    async def cancel_unbooked_games(self, now: datetime | None = None) -> list[int]:
        """Cancel games whose host never marked the venue booked by the deadline.

        For games posted as 人数が集まり次第予約 (BookingStatus.PENDING). Nobody is
        charged for it, the host included: unlike calling a game off themselves, the
        host said up front that the booking depended on players. Everyone in the game,
        the host too, is told (GAME_CANCELLED, BOOKING_NOT_MADE).
        Returns the ids of the cancelled games.
        """
        now = now or datetime.now(UTC)
        cancelled = await self._games.cancel_unbooked(now, now + BOOKING_DEADLINE_BEFORE)
        recipients = await self._participations.active_user_ids(cancelled)
        await self._notifications.enqueue(
            Notification(
                user_id=user_id,
                kind=NotificationKind.GAME_CANCELLED,
                game_id=game_id,
                dedupe_key=f"game-cancelled:{game_id}:{user_id}",
                data={"reason": CancelReason.BOOKING_NOT_MADE.value},
            )
            for game_id in cancelled
            for user_id in recipients[game_id]
        )
        await self._session.commit()
        return cancelled
