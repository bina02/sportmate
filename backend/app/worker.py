"""Background worker: jobs that run on the clock instead of on a request.

Run with `python -m app.worker`. Every job is idempotent and safe to run from several
workers at once, so the process can simply be restarted or scaled.
"""

import asyncio
import contextlib
import logging
import signal
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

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


@dataclass(frozen=True)
class _Services:
    lifecycle: GameLifecycleService
    waitlist: WaitlistService
    participation: ParticipationService
    attendance: AttendanceService


def _services(session: AsyncSession) -> _Services:
    games = GameRepository(session)
    participations = ParticipationRepository(session)
    offers = SeatOfferRepository(session)
    outbox = NotificationRepository(session)
    guard = build_capacity_guard(get_settings().capacity_guard, session, redis_client)
    return _Services(
        lifecycle=GameLifecycleService(session, games, participations, outbox),
        waitlist=WaitlistService(
            session,
            games,
            participations,
            offers,
            outbox,
            SeatHandover(games, participations, offers, outbox, guard),
        ),
        participation=ParticipationService(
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
        ),
        attendance=AttendanceService(
            session,
            games,
            participations,
            FriendshipRepository(session),
            AttendanceRepository(session),
            outbox,
        ),
    )


async def cancel_underfilled_games(services: _Services) -> None:
    cancelled = await services.lifecycle.cancel_underfilled_games()
    if cancelled:
        logger.info("cancelled %d game(s) below their minimum: %s", len(cancelled), cancelled)


async def cancel_unbooked_games(services: _Services) -> None:
    unbooked = await services.lifecycle.cancel_unbooked_games()
    if unbooked:
        logger.info("cancelled %d game(s) never booked: %s", len(unbooked), unbooked)


async def expire_offers(services: _Services) -> None:
    expired = await services.waitlist.expire_offers()
    if expired:
        logger.info("expired %d seat offer(s)", expired)


async def expire_invitations(services: _Services) -> None:
    unanswered = await services.participation.expire_invitations()
    if unanswered:
        logger.info("freed %d place(s) of friends who did not confirm", unanswered)


async def fill_free_seats(services: _Services) -> None:
    await services.waitlist.fill_free_seats()


async def remind_check_in(services: _Services) -> None:
    await services.attendance.remind_check_in()


async def finalize_attendance(services: _Services) -> None:
    finished = await services.attendance.finalize_due_games()
    if finished:
        logger.info("made attendance final for %d game(s): %s", len(finished), finished)


# In order. The minimum-players check runs before the booking check, so a game short of
# players says so rather than that it was never booked.
JOBS: tuple[Callable[[_Services], Awaitable[None]], ...] = (
    cancel_underfilled_games,
    cancel_unbooked_games,
    expire_offers,
    expire_invitations,
    fill_free_seats,
    remind_check_in,
    finalize_attendance,
)


async def run_jobs() -> None:
    """Everything that is due on the clock: cancellations, offers, reminders, results.

    Each job gets its own session. One that fails is logged and rolled back, and the
    jobs after it still run; the failed one is tried again on the next tick.
    """
    for job in JOBS:
        async with SessionLocal() as session:
            try:
                await job(_services(session))
            except Exception:
                await session.rollback()
                logger.exception("worker job %s failed", job.__name__)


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


async def _every(
    name: str, interval: float, run: Callable[[], Awaitable[None]], stop: asyncio.Event
) -> None:
    """Call `run` every `interval` seconds until `stop` is set. A run is never cut short."""
    loop = asyncio.get_running_loop()
    while not stop.is_set():
        next_at = loop.time() + interval
        try:
            await run()
        except Exception:
            # Keep the loop alive through a database restart; the next run catches up.
            logger.exception("worker %s run failed", name)
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=max(0.0, next_at - loop.time()))


async def run_forever(
    job_interval: float, delivery_interval: float, stop: asyncio.Event | None = None
) -> None:
    """Run the jobs every `job_interval` and deliver notifications every `delivery_interval`.

    The two loops are independent tasks, so a slow push batch does not hold back expiring
    seat offers, and a long job run does not hold back notifications. Setting `stop`
    lets both finish what they are doing and return.
    """
    stop = stop or asyncio.Event()
    logger.info(
        "worker started: jobs every %ss, notifications every %ss", job_interval, delivery_interval
    )
    await asyncio.gather(
        _every("jobs", job_interval, run_jobs, stop),
        _every("delivery", delivery_interval, deliver_notifications, stop),
    )
    logger.info("worker stopped")


async def _main() -> None:
    settings = get_settings()
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    # `docker stop` sends SIGTERM: finish the current runs instead of dying mid-batch.
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    await run_forever(
        settings.worker_interval_seconds, settings.notification_interval_seconds, stop
    )


def main() -> None:
    logging.basicConfig(level=get_settings().log_level)
    asyncio.run(_main())


if __name__ == "__main__":
    main()
