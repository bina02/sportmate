"""Requests that bypass CloudFront are refused when ORIGIN_VERIFY_SECRET is set."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings
from app.main import create_app

SECRET = "origin-secret-for-tests-0123456789"


@pytest.fixture
def protected_app(monkeypatch):
    monkeypatch.setattr(get_settings(), "origin_verify_secret", SECRET)
    return create_app()


@pytest.fixture
async def direct(protected_app) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=protected_app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


async def test_requests_need_the_secret_header(direct):
    assert (await direct.get("/api/v1/sports")).status_code == 403
    wrong = await direct.get("/api/v1/sports", headers={"X-Origin-Verify": SECRET[:-1] + "x"})
    assert wrong.status_code == 403
    assert wrong.json() == {"detail": "Forbidden"}
    right = await direct.get("/api/v1/sports", headers={"X-Origin-Verify": SECRET})
    assert right.status_code == 200


async def test_health_check_stays_open(direct):
    # Docker's health check and the deploy script call it on 127.0.0.1, not via CloudFront.
    assert (await direct.get("/api/v1/health")).status_code == 200


async def test_websocket_needs_the_secret_too(protected_app):
    sent = []

    async def receive():
        return {"type": "websocket.connect"}

    async def send(message):
        sent.append(message)

    scope = {"type": "websocket", "path": "/api/v1/ws", "headers": [], "query_string": b""}
    await protected_app(scope, receive, send)
    # Closed before the handshake is accepted: the server answers it with 403.
    assert sent == [{"type": "websocket.close", "code": 1008}]


async def test_unset_secret_checks_nothing(client):
    assert get_settings().origin_verify_secret == ""
    assert (await client.get("/api/v1/sports")).status_code == 200
