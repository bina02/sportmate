from collections.abc import AsyncIterator, Awaitable, Callable
from random import randrange
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import SessionLocal
from app.main import app
from app.repositories.user_repository import UserRepository
from app.schemas.auth import PasswordAccountData, TokenResponse
from app.schemas.user import MyProfile
from app.services.auth_service import AuthService
from scripts.seed import upsert_sports


@pytest.fixture(scope="session")
async def client() -> AsyncIterator[AsyncClient]:
    # An address of its own per run: per-IP limits (login) are counted in Redis, which
    # outlives a run.
    address = f"10.{randrange(256)}.{randrange(256)}.{randrange(1, 255)}"
    transport = ASGITransport(app=app, client=(address, 123))
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session")
async def sports() -> None:
    """Sport master rows, which profiles reference."""
    async with SessionLocal() as session:
        await upsert_sports(session)
        await session.commit()


def unique_email() -> str:
    # Tests share one database without truncating it, so every account gets its own email.
    return f"player-{uuid4().hex[:12]}@example.com"


SignupFn = Callable[..., Awaitable[dict]]


async def create_password_account(**overrides: object) -> dict:
    """An email + password account, shaped like a login response.

    The API has no email sign-up (LINE/Google only), so most tests get their players
    from here instead of going through the OAuth flow each time.
    """
    body = {
        "email": unique_email(),
        "password": "correct-horse-battery",
        "nickname": "たろう",
        "birth_date": "2000-04-01",
    } | overrides
    async with SessionLocal() as session:
        service = AuthService(session, UserRepository(session))
        user = await service.create_password_account(PasswordAccountData.model_validate(body))
        token, expires_in = service.issue_token(user)
        response = TokenResponse(
            access_token=token, expires_in=expires_in, user=MyProfile.from_user(user)
        )
    return response.model_dump(mode="json") | {"password": body["password"]}


@pytest.fixture
def signup() -> SignupFn:
    return create_password_account


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
