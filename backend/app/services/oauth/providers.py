"""LINE and Google as OpenID Connect providers.

Both run the authorization code flow with PKCE: the browser is sent to the provider,
comes back to the web app with a one-time `code`, and the API swaps that code for an
ID token over a direct TLS connection, authenticated with the client secret.

Because the ID token comes straight from the provider's token endpoint and not through
the browser, OpenID Connect Core 3.1.3.7 lets the TLS connection stand in for checking
Google's RS256 signature. LINE's web login tokens are HS256 with the channel secret, so
those are checked anyway. Issuer, audience, expiry and nonce are always checked.
"""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlencode

import httpx
import jwt

from app.core.config import Settings
from app.domain.enums import AuthProvider


class OAuthError(Exception):
    """The provider refused the code, or its ID token did not check out."""


@dataclass(frozen=True)
class ExternalAccount:
    provider: AuthProvider
    subject: str
    email: str | None
    # Whether the provider vouches that the user controls the email.
    email_verified: bool
    name: str | None
    picture: str | None


class OAuthProvider(Protocol):
    name: AuthProvider

    def authorize_url(self, *, state: str, nonce: str, code_verifier: str) -> str: ...

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalAccount: ...


def code_challenge(code_verifier: str) -> str:
    """PKCE S256: base64url(sha256(verifier)) without padding."""
    digest = hashlib.sha256(code_verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


class _OidcProvider:
    name: AuthProvider
    authorize_endpoint: str
    token_endpoint: str
    issuers: frozenset[str]
    scope: str

    def __init__(
        self, client_id: str, client_secret: str, redirect_uri: str, http: httpx.AsyncClient
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._http = http

    def authorize_url(self, *, state: str, nonce: str, code_verifier: str) -> str:
        params = {
            "response_type": "code",
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "scope": self.scope,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge(code_verifier),
            "code_challenge_method": "S256",
        } | self.extra_authorize_params()
        return f"{self.authorize_endpoint}?{urlencode(params)}"

    def extra_authorize_params(self) -> dict[str, str]:
        return {}

    async def exchange(self, *, code: str, code_verifier: str, nonce: str) -> ExternalAccount:
        try:
            response = await self._http.post(
                self.token_endpoint,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self._redirect_uri,
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "code_verifier": code_verifier,
                },
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise OAuthError(f"{self.name} token endpoint unreachable") from exc
        if response.status_code != 200:
            # The body says why (e.g. invalid_grant for a reused code); never the secret.
            raise OAuthError(f"{self.name} refused the code: {response.text[:200]}")
        id_token = response.json().get("id_token")
        if not id_token:
            raise OAuthError(f"{self.name} returned no ID token")
        claims = self.decode_id_token(id_token)
        if claims.get("iss") not in self.issuers:
            raise OAuthError("ID token from an unexpected issuer")
        if claims.get("nonce") != nonce:
            # Ties the token to this login attempt, so a token from another one is refused.
            raise OAuthError("ID token nonce does not match")
        return self.to_account(claims)

    def decode_id_token(self, id_token: str) -> dict:
        raise NotImplementedError

    def to_account(self, claims: dict) -> ExternalAccount:
        raise NotImplementedError

    def _verify_claims(self, id_token: str, *, algorithm: str, key: str | None = None) -> dict:
        try:
            return jwt.decode(
                id_token,
                key=key or "",
                algorithms=[algorithm],
                audience=self._client_id,
                options={
                    "require": ["iss", "sub", "aud", "exp"],
                    "verify_signature": key is not None,
                },
                leeway=60,
            )
        except jwt.PyJWTError as exc:
            raise OAuthError(f"invalid ID token: {exc}") from exc


class GoogleProvider(_OidcProvider):
    name = AuthProvider.GOOGLE
    authorize_endpoint = "https://accounts.google.com/o/oauth2/v2/auth"
    token_endpoint = "https://oauth2.googleapis.com/token"
    issuers = frozenset({"https://accounts.google.com", "accounts.google.com"})
    scope = "openid email profile"

    def extra_authorize_params(self) -> dict[str, str]:
        # Let a user with several Google accounts pick one instead of reusing the last.
        return {"prompt": "select_account"}

    def decode_id_token(self, id_token: str) -> dict:
        # Received directly from Google over TLS (see the module docstring).
        return self._verify_claims(id_token, algorithm="RS256")

    def to_account(self, claims: dict) -> ExternalAccount:
        return ExternalAccount(
            provider=self.name,
            subject=str(claims["sub"]),
            email=claims.get("email"),
            email_verified=claims.get("email_verified") is True,
            name=claims.get("name"),
            picture=claims.get("picture"),
        )


class LineProvider(_OidcProvider):
    name = AuthProvider.LINE
    authorize_endpoint = "https://access.line.me/oauth2/v2.1/authorize"
    token_endpoint = "https://api.line.me/oauth2/v2.1/token"
    issuers = frozenset({"https://access.line.me"})
    # No `email` scope: it needs a separate permission review by LINE, and a LINE email
    # would not be trusted for anything anyway (see to_account). The account is found
    # by `sub`; the user can still add an email later.
    scope = "openid profile"

    def decode_id_token(self, id_token: str) -> dict:
        return self._verify_claims(id_token, algorithm="HS256", key=self._client_secret)

    def to_account(self, claims: dict) -> ExternalAccount:
        return ExternalAccount(
            provider=self.name,
            subject=str(claims["sub"]),
            email=claims.get("email"),
            # LINE does not say whether the user proved the address, so it is never
            # used to decide which SportMate account the login belongs to.
            email_verified=False,
            name=claims.get("name"),
            picture=claims.get("picture"),
        )


# One connection pool for calls to the providers' token endpoints, closed on shutdown.
oauth_http = httpx.AsyncClient(timeout=httpx.Timeout(10.0))


def build_providers(settings: Settings, http: httpx.AsyncClient) -> dict[str, OAuthProvider]:
    """The providers whose credentials are configured, by name."""
    providers: dict[str, OAuthProvider] = {}
    if settings.google_client_id and settings.google_client_secret:
        providers[AuthProvider.GOOGLE] = GoogleProvider(
            settings.google_client_id,
            settings.google_client_secret,
            settings.oauth_redirect_uri(AuthProvider.GOOGLE),
            http,
        )
    if settings.line_channel_id and settings.line_channel_secret:
        providers[AuthProvider.LINE] = LineProvider(
            settings.line_channel_id,
            settings.line_channel_secret,
            settings.oauth_redirect_uri(AuthProvider.LINE),
            http,
        )
    return providers
