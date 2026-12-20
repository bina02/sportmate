"""Sign up / log in with LINE and Google, against fake providers (no network)."""

import base64
import time
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import httpx
import jwt
import pytest

from app.api.deps import get_oauth_providers
from app.domain.enums import AuthProvider
from app.main import app
from app.services.oauth.providers import (
    ExternalAccount,
    GoogleProvider,
    LineProvider,
    OAuthError,
    code_challenge,
)
from tests.conftest import bearer, unique_email

SECRET = "line-channel-secret-for-tests-0123"


class FakeProvider:
    """Hands out whichever account the test registered for a code."""

    def __init__(self, name: AuthProvider) -> None:
        self.name = name
        self.accounts: dict[str, ExternalAccount] = {}
        self.last_verifier: str | None = None

    def authorize_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        return f"https://idp.example/{self.name}?state={state}&nonce={nonce}"

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalAccount:
        self.last_verifier = code_verifier
        if code not in self.accounts:
            raise OAuthError("invalid_grant")
        return self.accounts.pop(code)  # a code works once

    def issue(self, *, email: str | None = None, verified: bool = True, name: str = "Taro"):
        code = uuid4().hex
        subject = uuid4().hex
        self.accounts[code] = ExternalAccount(
            self.name, subject, email, verified, name, "https://img.example/a.png"
        )
        return code, subject


@pytest.fixture
def fakes():
    google, line = FakeProvider(AuthProvider.GOOGLE), FakeProvider(AuthProvider.LINE)
    app.dependency_overrides[get_oauth_providers] = lambda: {"google": google, "line": line}
    yield google, line
    app.dependency_overrides.pop(get_oauth_providers, None)


async def start(client, provider: str, purpose: str = "login") -> tuple[str, str]:
    r = await client.post(f"/api/v1/auth/oauth/{provider}/start", json={"purpose": purpose})
    assert r.status_code == 200, r.text
    query = parse_qs(urlparse(r.json()["authorize_url"]).query)
    return query["state"][0], r.json()["flow_token"]


async def callback(client, provider: str, code: str, **kwargs):
    state, flow = await start(client, provider)
    body = {"code": code, "state": state, "flow_token": flow} | kwargs
    return await client.post(f"/api/v1/auth/oauth/{provider}/callback", json=body)


def new_handle() -> str:
    return f"p_{uuid4().hex[:12]}"


def profile() -> dict:
    # Handles are unique and tests share one database, so each sign-up gets its own.
    return {
        "nickname": "たろう",
        "handle": new_handle(),
        "birth_date": "2000-04-01",
        "home_area": "那覇市",
    }


async def social_signup(client, provider: FakeProvider, **issue) -> tuple[dict, str]:
    code, subject = provider.issue(**issue)
    r = await callback(client, provider.name, code)
    assert r.status_code == 200, r.text
    assert r.json()["result"] == "signup_required"
    token = r.json()["signup_token"]
    r = await client.post("/api/v1/auth/oauth/signup", json={"signup_token": token} | profile())
    assert r.status_code == 201, r.text
    return r.json(), subject


async def test_providers_lists_configured_ones(client, fakes):
    r = await client.get("/api/v1/auth/oauth/providers")
    assert r.json() == {"providers": ["google", "line"]}


async def test_providers_is_empty_without_credentials(client):
    r = await client.get("/api/v1/auth/oauth/providers")
    assert r.json() == {"providers": []}
    r = await client.post("/api/v1/auth/oauth/google/start", json={})
    assert r.status_code == 404


async def test_google_signup_then_login(client, fakes):
    google, _ = fakes
    email = unique_email()
    code, subject = google.issue(email=email.upper(), name="Taro Yamada")
    r = await callback(client, "google", code)
    assert r.json()["result"] == "signup_required"
    assert r.json()["email"] == email
    assert r.json()["nickname"] == "Taro Yamada"

    r = await client.post(
        "/api/v1/auth/oauth/signup", json={"signup_token": r.json()["signup_token"]} | profile()
    )
    assert r.status_code == 201
    user = r.json()["user"]
    assert user["email"] == email
    assert user["avatar_url"] == "https://img.example/a.png"

    methods = await client.get("/api/v1/auth/identities", headers=bearer(r.json()["access_token"]))
    assert methods.json()["has_password"] is False
    assert [i["provider"] for i in methods.json()["identities"]] == ["google"]

    # Same Google account again: straight in, no form.
    google.accounts["again"] = ExternalAccount(AuthProvider.GOOGLE, subject, email, True, "x", None)
    r = await callback(client, "google", "again")
    assert r.json()["result"] == "signed_in"
    assert r.json()["session"]["user"]["id"] == user["id"]


async def test_line_without_email_creates_account_without_email(client, fakes):
    _, line = fakes
    data, _ = await social_signup(client, line, email=None)
    assert data["user"]["email"] is None


async def test_unverified_email_is_not_used_for_the_account(client, fakes):
    _, line = fakes
    data, _ = await social_signup(client, line, email=unique_email(), verified=False)
    assert data["user"]["email"] is None


async def test_existing_email_is_not_merged(client, fakes, signup):
    google, _ = fakes
    account = await signup()
    code, _ = google.issue(email=account["user"]["email"])
    r = await callback(client, "google", code)
    assert r.status_code == 409
    assert r.json()["detail"] == "email_in_use"


async def test_state_must_match(client, fakes):
    google, _ = fakes
    code, _ = google.issue(email=unique_email())
    r = await callback(client, "google", code, state="planted-by-attacker")
    assert r.status_code == 400
    assert code in google.accounts  # never exchanged


async def test_app_sign_in_marks_its_state_for_the_callback_page(client, fakes):
    google, _ = fakes
    r = await client.post(
        "/api/v1/auth/oauth/google/start", json={"purpose": "login", "client": "app"}
    )
    assert r.status_code == 200, r.text
    state = parse_qs(urlparse(r.json()["authorize_url"]).query)["state"][0]
    assert state.startswith("app.")
    # The web's own sign-ins are not marked, so the page finishes them itself.
    web_state, _ = await start(client, "google")
    assert not web_state.startswith("app.")
    # The app finishes the sign-in with the same callback as the web.
    code, _ = google.issue(email=unique_email())
    body = {"code": code, "state": state, "flow_token": r.json()["flow_token"]}
    r = await client.post("/api/v1/auth/oauth/google/callback", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["result"] == "signup_required"


async def test_app_sign_in_carries_the_apps_link_in_its_state(client, fakes):
    link = "exp://abc-anonymous-8081.exp.direct/--/auth/callback"
    r = await client.post(
        "/api/v1/auth/oauth/line/start",
        json={"purpose": "login", "client": "app", "app_return": link},
    )
    assert r.status_code == 200, r.text
    state = parse_qs(urlparse(r.json()["authorize_url"]).query)["state"][0]
    prefix, encoded, _ = state.split(".")
    assert prefix == "app"
    assert base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode() == link
    assert len(state) <= 256
    # Only the app's own links: the page must not send a code to a web site.
    for bad in ["https://evil.example/x", "javascript:alert(1)", "sportmate://x?y=1"]:
        r = await client.post(
            "/api/v1/auth/oauth/line/start",
            json={"purpose": "login", "client": "app", "app_return": bad},
        )
        assert r.status_code == 422, bad


async def test_flow_token_is_bound_to_provider_and_purpose(client, fakes):
    google, line = fakes
    state, flow = await start(client, "google")
    code, _ = line.issue()
    r = await client.post(
        "/api/v1/auth/oauth/line/callback", json={"code": code, "state": state, "flow_token": flow}
    )
    assert r.status_code == 400

    state, flow = await start(client, "google", purpose="link")
    code, _ = google.issue()
    r = await client.post(
        "/api/v1/auth/oauth/google/callback",
        json={"code": code, "state": state, "flow_token": flow},
    )
    assert r.status_code == 400


async def test_code_from_provider_is_rejected_when_reused(client, fakes):
    google, _ = fakes
    code, _ = google.issue(email=unique_email())
    assert (await callback(client, "google", code)).status_code == 200
    assert (await callback(client, "google", code)).status_code == 400


async def test_signup_token_checks_age_and_expiry(client, fakes):
    google, _ = fakes
    code, _ = google.issue(email=unique_email())
    token = (await callback(client, "google", code)).json()["signup_token"]
    r = await client.post(
        "/api/v1/auth/oauth/signup",
        json={"signup_token": token} | profile() | {"birth_date": "2020-01-01"},
    )
    assert r.status_code == 422

    r = await client.post("/api/v1/auth/oauth/signup", json={"signup_token": "garbage"} | profile())
    assert r.status_code == 400


async def test_same_signup_token_twice_makes_one_account(client, fakes):
    google, _ = fakes
    code, _ = google.issue(email=unique_email())
    token = (await callback(client, "google", code)).json()["signup_token"]
    body = {"signup_token": token} | profile()
    assert (await client.post("/api/v1/auth/oauth/signup", json=body)).status_code == 201
    r = await client.post("/api/v1/auth/oauth/signup", json=body)
    assert r.status_code == 409
    assert r.json()["detail"] == "identity_taken"


async def test_social_account_cannot_log_in_with_a_password(client, fakes):
    google, _ = fakes
    email = unique_email()
    await social_signup(client, google, email=email)
    r = await client.post("/api/v1/auth/login", json={"email": email, "password": "anything-1"})
    assert r.status_code == 401


async def link(client, provider: FakeProvider, token: str, **issue):
    state, flow = await start(client, provider.name, purpose="link")
    code, subject = provider.issue(**issue)
    r = await client.post(
        f"/api/v1/auth/oauth/{provider.name}/link",
        json={"code": code, "state": state, "flow_token": flow},
        headers=bearer(token),
    )
    return r, subject


async def test_password_user_links_line_and_logs_in_with_it(client, fakes, signup):
    _, line = fakes
    account = await signup()
    r, subject = await link(client, line, account["access_token"])
    assert r.status_code == 200, r.text
    assert r.json()["has_password"] is True
    assert [i["provider"] for i in r.json()["identities"]] == ["line"]

    line.accounts["c"] = ExternalAccount(AuthProvider.LINE, subject, None, False, "x", None)
    r = await callback(client, "line", "c")
    assert r.json()["result"] == "signed_in"
    assert r.json()["session"]["user"]["id"] == account["user"]["id"]


async def test_link_requires_sign_in_and_refuses_someone_elses_account(client, fakes, signup):
    google, _ = fakes
    owner, subject = await social_signup(client, google, email=unique_email())

    state, flow = await start(client, "google", purpose="link")
    r = await client.post(
        "/api/v1/auth/oauth/google/link", json={"code": "x", "state": state, "flow_token": flow}
    )
    assert r.status_code == 401

    other = await signup()
    state, flow = await start(client, "google", purpose="link")
    google.accounts["c"] = ExternalAccount(AuthProvider.GOOGLE, subject, None, True, "x", None)
    r = await client.post(
        "/api/v1/auth/oauth/google/link",
        json={"code": "c", "state": state, "flow_token": flow},
        headers=bearer(other["access_token"]),
    )
    assert r.status_code == 409


async def test_one_account_per_provider(client, fakes, signup):
    _, line = fakes
    account = await signup()
    assert (await link(client, line, account["access_token"]))[0].status_code == 200
    r, _ = await link(client, line, account["access_token"])
    assert r.status_code == 409


async def test_cannot_unlink_the_only_login_method(client, fakes):
    google, line = fakes
    data, _ = await social_signup(client, google, email=unique_email())
    headers = bearer(data["access_token"])
    r = await client.delete("/api/v1/auth/identities/google", headers=headers)
    assert r.status_code == 409

    assert (await link(client, line, data["access_token"]))[0].status_code == 200
    r = await client.delete("/api/v1/auth/identities/google", headers=headers)
    assert r.status_code == 204
    methods = await client.get("/api/v1/auth/identities", headers=headers)
    assert [i["provider"] for i in methods.json()["identities"]] == ["line"]


# --- Real provider classes against a fake token endpoint ---------------------------


def _token_endpoint(id_token: str, seen: list[httpx.Request]) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"access_token": "a", "id_token": id_token})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _claims(**overrides) -> dict:
    now = int(time.time())
    return {
        "iss": "https://access.line.me",
        "sub": "U123",
        "aud": "channel-1",
        "exp": now + 600,
        "iat": now,
        "nonce": "n1",
        "name": "LINE太郎",
        "email": "line@example.com",
    } | overrides


async def test_line_provider_verifies_hs256_id_token_and_sends_pkce():
    seen: list[httpx.Request] = []
    id_token = jwt.encode(_claims(), SECRET, algorithm="HS256")
    provider = LineProvider("channel-1", SECRET, "http://w/cb", _token_endpoint(id_token, seen))

    url = provider.authorize_url(state="s", nonce="n1", code_verifier="v" * 43)
    query = parse_qs(urlparse(url).query)
    assert query["code_challenge"] == [code_challenge("v" * 43)]
    assert query["code_challenge_method"] == ["S256"]

    account = await provider.exchange(code="c", code_verifier="v" * 43, nonce="n1")
    assert account.subject == "U123"
    assert account.email == "line@example.com"
    assert account.email_verified is False
    assert b"code_verifier=" + b"v" * 43 in seen[0].content


@pytest.mark.parametrize(
    ("secret", "claims"),
    [
        ("w" * 32, {}),
        (SECRET, {"aud": "other-channel"}),
        (SECRET, {"iss": "https://evil.example"}),
        (SECRET, {"nonce": "replayed"}),
        (SECRET, {"exp": int(time.time()) - 3600}),
    ],
)
async def test_line_provider_rejects_bad_id_tokens(secret, claims):
    id_token = jwt.encode(_claims(**claims), secret, algorithm="HS256")
    provider = LineProvider("channel-1", SECRET, "http://w/cb", _token_endpoint(id_token, []))
    with pytest.raises(OAuthError):
        await provider.exchange(code="c", code_verifier="v" * 43, nonce="n1")


async def test_google_provider_reads_verified_email():
    claims = _claims(iss="https://accounts.google.com", aud="gid", email_verified=True)
    id_token = jwt.encode(claims, "u" * 32, algorithm="HS256")
    provider = GoogleProvider("gid", "gsecret", "http://w/cb", _token_endpoint(id_token, []))
    account = await provider.exchange(code="c", code_verifier="v" * 43, nonce="n1")
    assert account.email_verified is True
    assert account.provider == AuthProvider.GOOGLE


async def test_signup_sets_the_handle_and_refuses_one_that_is_taken(client, fakes):
    google, _ = fakes
    handle = new_handle()
    r = await client.get(f"/api/v1/auth/handles/@{handle.upper()}")
    assert r.json() == {"handle": handle, "available": True}

    code, _ = google.issue(email=unique_email())
    token = (await callback(client, "google", code)).json()["signup_token"]
    # Typed with an @ and capitals; stored without.
    body = {"signup_token": token} | profile() | {"handle": f"@{handle.upper()}"}
    r = await client.post("/api/v1/auth/oauth/signup", json=body)
    assert r.status_code == 201, r.text
    assert r.json()["user"]["handle"] == handle
    assert (await client.get(f"/api/v1/auth/handles/{handle}")).json()["available"] is False

    # The next person gets 409 and can try another ID with the same sign-up token.
    code, _ = google.issue(email=unique_email())
    token = (await callback(client, "google", code)).json()["signup_token"]
    body = {"signup_token": token} | profile() | {"handle": handle}
    r = await client.post("/api/v1/auth/oauth/signup", json=body)
    assert (r.status_code, r.json()["detail"]) == (409, "handle_taken")
    r = await client.post("/api/v1/auth/oauth/signup", json=body | {"handle": new_handle()})
    assert r.status_code == 201, r.text


@pytest.mark.parametrize("handle", ["ab", "a" * 21, "ken ta", "けんた", "ken-ta", "admin", None])
async def test_signup_needs_a_well_formed_handle(client, fakes, handle):
    google, _ = fakes
    code, _ = google.issue(email=unique_email())
    token = (await callback(client, "google", code)).json()["signup_token"]
    body = {"signup_token": token} | profile() | {"handle": handle}
    r = await client.post("/api/v1/auth/oauth/signup", json=body)
    assert r.status_code == 422
    if handle:
        r = await client.get(f"/api/v1/auth/handles/{handle}")
        assert r.json()["available"] is False
