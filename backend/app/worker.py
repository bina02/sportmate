"""Background worker: jobs that run on the clock instead of on a request.

Run with `python -m app.worker`. Every job is idempotent and safe to run from several
workers at once, so the process can simply be restarted or scaled.
"""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.redis import redis_client
from app.domain.notifications import Notifier
from app.realtime.hub import RedisEventPublisher
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.block_repository import BlockRepository
from app.repositories.capacity_guard import build_capacity_guard
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.push_subscription_repository import PushSubscriptionRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.services.attendance_service import AttendanceService
from app.services.game_lifecycle_service import GameLifecycleService
from app.services.notifications import LiveNotifier, NotificationDispatcher
from app.services.participation_service import ParticipationService
from app.services.waitlist_service import SeatHandover, WaitlistService
from app.services.web_push import FanOutNotifier, VapidPushSender, WebPushNotifier

logger = logging.getLogger(__name__)


async def run_jobs() -> None:
    """Everything that is due on the clock: cancellations, offers, reminders, results."""
    async with SessionLocal() as session:
        games = GameRepository(session)
        participations = ParticipationRepository(session)
        offers = SeatOfferRepository(session)
        outbox = NotificationRepository(session)
        guard = build_capacity_guard(get_settings().capacity_guard, session, redis_client)

        lifecycle = GameLifecycleService(session, games, participations, outbox)
        cancelled = await lifecycle.cancel_underfilled_games()
        if cancelled:
            logger.info("cancelled %d game(s) below their minimum: %s", len(cancelled), cancelled)
        # After the minimum-players check: a game short of players says so, not this.
        unbooked = await lifecycle.cancel_unbooked_games()
        if unbooked:
            logger.info("cancelled %d game(s) never booked: %s", len(unbooked), unbooked)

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

        participation = ParticipationService(
            session,
            games,
            participations,
            FriendshipRepository(session),
            ScheduleRepository(session),
            offers,
            outbox,
            AttendanceRepository(session),
            HostTransferRepository(session),
            BlockRepository(session),
            guard,
        )
        unanswered = await participation.expire_invitations()
        if unanswered:
            logger.info("freed %d place(s) of friends who did not confirm", unanswered)
        await waitlist.fill_free_seats()

        attendance = AttendanceService(
            session,
            games,
            participations,
            FriendshipRepository(session),
            AttendanceRepository(session),
            outbox,
        )
        await attendance.remind_check_in()
        finished = await attendance.finalize_due_games()
        if finished:
            logger.info("made attendance final for %d game(s): %s", len(finished), finished)


def build_notifier(session: AsyncSession) -> Notifier:
    """Open connections always; the users' devices too when Web Push is set up."""
    live = LiveNotifier(RedisEventPublisher(redis_client))
    settings = get_settings()
    if not settings.web_push_enabled:
        return live
    assert settings.vapid_private_key and settings.vapid_subject
    return FanOutNotifier(
        live,
        WebPushNotifier(
            PushSubscriptionRepository(session),
            GameRepository(session),
            VapidPushSender(settings.vapid_private_key, settings.vapid_subject),
        ),
    )


async def deliver_notifications() -> None:
    """Push everything that is queued to the users' open connections and devices."""
    async with SessionLocal() as session:
        dispatcher = NotificationDispatcher(
            session, NotificationRepository(session), build_notifier(session)
        )
        while await dispatcher.deliver_pending() == NotificationDispatcher.BATCH_SIZE:
            pass


async def run_once() -> None:
    await run_jobs()
    await deliver_notifications()


async def run_forever(job_interval: float, delivery_interval: float) -> None:
    """Deliver notifications every `delivery_interval`, run the jobs every `job_interval`."""
    logger.info(
        "worker started: jobs every %ss, notifications every %ss", job_interval, delivery_interval
    )
    loop = asyncio.get_running_loop()
    next_jobs_at = loop.time()
    while True:
        try:
            if loop.time() >= next_jobs_at:
                next_jobs_at = loop.time() + job_interval
                await run_jobs()
            await deliver_notifications()
        except Exception:
            # Keep the loop alive through a database restart; the next run catches up.
            logger.exception("worker run failed")
        await asyncio.sleep(delivery_interval)


def main() -> None:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level)
    asyncio.run(
        run_forever(settings.worker_interval_seconds, settings.notification_interval_seconds)
    )


if __name__ == "__main__":
    main()
