"""Builds the services that share seats, so the API and the worker wire them one way.

`app/api/deps.py` calls these per request, `app/worker.py` per job. Each takes the
request's or job's session (one unit of work); the ones that take or free seats also
take Redis, which the `CAPACITY_GUARD=redis` strategy counts in.
"""

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.domain.capacity import CapacityGuard
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.block_repository import BlockRepository
from app.repositories.capacity_guard import build_capacity_guard
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.repositories.urgent_call_repository import UrgentCallRepository
from app.repositories.user_repository import UserRepository
from app.services.attendance_service import AttendanceService
from app.services.game_edit_service import GameEditService
from app.services.game_lifecycle_service import GameLifecycleService
from app.services.participation_queries import ParticipationQueryService
from app.services.participation_service import ParticipationService
from app.services.urgent_call_service import UrgentCallService
from app.services.waitlist_service import SeatHandover, WaitlistService
from app.services.withdrawal_service import WithdrawalService


def capacity_guard(session: AsyncSession, redis: Redis) -> CapacityGuard:
    """The seat-counting strategy chosen by the CAPACITY_GUARD setting."""
    return build_capacity_guard(get_settings().capacity_guard, session, redis)


def build_participation_service(session: AsyncSession, redis: Redis) -> ParticipationService:
    return ParticipationService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        FriendshipRepository(session),
        ScheduleRepository(session),
        SeatOfferRepository(session),
        NotificationRepository(session),
        BlockRepository(session),
        capacity_guard(session, redis),
    )


def build_withdrawal_service(session: AsyncSession, redis: Redis) -> WithdrawalService:
    return WithdrawalService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        SeatOfferRepository(session),
        NotificationRepository(session),
        AttendanceRepository(session),
        HostTransferRepository(session),
        UserRepository(session),
        capacity_guard(session, redis),
    )


def build_game_edit_service(session: AsyncSession, redis: Redis) -> GameEditService:
    games = GameRepository(session)
    guard = capacity_guard(session, redis)
    handover = SeatHandover(
        games,
        ParticipationRepository(session),
        SeatOfferRepository(session),
        NotificationRepository(session),
        guard,
    )
    return GameEditService(session, games, handover, guard)


def build_participation_queries(session: AsyncSession) -> ParticipationQueryService:
    return ParticipationQueryService(
        GameRepository(session), ParticipationRepository(session), SeatOfferRepository(session)
    )


def build_waitlist_service(session: AsyncSession, redis: Redis) -> WaitlistService:
    games = GameRepository(session)
    participations = ParticipationRepository(session)
    offers = SeatOfferRepository(session)
    notifications = NotificationRepository(session)
    return WaitlistService(
        session,
        games,
        participations,
        offers,
        notifications,
        SeatHandover(games, participations, offers, notifications, capacity_guard(session, redis)),
    )


def build_attendance_service(session: AsyncSession) -> AttendanceService:
    return AttendanceService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        FriendshipRepository(session),
        AttendanceRepository(session),
        NotificationRepository(session),
    )


def build_urgent_call_service(session: AsyncSession) -> UrgentCallService:
    return UrgentCallService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        ScheduleRepository(session),
        BlockRepository(session),
        UrgentCallRepository(session),
        SeatOfferRepository(session),
        NotificationRepository(session),
    )


def build_lifecycle_service(session: AsyncSession) -> GameLifecycleService:
    return GameLifecycleService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        NotificationRepository(session),
    )
