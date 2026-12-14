"""Background worker: jobs that run on the clock instead of on a request.

Run with `python -m app.worker`. Every job is idempotent and safe to run from several
workers at once, so the process can simply be restarted or scaled.
"""

import asyncio
import logging

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.redis import redis_client
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.capacity_guard import build_capacity_guard
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.services.attendance_service import AttendanceService
from app.services.game_lifecycle_service import GameLifecycleService
from app.services.notifications import LogNotifier, NotificationDispatcher
from app.services.waitlist_service import SeatHandover, WaitlistService

logger = logging.getLogger(__name__)


async def run_once() -> None:
    notifier = LogNotifier()
    async with SessionLocal() as session:
        games = GameRepository(session)
        participations = ParticipationRepository(session)
        offers = SeatOfferRepository(session)
        outbox = NotificationRepository(session)
        guard = build_capacity_guard(get_settings().capacity_guard, session, redis_client)

        lifecycle = GameLifecycleService(session, games, participations, notifier)
        cancelled = await lifecycle.cancel_underfilled_games()
        if cancelled:
            logger.info("cancelled %d game(s) below their minimum: %s", len(cancelled), cancelled)

        waitlist = WaitlistService(
            session,
            games,
            participations,
            offers,
            outbox,
            SeatHandover(games, participations, offers, outbox, guard),
        )
        expired = await waitlist.expire_offers()
        if expired:
            logger.info("expired %d seat offer(s)", expired)
        await waitlist.fill_free_seats()

        attendance = AttendanceService(
            session,
            games,
            participations,
            FriendshipRepository(session),
            AttendanceRepository(session),
            outbox,
        )
        finished = await attendance.finalize_due_games()
        if finished:
            logger.info("made attendance final for %d game(s): %s", len(finished), finished)

        dispatcher = NotificationDispatcher(session, outbox, notifier)
        while await dispatcher.deliver_pending() == NotificationDispatcher.BATCH_SIZE:
            pass


async def run_forever(interval_seconds: float) -> None:
    logger.info("worker started, running every %ss", interval_seconds)
    while True:
        try:
            await run_once()
        except Exception:
            # Keep the loop alive through a database restart; the next run catches up.
            logger.exception("worker run failed")
        await asyncio.sleep(interval_seconds)


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    asyncio.run(run_forever(settings.worker_interval_seconds))


if __name__ == "__main__":
    main()
