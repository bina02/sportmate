from datetime import UTC, datetime, timedelta
from random import randrange

import jwt
import pytest
from starlette.requests import Request

from app.api.deps import client_ip
from app.core.config import get_settings
from app.core.security import create_access_token
from tests.conftest import bearer, unique_email


async def test_email_signup_endpoint_is_gone(client):
    # New accounts come from LINE/Google only (test_oauth.py).
    response = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": unique_email(),
            "password": "long-enough-pw",
            "nickname": "x",
            "birth_date": "2000-01-01",
        },
    )
    assert response.status_code in (404, 405)


async def test_existing_password_account_profile(client, signup):
    email = unique_email()
    data = await signup(email=email.upper(), home_area="那覇市")

    assert data["token_type"] == "bearer"
    assert data["expires_in"] == get_settings().access_token_expire_minutes * 60
    user = data["user"]
    assert user["email"] == email  # stored lowercased
    assert user["age_group"] == "ADULT"
    assert "password" not in user and "password_hash" not in user

    me = await client.get("/api/v1/users/me", headers=bearer(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


async def test_login_with_correct_password(client, signup):
    account = await signup()
    response = await client.post(
        "/api/v1/auth/login",
        json={"email": account["user"]["email"].upper(), "password": account["password"]},
    )
    assert response.status_code == 200
    assert response.json()["user"]["id"] == account["user"]["id"]


async def test_login_failure_does_not_reveal_which_part_was_wrong(client, signup):
    account = await signup()
    wrong_password = await client.post(
        "/api/v1/auth/login",
        json={"email": account["user"]["email"], "password": "wrong-password"},
    )
    unknown_email = await client.post(
        "/api/v1/auth/login", json={"email": unique_email(), "password": "wrong-password"}
    )
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


async def test_protected_route_rejects_missing_or_bad_tokens(client, signup):
    account = await signup()
    settings = get_settings()
    now = datetime.now(UTC)

    def claims(**overrides: object) -> dict:
        base = {"sub": str(account["user"]["id"]), "type": "access", "iat": now}
        return base | {"exp": now + timedelta(days=1)} | overrides

    expired, _ = create_access_token(account["user"]["id"], now=now - timedelta(days=30))
    forged = jwt.encode(
        {
            "sub": str(account["user"]["id"]),
            "type": "access",
            "iat": now,
            "exp": now + timedelta(1),
        },
        "another-secret-that-is-at-least-32-bytes",
        algorithm="HS256",
    )
    unsigned = jwt.encode(
        {
            "sub": str(account["user"]["id"]),
            "type": "access",
            "iat": now,
            "exp": now + timedelta(1),
        },
        None,
        algorithm="none",
    )
    wrong_type = jwt.encode(
        {
            "sub": str(account["user"]["id"]),
            "type": "refresh",
            "iat": now,
            "exp": now + timedelta(1),
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    unknown_user, _ = create_access_token(10**12)

    assert (await client.get("/api/v1/users/me")).status_code == 401
    for token in ["garbage", expired, forged, unsigned, wrong_type, unknown_user]:
        response = await client.get("/api/v1/users/me", headers=bearer(token))
        assert response.status_code == 401, token
        assert response.headers["www-authenticate"] == "Bearer"


# --- Login rate limit -------------------------------------------------------------


async def login(client, email: str, password: str, **headers: str):
    return await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}, headers=headers
    )


@pytest.fixture
def behind_cloudfront(monkeypatch):
    monkeypatch.setattr(get_settings(), "forwarded_proxy_hops", 1)


def random_ip() -> str:
    """A documentation address (2001:db8::/32) of its own for each call."""
    return f"2001:db8::{randrange(16**4):x}:{randrange(16**4):x}:{randrange(16**4):x}"


async def test_login_attempts_per_email_are_limited(client, signup, behind_cloudfront):
    account = await signup()
    email = account["user"]["email"]
    # Successful sign-ins do not count against the email.
    for _ in range(get_settings().login_limit_per_email + 1):
        r = await login(client, email, account["password"], **{"X-Forwarded-For": random_ip()})
        assert r.status_code == 200
    for _ in range(get_settings().login_limit_per_email):
        # From a different address each time: the email's own limit is what stops it.
        r = await login(client, email, "wrong-password", **{"X-Forwarded-For": random_ip()})
        assert r.status_code == 401
    # Over the limit even with the right password, and in any spelling of the email.
    response = await login(
        client, email.upper(), account["password"], **{"X-Forwarded-For": random_ip()}
    )
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    # Other accounts are not affected.
    other = await signup()
    r = await login(
        client, other["user"]["email"], other["password"], **{"X-Forwarded-For": random_ip()}
    )
    assert r.status_code == 200


async def test_login_attempts_per_ip_are_limited(client, signup, behind_cloudfront):
    account = await signup()
    viewer = random_ip()
    for _ in range(get_settings().login_limit_per_ip):
        # Whatever the client puts in front, the address CloudFront appended counts.
        forwarded = f"{random_ip()}, {viewer}"
        r = await login(client, unique_email(), "wrong-password", **{"X-Forwarded-For": forwarded})
        assert r.status_code == 401
    r = await login(
        client, account["user"]["email"], account["password"], **{"X-Forwarded-For": viewer}
    )
    assert r.status_code == 429
    # Another address still gets in.
    r = await login(
        client, account["user"]["email"], account["password"], **{"X-Forwarded-For": random_ip()}
    )
    assert r.status_code == 200


def _request(headers: dict[str, str], peer: str = "203.0.113.9") -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": (peer, 1)})


def test_client_ip(behind_cloudfront, monkeypatch):
    assert client_ip(_request({"X-Forwarded-For": "1.1.1.1, 2.2.2.2"})) == "2.2.2.2"
    assert client_ip(_request({})) == "203.0.113.9"
    monkeypatch.setattr(get_settings(), "forwarded_proxy_hops", 0)
    assert client_ip(_request({"X-Forwarded-For": "1.1.1.1"})) == "203.0.113.9"
