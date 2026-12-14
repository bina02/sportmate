from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import SessionLocal
from app.main import app
from scripts.seed import upsert_sports


@pytest.fixture(scope="session")
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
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


@pytest.fixture
def signup(client: AsyncClient) -> SignupFn:
    async def _signup(**overrides: object) -> dict:
        body = {
            "email": unique_email(),
            "password": "correct-horse-battery",
            "nickname": "たろう",
            "birth_date": "2000-04-01",
        } | overrides
        response = await client.post("/api/v1/auth/signup", json=body)
        assert response.status_code == 201, response.text
        return response.json() | {"password": body["password"]}

    return _signup


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
