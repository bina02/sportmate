"""Phone verification by SMS, with Firebase Authentication sending the code.

The app asks Firebase to text a code to the number (Firebase runs reCAPTCHA and the
SMS), the user types it in, and Firebase hands the app an ID token whose
`phone_number` claim is the verified number. The app passes that token here. We check
Google's signature and keep only an HMAC of the number (app/domain/account_keys.py).
See docs/phone-verification.md.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Protocol

import httpx
import jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.account_keys import account_key, normalize_phone
from app.domain.enums import AccountKeyKind
from app.models import User
from app.repositories.account_key_repository import AccountKeyRepository

# Google's public keys for Firebase ID tokens, as a JWK set.
FIREBASE_JWKS_URL = (
    "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com"
)
# The token must come from a sign-in this recent: an old token that leaked from a
# browser cannot be replayed to claim the number later.
MAX_TOKEN_AGE_SECONDS = 10 * 60


class InvalidPhoneTokenError(Exception):
    """The Firebase ID token did not check out, or is not from a phone sign-in."""


class PhoneInUseError(Exception):
    """Another account that has not been deleted already verified this number."""


class PhoneAlreadyVerifiedError(Exception):
    """The account verified a different number before; it cannot be swapped."""


class PhoneTokenVerifier(Protocol):
    async def verify(self, id_token: str) -> str:
        """The phone number (E.164) the token vouches for."""
        ...


class FirebasePhoneTokenVerifier:
    """Checks a Firebase ID token as Firebase's docs describe, without the Admin SDK.

    RS256 signed by one of Google's published keys, audience = project id, issuer =
    https://securetoken.google.com/<project id>, not expired, issued after sign-in.
    """

    def __init__(self, project_id: str, http: httpx.AsyncClient) -> None:
        self._project_id = project_id
        self._http = http
        self._keys: dict[str, jwt.PyJWK] = {}
        self._keys_expire_at = 0.0

    async def _signing_key(self, kid: str) -> jwt.PyJWK:
        # Google rotates the keys every few days and says how long to cache them.
        if kid not in self._keys or time.monotonic() >= self._keys_expire_at:
            try:
                response = await self._http.get(FIREBASE_JWKS_URL)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise InvalidPhoneTokenError("cannot fetch Google's signing keys") from exc
            keys = jwt.PyJWKSet.from_dict(response.json())
            self._keys = {key.key_id: key for key in keys.keys if key.key_id}
            self._keys_expire_at = time.monotonic() + _max_age(response)
        key = self._keys.get(kid)
        if key is None:
            raise InvalidPhoneTokenError("token signed with an unknown key")
        return key

    async def verify(self, id_token: str) -> str:
        try:
            header = jwt.get_unverified_header(id_token)
        except jwt.PyJWTError as exc:
            raise InvalidPhoneTokenError(f"malformed token: {exc}") from exc
        if header.get("alg") != "RS256":
            raise InvalidPhoneTokenError("unexpected algorithm")
        key = await self._signing_key(str(header.get("kid", "")))
        try:
            claims = jwt.decode(
                id_token,
                key=key,
                algorithms=["RS256"],
                audience=self._project_id,
                issuer=f"https://securetoken.google.com/{self._project_id}",
                options={"require": ["iss", "aud", "exp", "iat", "sub", "auth_time"]},
                leeway=60,
            )
        except jwt.PyJWTError as exc:
            raise InvalidPhoneTokenError(f"invalid token: {exc}") from exc
        if not claims["sub"] or claims["auth_time"] > time.time() + 60:
            raise InvalidPhoneTokenError("invalid subject or sign-in time")
        if time.time() - claims["auth_time"] > MAX_TOKEN_AGE_SECONDS:
            raise InvalidPhoneTokenError("sign-in is too old; verify the number again")
        if claims.get("firebase", {}).get("sign_in_provider") != "phone":
            raise InvalidPhoneTokenError("not a phone sign-in")
        phone = claims.get("phone_number")
        if not isinstance(phone, str):
            raise InvalidPhoneTokenError("token carries no phone number")
        return phone


def _max_age(response: httpx.Response) -> int:
    for part in response.headers.get("cache-control", "").split(","):
        name, _, value = part.strip().partition("=")
        if name == "max-age" and value.isdigit():
            return int(value)
    return 3600


class PhoneVerificationService:
    def __init__(
        self,
        session: AsyncSession,
        keys: AccountKeyRepository,
        verifier: PhoneTokenVerifier,
        secret: str,
    ) -> None:
        self._session = session
        self._keys = keys
        self._verifier = verifier
        self._secret = secret

    async def verify(self, user: User, id_token: str) -> None:
        """Tie the number in the Firebase token to the user's account.

        Raises InvalidPhoneTokenError, UnsupportedPhoneError (not a Japanese mobile or US number),
        PhoneInUseError or PhoneAlreadyVerifiedError. Verifying the same number again
        is a no-op. A deleted account's number can be verified again, and the new
        account then carries that account's attendance record.
        """
        phone = normalize_phone(await self._verifier.verify(id_token))
        key_hash = account_key(self._secret, AccountKeyKind.PHONE, phone)

        await self._keys.lock(AccountKeyKind.PHONE, key_hash)
        current = await self._keys.get(user.id, AccountKeyKind.PHONE)
        if current is not None and current != key_hash:
            raise PhoneAlreadyVerifiedError
        holder = await self._keys.active_holder(AccountKeyKind.PHONE, key_hash)
        if holder is not None and holder != user.id:
            raise PhoneInUseError
        await self._keys.put(user.id, AccountKeyKind.PHONE, key_hash)
        if user.identity_verified_at is None:
            user.identity_verified_at = datetime.now(UTC)
        await self._session.commit()
