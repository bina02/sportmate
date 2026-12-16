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


async def _check_login_rate(limiter: RateLimiter, ip: str, email: str) -> None:
    """Count the attempt per client IP and per email; 429 once either is over its limit.

    Per IP slows down guessing across many accounts, per email guessing one account's
    password from many addresses. The email is hashed so Redis holds no addresses.
    """
    settings = get_settings()
    window = settings.login_limit_window_seconds
    email_key = hashlib.sha256(normalize_email(email).encode()).hexdigest()
    for key, limit in (
        (f"login-ip:{ip}", settings.login_limit_per_ip),
        (f"login-email:{email_key}", settings.login_limit_per_email),
    ):
        verdict = await limiter.hit(key, limit=limit, window=window)
        if not verdict.allowed:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Too many login attempts; try again later",
                headers={"Retry-After": str(verdict.retry_after)},
            )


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
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    token, expires_in = service.issue_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=MyProfile.from_user(user))
