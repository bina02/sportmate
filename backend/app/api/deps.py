from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_session
from app.core.rate_limit import RateLimiter
from app.core.redis import get_redis
from app.core.security import InvalidTokenError, decode_access_token
from app.models import User
from app.realtime.hub import RedisEventPublisher
from app.repositories.account_key_repository import AccountKeyRepository
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.block_repository import BlockRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.identity_repository import IdentityRepository
from app.repositories.municipality_repository import MunicipalityRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.push_subscription_repository import PushSubscriptionRepository
from app.repositories.report_repository import ReportRepository, SanctionRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.sport_repository import SportRepository
from app.repositories.user_repository import UserRepository
from app.repositories.venue_repository import VenueRepository
from app.services.account_service import AccountService
from app.services.attendance_service import AttendanceService
from app.services.auth_service import AuthService
from app.services.chat_service import ChatService
from app.services.factory import (
    build_attendance_service,
    build_game_edit_service,
    build_participation_queries,
    build_participation_service,
    build_urgent_call_service,
    build_withdrawal_service,
)
from app.services.game_booking_service import GameBookingService
from app.services.game_cover_service import GameCoverService
from app.services.game_edit_service import GameEditService
from app.services.game_service import GameService
from app.services.host_transfer_service import HostTransferService
from app.services.media_storage import MediaStorage, build_media_storage
from app.services.notifications import NotificationService
from app.services.oauth.providers import OAuthProvider, build_providers, oauth_http
from app.services.oauth.service import OAuthService
from app.services.participation_queries import ParticipationQueryService
from app.services.participation_service import ParticipationService
from app.services.phone_verification import (
    FirebasePhoneTokenVerifier,
    PhoneTokenVerifier,
    PhoneVerificationService,
)
from app.services.profile_photo_service import ProfilePhotoService
from app.services.report_service import ReportService
from app.services.social_service import SocialService
from app.services.urgent_call_service import UrgentCallService
from app.services.user_service import UserService
from app.services.venue_service import VenueService
from app.services.web_push import PushSubscriptionService
from app.services.withdrawal_service import WithdrawalService

SessionDep = Annotated[AsyncSession, Depends(get_session)]
RedisDep = Annotated[Redis, Depends(get_redis)]


def get_venue_service(session: SessionDep) -> VenueService:
    return VenueService(VenueRepository(session))


def get_auth_service(session: SessionDep) -> AuthService:
    return AuthService(session, UserRepository(session))


def get_oauth_providers() -> dict[str, OAuthProvider]:
    """Configured LINE/Google providers. Tests override this with fakes."""
    return build_providers(get_settings(), oauth_http)


def get_oauth_service(
    session: SessionDep,
    providers: Annotated[dict[str, OAuthProvider], Depends(get_oauth_providers)],
) -> OAuthService:
    return OAuthService(session, UserRepository(session), IdentityRepository(session), providers)


def get_user_service(session: SessionDep) -> UserService:
    return UserService(
        session,
        UserRepository(session),
        SportRepository(session),
        FriendshipRepository(session),
        BlockRepository(session),
        AttendanceRepository(session),
    )


@lru_cache
def get_media_storage() -> MediaStorage:
    """One storage client per process (the S3 client keeps its connection pool)."""
    return build_media_storage(get_settings())


def get_profile_photo_service(
    session: SessionDep, storage: Annotated[MediaStorage, Depends(get_media_storage)]
) -> ProfilePhotoService:
    return ProfilePhotoService(
        session, UserRepository(session), storage, get_settings().media_base_url
    )


def get_game_cover_service(
    session: SessionDep, storage: Annotated[MediaStorage, Depends(get_media_storage)]
) -> GameCoverService:
    return GameCoverService(
        session, GameRepository(session), storage, get_settings().media_base_url
    )


def get_game_booking_service(session: SessionDep) -> GameBookingService:
    return GameBookingService(session, GameRepository(session))


def get_social_service(session: SessionDep) -> SocialService:
    return SocialService(
        session,
        UserRepository(session),
        FriendshipRepository(session),
        BlockRepository(session),
        NotificationRepository(session),
    )


def get_game_service(session: SessionDep) -> GameService:
    return GameService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        ConversationRepository(session),
        SportRepository(session),
        VenueRepository(session),
        ScheduleRepository(session),
        BlockRepository(session),
        MunicipalityRepository(session),
    )


def get_participation_service(session: SessionDep, redis: RedisDep) -> ParticipationService:
    return build_participation_service(session, redis)


def get_withdrawal_service(session: SessionDep, redis: RedisDep) -> WithdrawalService:
    return build_withdrawal_service(session, redis)


def get_game_edit_service(session: SessionDep, redis: RedisDep) -> GameEditService:
    return build_game_edit_service(session, redis)


def get_participation_query_service(session: SessionDep) -> ParticipationQueryService:
    return build_participation_queries(session)


def get_account_service(
    session: SessionDep,
    withdrawals: Annotated[WithdrawalService, Depends(get_withdrawal_service)],
    photos: Annotated[ProfilePhotoService, Depends(get_profile_photo_service)],
) -> AccountService:
    return AccountService(session, UserRepository(session), withdrawals, photos)


def get_report_service(session: SessionDep) -> ReportService:
    settings = get_settings()
    return ReportService(
        session,
        ReportRepository(session),
        SanctionRepository(session),
        UserRepository(session),
        ConversationRepository(session),
        FriendshipRepository(session),
        BlockRepository(session),
        NotificationRepository(session),
        hold_reporters=settings.report_hold_reporters,
        hold_window=timedelta(days=settings.report_hold_window_days),
        limit_per_day=settings.report_limit_per_day,
        verified_reporters_only=settings.phone_verification_enabled,
    )


def get_chat_service(session: SessionDep, redis: RedisDep) -> ChatService:
    return ChatService(
        session,
        ConversationRepository(session),
        GameRepository(session),
        UserRepository(session),
        FriendshipRepository(session),
        BlockRepository(session),
        RedisEventPublisher(redis),
    )


def get_notification_service(session: SessionDep) -> NotificationService:
    return NotificationService(session, NotificationRepository(session))


def get_push_subscription_service(session: SessionDep) -> PushSubscriptionService:
    return PushSubscriptionService(session, PushSubscriptionRepository(session))


def get_host_transfer_service(session: SessionDep) -> HostTransferService:
    return HostTransferService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        HostTransferRepository(session),
        NotificationRepository(session),
    )


def get_urgent_call_service(session: SessionDep) -> UrgentCallService:
    return build_urgent_call_service(session)


def get_attendance_service(session: SessionDep) -> AttendanceService:
    return build_attendance_service(session)


@lru_cache
def get_phone_token_verifier() -> PhoneTokenVerifier | None:
    """Firebase ID token checker, or None when no Firebase project is configured.

    One instance per process so Google's signing keys stay cached. Tests override it.
    """
    project_id = get_settings().firebase_project_id
    return FirebasePhoneTokenVerifier(project_id, oauth_http) if project_id else None


def get_phone_verification_service(
    session: SessionDep,
    verifier: Annotated[PhoneTokenVerifier | None, Depends(get_phone_token_verifier)],
) -> PhoneVerificationService:
    if verifier is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Phone verification is not enabled")
    return PhoneVerificationService(
        session, AccountKeyRepository(session), verifier, get_settings().account_key_secret
    )


def phone_verification_required() -> bool:
    """Whether joining and hosting need a verified phone. Tests override it."""
    return get_settings().phone_verification_enabled


def get_rate_limiter(redis: RedisDep) -> RateLimiter:
    return RateLimiter(redis)


def client_ip(request: Request) -> str:
    """The address of the client, for per-IP limits.

    Behind CloudFront (FORWARDED_PROXY_HOPS=1) the last X-Forwarded-For entry, which
    CloudFront appends itself. Not `request.client`: uvicorn's --proxy-headers takes the
    first entry, which the client can set to anything.
    """
    hops = get_settings().forwarded_proxy_hops
    if hops > 0:
        forwarded = [
            part.strip()
            for header in request.headers.getlist("x-forwarded-for")
            for part in header.split(",")
            if part.strip()
        ]
        if len(forwarded) >= hops:
            return forwarded[-hops]
    return request.client.host if request.client else "unknown"


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]
ClientIpDep = Annotated[str, Depends(client_ip)]
VenueServiceDep = Annotated[VenueService, Depends(get_venue_service)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
OAuthServiceDep = Annotated[OAuthService, Depends(get_oauth_service)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]
ProfilePhotoServiceDep = Annotated[ProfilePhotoService, Depends(get_profile_photo_service)]
GameCoverServiceDep = Annotated[GameCoverService, Depends(get_game_cover_service)]
GameBookingServiceDep = Annotated[GameBookingService, Depends(get_game_booking_service)]
GameEditServiceDep = Annotated[GameEditService, Depends(get_game_edit_service)]
AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]
AttendanceServiceDep = Annotated[AttendanceService, Depends(get_attendance_service)]
UrgentCallServiceDep = Annotated[UrgentCallService, Depends(get_urgent_call_service)]
HostTransferServiceDep = Annotated[HostTransferService, Depends(get_host_transfer_service)]
ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
NotificationServiceDep = Annotated[NotificationService, Depends(get_notification_service)]
PushSubscriptionServiceDep = Annotated[
    PushSubscriptionService, Depends(get_push_subscription_service)
]
PhoneVerificationServiceDep = Annotated[
    PhoneVerificationService, Depends(get_phone_verification_service)
]
ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]
SocialServiceDep = Annotated[SocialService, Depends(get_social_service)]
GameServiceDep = Annotated[GameService, Depends(get_game_service)]
ParticipationServiceDep = Annotated[ParticipationService, Depends(get_participation_service)]
WithdrawalServiceDep = Annotated[WithdrawalService, Depends(get_withdrawal_service)]
ParticipationQueryServiceDep = Annotated[
    ParticipationQueryService, Depends(get_participation_query_service)
]

# auto_error=False so a missing header gets the same 401 as a bad token
# (HTTPBearer's own error is a 403 in older FastAPI releases).
_bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    user = await get_optional_user(session, credentials)
    if user is None:
        raise _unauthorized()
    return user


async def get_optional_user(
    session: SessionDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User | None:
    """The signed-in user on public endpoints that show more to signed-in viewers.

    No header means an anonymous viewer. A header with a bad or expired token is still
    a 401, so the app notices and signs the user out instead of silently showing less.
    """
    if credentials is None:
        return None
    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise _unauthorized() from None
    # Look the user up on every request: a deleted account stops working immediately
    # even though its token has not expired yet.
    user = await UserRepository(session).get(user_id)
    if user is None:
        raise _unauthorized()
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_current_profile_user(session: SessionDep, user: CurrentUserDep) -> User:
    """The signed-in user with the sports and photos that `MyProfile` shows.

    Only the routes that answer with the user's own profile pay for loading them.
    """
    return await UserRepository(session).load_profile(user)


CurrentProfileUserDep = Annotated[User, Depends(get_current_profile_user)]
OptionalUserDep = Annotated[User | None, Depends(get_optional_user)]


# The `detail` the app looks for to open the phone verification sheet.
PHONE_VERIFICATION_REQUIRED = "Phone verification required"
# The `detail` the app looks for to explain that the account is held, suspended or banned.
ACCOUNT_RESTRICTED = "Account restricted"


async def get_unrestricted_user(session: SessionDep, user: CurrentUserDep) -> User:
    """The signed-in user, who must not be held, suspended or banned (docs/reports.md).

    For joining, hosting, sending messages and friend requests: the ways one player
    reaches others. Leaving a game, reading and everything else stay open.
    """
    if await SanctionRepository(session).restriction(user.id, datetime.now(UTC)) is not None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, ACCOUNT_RESTRICTED)
    return user


UnrestrictedUserDep = Annotated[User, Depends(get_unrestricted_user)]


async def get_admin_user(user: CurrentUserDep) -> User:
    """The signed-in user, who must be an admin. 404 for anyone else, as if the admin
    pages did not exist."""
    if not user.is_admin:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    return user


AdminUserDep = Annotated[User, Depends(get_admin_user)]


async def get_verified_user(
    user: UnrestrictedUserDep, required: Annotated[bool, Depends(phone_verification_required)]
) -> User:
    """The signed-in user, who must have verified a phone (or signed up with LINE).

    For joining, hosting and saying yes to a friend's application: the actions whose
    no-shows would follow the person to a new account (docs/phone-verification.md).
    """
    if required and user.identity_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, PHONE_VERIFICATION_REQUIRED)
    return user


VerifiedUserDep = Annotated[User, Depends(get_verified_user)]
