from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import get_settings
from app.core.security import create_access_token
from tests.conftest import bearer, unique_email


async def test_signup_returns_token_and_profile(client, signup):
    email = unique_email()
    data = await signup(email=email.upper(), home_area="那覇市")

    assert data["token_type"] == "bearer"
    assert data["expires_in"] == get_settings().access_token_expire_minutes * 60
    user = data["user"]
    assert user["email"] == email  # stored lowercased
    assert user["home_area"] == "那覇市"
    assert user["student_type"] == "NONE"
    assert user["sports"] == []
    assert "password" not in user and "password_hash" not in user

    me = await client.get("/api/v1/users/me", headers=bearer(data["access_token"]))
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]


async def test_signup_rejects_duplicate_email_case_insensitively(client, signup):
    email = unique_email()
    await signup(email=email)
    response = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": email.upper(),
            "password": "another-password",
            "nickname": "x",
            "birth_date": "2000-01-01",
        },
    )
    assert response.status_code == 409


async def test_signup_validates_input(client):
    base = {
        "email": unique_email(),
        "password": "long-enough-pw",
        "nickname": "x",
        "birth_date": "2000-01-01",
    }
    cases = [
        {"email": "not-an-email"},
        {"password": "short"},
        {"nickname": ""},
        {"home_area": "東京都"},
        {"student_type": "ELEMENTARY"},
    ]
    for override in cases:
        response = await client.post("/api/v1/auth/signup", json=base | override)
        assert response.status_code == 422, override


async def test_signup_requires_minimum_age(client):
    almost_13 = datetime.now(UTC).date().replace(year=datetime.now(UTC).year - 13) + timedelta(
        days=1
    )
    response = await client.post(
        "/api/v1/auth/signup",
        json={
            "email": unique_email(),
            "password": "long-enough-pw",
            "nickname": "x",
            "birth_date": almost_13.isoformat(),
        },
    )
    assert response.status_code == 422
    assert "13" in response.json()["detail"]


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
