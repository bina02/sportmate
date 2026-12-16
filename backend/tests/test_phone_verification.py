"""Phone verification (Firebase SMS) and keeping the attendance record across 退会."""

import base64
import json
import random
import time
from uuid import uuid4

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import update

from app.api.deps import get_phone_token_verifier, phone_verification_required
from app.core.database import SessionLocal
from app.domain.account_keys import UnsupportedPhoneError, normalize_phone
from app.domain.enums import Attendance, AuthProvider
from app.main import app
from app.models import Participation
from app.services.oauth.providers import ExternalAccount
from app.services.phone_verification import (
    FirebasePhoneTokenVerifier,
    InvalidPhoneTokenError,
)
from tests.conftest import bearer
from tests.test_account_deletion import deleted_ok
from tests.test_min_players import move_start
from tests.test_oauth import callback, fakes, social_signup, start  # noqa: F401 (fixture)
from tests.test_participations import create_game, join, joined_ok
from tests.test_social import uid

ME = "/api/v1/users/me"


def random_mobile() -> str:
    """Tests share one database, so every test gets numbers of its own."""
    return f"090{random.randrange(10**8):08d}"


class FakeVerifier:
    """Stands in for Firebase: the token `phone:<number>` vouches for that number."""

    async def verify(self, id_token: str) -> str:
        if not id_token.startswith("phone:"):
            raise InvalidPhoneTokenError("bad token")
        return id_token.removeprefix("phone:")


@pytest.fixture
def phone_required():
    app.dependency_overrides[get_phone_token_verifier] = FakeVerifier
    app.dependency_overrides[phone_verification_required] = lambda: True
    yield
    app.dependency_overrides.pop(get_phone_token_verifier, None)
    app.dependency_overrides.pop(phone_verification_required, None)


async def verify(client, user: dict, number: str) -> httpx.Response:
    return await client.post(
        f"{ME}/phone",
        headers=bearer(user["access_token"]),
        json={"id_token": f"phone:{number}"},
    )


async def verified_ok(client, user: dict, number: str) -> dict:
    response = await verify(client, user, number)
    assert response.status_code == 200, response.text
    return response.json()


async def record_of(client, viewer: dict, player_id: int) -> dict:
    response = await client.get(
        f"/api/v1/users/{player_id}", headers=bearer(viewer["access_token"])
    )
    assert response.status_code == 200, response.text
    return response.json()["attendance"]


async def no_shows(client, host: dict, player: dict, count: int) -> None:
    """`count` past games in which the player did not turn up."""
    for _ in range(count):
        game = await create_game(client, host)
        await joined_ok(client, game, player)
        await move_start(game, hours_ahead=-27)
        async with SessionLocal() as session:
            await session.execute(
                update(Participation)
                .where(Participation.game_id == game["id"], Participation.user_id == uid(player))
                .values(attendance=Attendance.NO_SHOW)
            )
            await session.commit()


# --- Numbers ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    ["090-1234-5678", "09012345678", "+81 90 1234 5678", "+819012345678", "819012345678"],
)
def test_japanese_mobile_numbers_are_normalised(raw):
    # E.164 drops the domestic leading 0.
    assert normalize_phone(raw) == "+819012345678"


@pytest.mark.parametrize("raw", ["+1 (202) 555-0123", "+1 202.555.0123", "+12025550123"])
def test_us_numbers_are_accepted(raw):
    assert normalize_phone(raw) == "+12025550123"


@pytest.mark.parametrize(
    "raw",
    ["03-1234-5678", "+442071234567", "+1 012 555 0123", "2025550123", "0901234567", "hello"],
)
def test_landlines_and_other_countries_are_refused(raw):
    with pytest.raises(UnsupportedPhoneError):
        normalize_phone(raw)


# --- Gate -------------------------------------------------------------------------


async def test_joining_and_hosting_wait_for_a_verified_phone(
    client, signup, sports, phone_required
):
    host, player = await signup(nickname="ホスト"), await signup()
    me = (await client.get(ME, headers=bearer(host["access_token"]))).json()
    assert me["identity_verified"] is False

    response = await client.post(
        "/api/v1/games", headers=bearer(host["access_token"]), json={"sport": "futsal"}
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Phone verification required"

    me = await verified_ok(client, host, random_mobile())
    assert me["identity_verified"] is True
    game = await create_game(client, host)

    response = await join(client, game, player)
    assert response.status_code == 403
    assert response.json()["detail"] == "Phone verification required"
    await verified_ok(client, player, random_mobile())
    await joined_ok(client, game, player)


async def test_line_signup_needs_no_sms(client, sports, fakes, phone_required):  # noqa: F811
    _, line = fakes
    data, _ = await social_signup(client, line, email=None)
    # LINE only registers people with a phone number, so the LINE account stands in.
    assert data["user"]["identity_verified"] is True


async def test_google_signup_still_verifies(client, sports, fakes, phone_required):  # noqa: F811
    google, _ = fakes
    data, _ = await social_signup(client, google)
    assert data["user"]["identity_verified"] is False


# --- One number, one active account -----------------------------------------------


async def test_a_number_belongs_to_one_active_account(client, signup, phone_required):
    a, b = await signup(), await signup()
    number = random_mobile()
    await verified_ok(client, a, number)
    # Again with the same number, written another way: nothing changes.
    await verified_ok(client, a, "+81" + number[1:])

    response = await verify(client, b, number)
    assert response.status_code == 409
    assert response.json()["detail"] == "Phone number in use"

    response = await verify(client, a, random_mobile())
    assert response.status_code == 409
    assert response.json()["detail"] == "Another phone number is already verified"


async def test_bad_tokens_and_numbers_are_refused(client, signup, phone_required):
    user = await signup()
    response = await client.post(
        f"{ME}/phone", headers=bearer(user["access_token"]), json={"id_token": "forged"}
    )
    assert response.status_code == 401
    assert (await verify(client, user, "+442071234567")).status_code == 422
    assert (await verify(client, user, "03-1234-5678")).status_code == 422


async def test_without_firebase_the_endpoint_is_off(client, signup):
    user = await signup()
    assert (await verify(client, user, random_mobile())).status_code == 404


# --- The record follows the number ------------------------------------------------


async def test_no_shows_come_back_when_the_same_number_signs_up_again(
    client, signup, sports, phone_required
):
    host, viewer = await signup(nickname="ホスト"), await signup()
    await verified_ok(client, host, random_mobile())
    number = random_mobile()

    old = await signup()
    await verified_ok(client, old, number)
    await no_shows(client, host, old, 3)
    assert (await record_of(client, viewer, uid(old)))["no_show"] == 3

    await deleted_ok(client, old)

    new = await signup()
    # A fresh account starts clean...
    assert (await record_of(client, viewer, uid(new)))["no_show"] == 0
    # ...until it verifies the number the deleted one had.
    await verified_ok(client, new, number)
    record = await record_of(client, viewer, uid(new))
    assert record["no_show"] == 3
    assert record["attendance_rate"] == 0.0

    # And again after a second deletion: both earlier accounts count.
    await no_shows(client, host, new, 1)
    await deleted_ok(client, new)
    third = await signup()
    await verified_ok(client, third, number)
    assert (await record_of(client, viewer, uid(third)))["no_show"] == 4


async def test_no_shows_come_back_with_the_same_line_account(
    client,
    signup,
    sports,
    fakes,  # noqa: F811
    phone_required,
):
    _, line = fakes
    host, viewer = await signup(nickname="ホスト"), await signup()
    await verified_ok(client, host, random_mobile())

    old, subject = await social_signup(client, line, email=None)
    await no_shows(client, host, old, 2)
    await deleted_ok(client, old, password=None)

    line.accounts["again"] = ExternalAccount(AuthProvider.LINE, subject, None, False, "x", None)
    r = await callback(client, "line", "again")
    assert r.json()["result"] == "signup_required"
    r = await client.post(
        "/api/v1/auth/oauth/signup",
        json={
            "signup_token": r.json()["signup_token"],
            "nickname": "たろう",
            "birth_date": "2000-04-01",
        },
    )
    assert r.status_code == 201, r.text
    assert (await record_of(client, viewer, r.json()["user"]["id"]))["no_show"] == 2


# --- One LINE account, one active account -----------------------------------------


async def link_line(client, token: str, subject: str, line) -> httpx.Response:
    state, flow = await start(client, "line", purpose="link")
    line.accounts["link"] = ExternalAccount(AuthProvider.LINE, subject, None, False, "x", None)
    return await client.post(
        "/api/v1/auth/oauth/line/link",
        json={"code": "link", "state": state, "flow_token": flow},
        headers=bearer(token),
    )


async def is_verified(client, user: dict) -> bool:
    me = await client.get(ME, headers=bearer(user["access_token"]))
    return me.json()["identity_verified"]


async def test_a_line_account_verifies_one_active_account(
    client,
    signup,
    fakes,  # noqa: F811
    phone_required,
):
    _, line = fakes
    first, second = await signup(), await signup()
    subject = uuid4().hex
    assert (await link_line(client, first["access_token"], subject, line)).status_code == 200
    assert await is_verified(client, first)

    # Unlinked: the account is no longer verified, and the LINE account stays its own.
    r = await client.delete("/api/v1/auth/identities/line", headers=bearer(first["access_token"]))
    assert r.status_code == 204
    assert not await is_verified(client, first)
    r = await link_line(client, second["access_token"], subject, line)
    assert (r.status_code, r.json()["detail"]) == (409, "line_in_use")
    assert not await is_verified(client, second)

    # Nor can it sign up a fresh account.
    line.accounts["login"] = ExternalAccount(AuthProvider.LINE, subject, None, False, "x", None)
    r = await callback(client, "line", "login")
    assert r.json()["result"] == "signup_required"
    r = await client.post(
        "/api/v1/auth/oauth/signup",
        json={
            "signup_token": r.json()["signup_token"],
            "nickname": "x",
            "birth_date": "2000-04-01",
        },
    )
    assert (r.status_code, r.json()["detail"]) == (409, "line_in_use")

    # Its own account may link it again, and is verified again.
    assert (await link_line(client, first["access_token"], subject, line)).status_code == 200
    assert await is_verified(client, first)

    # Once that account is deleted, the LINE account is free (and brings its record).
    await deleted_ok(client, first)
    assert (await link_line(client, second["access_token"], subject, line)).status_code == 200
    assert await is_verified(client, second)


async def test_unlinking_line_keeps_a_phone_verification(
    client,
    signup,
    fakes,  # noqa: F811
    phone_required,
):
    _, line = fakes
    user = await signup()
    await verified_ok(client, user, random_mobile())
    assert (await link_line(client, user["access_token"], uuid4().hex, line)).status_code == 200
    r = await client.delete("/api/v1/auth/identities/line", headers=bearer(user["access_token"]))
    assert r.status_code == 204
    assert await is_verified(client, user)


async def test_a_second_line_account_does_not_verify(
    client,
    signup,
    fakes,  # noqa: F811
    phone_required,
):
    _, line = fakes
    user = await signup()
    assert (await link_line(client, user["access_token"], uuid4().hex, line)).status_code == 200
    await client.delete("/api/v1/auth/identities/line", headers=bearer(user["access_token"]))
    # Another LINE account is a way to log in, but the account keeps its first LINE key.
    assert (await link_line(client, user["access_token"], uuid4().hex, line)).status_code == 200
    assert not await is_verified(client, user)


async def test_us_number_follows_the_record_too(client, signup, phone_required):
    old, new = await signup(), await signup()
    number = f"+1 (671) 555-{random.randrange(10**4):04d}"
    await verified_ok(client, old, number)
    # Written another way, it is the same number.
    assert (
        await verify(client, new, number.replace(" ", "").replace("(", "").replace(")", ""))
    ).status_code == 409
    await deleted_ok(client, old)
    await verified_ok(client, new, number)


async def test_a_number_from_a_deleted_account_can_be_used_again(client, signup, phone_required):
    old, new = await signup(), await signup()
    number = random_mobile()
    await verified_ok(client, old, number)
    assert (await verify(client, new, number)).status_code == 409
    await deleted_ok(client, old)
    await verified_ok(client, new, number)


# --- Firebase ID tokens -----------------------------------------------------------

PROJECT = "sportmate-test"


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwks(private_key) -> dict:
    numbers = private_key.public_key().public_numbers()

    def b64(n: int) -> str:
        raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    return {
        "keys": [
            {
                "kty": "RSA",
                "alg": "RS256",
                "use": "sig",
                "kid": "k1",
                "n": b64(numbers.n),
                "e": b64(numbers.e),
            }
        ]
    }


def firebase_token(private_key, **changes) -> str:
    now = int(time.time())
    claims = {
        "iss": f"https://securetoken.google.com/{PROJECT}",
        "aud": PROJECT,
        "sub": "firebase-uid",
        "iat": now,
        "exp": now + 3600,
        "auth_time": now,
        "phone_number": "+819012345678",
        "firebase": {"sign_in_provider": "phone"},
    } | changes
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "k1"})


@pytest.fixture
def firebase(signing_key):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url)
        return httpx.Response(
            200,
            content=json.dumps(_jwks(signing_key)),
            headers={"cache-control": "public, max-age=19000"},
        )

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return FirebasePhoneTokenVerifier(PROJECT, http), calls


async def test_firebase_token_gives_the_phone_number(firebase, signing_key):
    verifier, calls = firebase
    assert await verifier.verify(firebase_token(signing_key)) == "+819012345678"
    await verifier.verify(firebase_token(signing_key))
    assert len(calls) == 1  # keys are cached as Google's Cache-Control allows


@pytest.mark.parametrize(
    "changes",
    [
        {"aud": "another-project"},
        {"iss": "https://securetoken.google.com/another-project"},
        {"exp": int(time.time()) - 3600},
        {"auth_time": int(time.time()) - 3600},  # signed in too long ago
        {"firebase": {"sign_in_provider": "google.com"}},
        {"phone_number": None},
    ],
)
async def test_firebase_token_checks(firebase, signing_key, changes):
    verifier, _ = firebase
    with pytest.raises(InvalidPhoneTokenError):
        await verifier.verify(firebase_token(signing_key, **changes))


async def test_firebase_token_signed_by_someone_else(firebase):
    verifier, _ = firebase
    stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(InvalidPhoneTokenError):
        await verifier.verify(firebase_token(stranger))
