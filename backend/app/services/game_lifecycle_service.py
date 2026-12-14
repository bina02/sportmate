from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import CancelReason
from app.domain.notifications import Notifier
from app.domain.schedule import MIN_PLAYERS_CHECK_BEFORE
from app.repositories.game_repository import GameRepository
from app.repositories.participation_repository import ParticipationRepository


class GameLifecycleService:
    """Status changes driven by the clock rather than by a request. Run by the worker."""

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        notifier: Notifier,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._notifier = notifier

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
        await self._session.commit()
        # After the commit, so nobody is told about a cancellation that rolled back.
        for game_id in cancelled:
            await self._notifier.game_cancelled(
                game_id, CancelReason.NOT_ENOUGH_PLAYERS, recipients[game_id]
            )
        return cancelled
