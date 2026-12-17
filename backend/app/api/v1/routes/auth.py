import hashlib

from fastapi import APIRouter, HTTPException, status

from app.api.deps import AuthServiceDep, ClientIpDep, RateLimiterDep
from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import MyProfile
from app.services.auth_service import InvalidCredentialsError, normalize_email

router = APIRouter(prefix="/auth", tags=["auth"])

# There is no email sign-up: new accounts are made with LINE or Google (oauth.py).


def _too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too many login attempts; try again later",
        headers={"Retry-After": str(retry_after)},
    )


def _email_key(email: str) -> str:
    # Hashed so Redis holds no addresses.
    return "login-email:" + hashlib.sha256(normalize_email(email).encode()).hexdigest()


async def _check_login_rate(limiter: RateLimiter, ip: str, email: str) -> None:
    """429 once the client IP or the email is over its limit.

    Per IP slows down guessing across many accounts, and every attempt counts. Per
    email slows down guessing one account's password from many addresses; only failed
    attempts count there (`_count_failure`), so the owner signing in normally never
    uses it up.
    """
    settings = get_settings()
    verdict = await limiter.hit(
        f"login-ip:{ip}",
        limit=settings.login_limit_per_ip,
        window=settings.login_limit_window_seconds,
    )
    if not verdict.allowed:
        raise _too_many(verdict.retry_after)
    verdict = await limiter.peek(_email_key(email), limit=settings.login_limit_per_email)
    if not verdict.allowed:
        raise _too_many(verdict.retry_after)


async def _count_failure(limiter: RateLimiter, email: str) -> None:
    await limiter.add(_email_key(email), window=get_settings().login_limit_window_seconds)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={429: {"description": "Too many attempts from this address or for this email"}},
)
async def login(
    body: LoginRequest, service: AuthServiceDep, limiter: RateLimiterDep, ip: ClientIpDep
) -> TokenResponse:
    """Email + password, for accounts made before sign-up became LINE/Google only."""
    await _check_login_rate(limiter, ip, body.email)
    try:
        user = await service.authenticate(body.email, body.password)
    except InvalidCredentialsError:
        await _count_failure(limiter, body.email)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    token, expires_in = service.issue_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=MyProfile.from_user(user))
