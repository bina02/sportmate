"""Password hashing and access tokens.

Passwords are hashed with Argon2id (pwdlib's recommended default): memory-hard, so
offline guessing on a leaked table is expensive. Access tokens are stateless JWTs
signed with HS256; the API only needs the user id from them, so they carry `sub`
and the standard time claims and nothing else.
"""

from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

_password_hash = PasswordHash.recommended()

# Verified against when the email is unknown, so a failed login takes the same time
# whether or not the account exists (no account enumeration by timing).
_DUMMY_HASH = _password_hash.hash("not-a-real-password")


class InvalidTokenError(Exception):
    pass


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        _password_hash.verify(password, _DUMMY_HASH)
        return False
    return _password_hash.verify(password, password_hash)


def create_access_token(user_id: int, *, now: datetime | None = None) -> tuple[str, int]:
    """Return a signed token for the user and its lifetime in seconds."""
    settings = get_settings()
    issued_at = now or datetime.now(UTC)
    lifetime = timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": issued_at,
        "exp": issued_at + lifetime,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, int(lifetime.total_seconds())


def create_check_in_token(game_id: int, user_id: int, expires_at: datetime) -> str:
    """A short-lived token a checked-in player shows as a QR code for others to scan."""
    settings = get_settings()
    payload = {"sub": str(user_id), "type": "check_in", "game": game_id, "exp": expires_at}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_check_in_token(token: str, game_id: int) -> int:
    """Return the id of the player who showed the code, or raise InvalidTokenError."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
        if payload.get("type") != "check_in" or payload.get("game") != game_id:
            raise InvalidTokenError("not a check-in code for this game")
        return int(payload["sub"])
    except (jwt.PyJWTError, TypeError, ValueError) as exc:
        raise InvalidTokenError(str(exc)) from exc


def decode_access_token(token: str) -> int:
    """Return the user id in a valid access token, or raise InvalidTokenError."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            # Pin the algorithm: never trust the token header to choose it.
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if payload.get("type") != "access":
        raise InvalidTokenError("not an access token")
    try:
        return int(payload["sub"])
    except (TypeError, ValueError) as exc:
        raise InvalidTokenError("bad subject") from exc


def create_purpose_token(purpose: str, claims: dict, lifetime: timedelta) -> str:
    """A short-lived signed token for one step of a multi-request flow (e.g. social login).

    `type` is set to the purpose, so a token made for one step is refused by another.
    """
    settings = get_settings()
    payload = claims | {"type": purpose, "exp": datetime.now(UTC) + lifetime}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_purpose_token(token: str, purpose: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "type"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if payload.get("type") != purpose:
        raise InvalidTokenError(f"not a {purpose} token")
    return payload
