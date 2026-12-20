"""Social sign-up, log-in and account linking on top of the providers in `providers.py`.

Flow (docs/auth.md):

1. `start` makes a random `state`, `nonce` and PKCE verifier and returns the provider's
   authorize URL plus a signed `flow_token` holding all three. The web app keeps the
   flow token in sessionStorage while the browser visits the provider.
2. The provider sends the browser back with `code` and `state`. The web app posts them
   with the flow token. The state must equal the one in the flow token, which only the
   tab that started the flow has, so a link planted by someone else (login CSRF) fails.
3. The code is exchanged for an ID token. A known account logs in. An unknown one gets
   a `signup_token` and the web app asks for the fields a profile needs (birth date for
   the age check, nickname); `complete_signup` then creates the user.
"""

import base64
import secrets
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import InvalidTokenError, create_purpose_token, decode_purpose_token
from app.domain.enums import AuthProvider
from app.models import User, UserIdentity
from app.repositories.account_key_repository import AccountKeyRepository
from app.repositories.identity_repository import IdentityRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import MIN_AGE, AgeRequirementError, age_on, normalize_email
from app.services.oauth.providers import ExternalAccount, OAuthProvider
from app.services.user_service import HandleTakenError

FLOW_TOKEN = "oauth_flow"
SIGNUP_TOKEN = "oauth_signup"
# Long enough to sign in at the provider (including a 2-step check), short enough that
# a leaked token is useless soon after.
FLOW_LIFETIME = timedelta(minutes=10)
SIGNUP_LIFETIME = timedelta(minutes=30)


class UnknownProviderError(Exception):
    """Not a provider name, or one whose credentials are not configured."""


APP_STATE_PREFIX = "app."


class InvalidFlowError(Exception):
    """Expired or tampered flow/sign-up token, or a state that does not match."""


class EmailBelongsToAnotherAccountError(Exception):
    """An account with this email exists and is not linked to the external account."""


class IdentityTakenError(Exception):
    """The external account is already linked to a different user."""


class ProviderAlreadyLinkedError(Exception):
    """The user already has another account of this provider linked."""


class LastLoginMethodError(Exception):
    """Unlinking would leave the user no way to log in."""


@dataclass(frozen=True)
class SignedIn:
    user: User


@dataclass(frozen=True)
class SignupRequired:
    signup_token: str
    email: str | None
    nickname: str | None


@dataclass(frozen=True)
class SocialProfile:
    nickname: str
    handle: str
    birth_date: date
    home_area: str | None


class OAuthService:
    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        identities: IdentityRepository,
        providers: dict[str, OAuthProvider],
    ) -> None:
        self._session = session
        self._users = users
        self._identities = identities
        self._providers = providers
        self._keys = AccountKeyRepository(session)

    def enabled_providers(self) -> list[str]:
        return sorted(self._providers)

    def _provider(self, name: str) -> OAuthProvider:
        provider = self._providers.get(name)
        if provider is None:
            raise UnknownProviderError(name)
        return provider

    def start(
        self, provider_name: str, purpose: str, client: str = "web", app_return: str | None = None
    ) -> tuple[str, str]:
        """Return (authorize URL, flow token) for `purpose` "login" or "link".

        The provider can only send the browser back to the web app's callback page. For a
        sign-in the mobile app started (`client` "app"), the state starts with APP_STATE_PREFIX,
        which tells that page to hand the code over to the app. `app_return`, the app's own
        link (an exp:// one in Expo Go), rides in the state too: "app.<base64url link>.<random>".
        """
        provider = self._provider(provider_name)
        state = secrets.token_urlsafe(24)
        if client == "app":
            link = ""
            if app_return:
                link = base64.urlsafe_b64encode(app_return.encode()).decode().rstrip("=") + "."
            state = APP_STATE_PREFIX + link + state
        nonce = secrets.token_urlsafe(24)
        # RFC 7636: 43-128 characters; 48 random bytes encode to 64.
        verifier = secrets.token_urlsafe(48)
        flow_token = create_purpose_token(
            FLOW_TOKEN,
            {
                "provider": provider.name.value,
                "purpose": purpose,
                "state": state,
                "nonce": nonce,
                "verifier": verifier,
            },
            FLOW_LIFETIME,
        )
        url = provider.authorize_url(state=state, nonce=nonce, code_verifier=verifier)
        return url, flow_token

    async def _finish_flow(
        self, provider_name: str, purpose: str, code: str, state: str, flow_token: str
    ) -> ExternalAccount:
        provider = self._provider(provider_name)
        try:
            flow = decode_purpose_token(flow_token, FLOW_TOKEN)
        except InvalidTokenError as exc:
            raise InvalidFlowError("sign-in took too long or was tampered with") from exc
        if (
            flow.get("provider") != provider.name.value
            or flow.get("purpose") != purpose
            # Constant-time, though the state is not secret once it is in the URL.
            or not secrets.compare_digest(str(flow.get("state", "")), state)
        ):
            raise InvalidFlowError("state does not match")
        return await provider.exchange(
            code=code, code_verifier=flow["verifier"], nonce=flow["nonce"]
        )

    async def login(
        self, provider_name: str, code: str, state: str, flow_token: str
    ) -> SignedIn | SignupRequired:
        account = await self._finish_flow(provider_name, "login", code, state, flow_token)

        identity = await self._identities.find(account.provider, account.subject)
        if identity is not None:
            user = await self._users.get(identity.user_id, with_profile=True)
            assert user is not None  # the FK cascades, so a linked user exists
            return SignedIn(user)

        email = normalize_email(account.email) if account.email else None
        if email and await self._users.get_by_email(email) is not None:
            # Never merge into an existing account on the strength of a matching email.
            # Sign-up does not verify emails, so the existing account may have been made
            # by someone else with this address, waiting for the real owner to link
            # ("pre-account takeover"). The owner logs in with the password and links
            # LINE/Google from settings instead, which proves they control both.
            raise EmailBelongsToAnotherAccountError

        signup_token = create_purpose_token(
            SIGNUP_TOKEN,
            {
                "provider": account.provider.value,
                "sub": account.subject,
                # Only a verified email becomes the account's email; LINE's never does.
                "email": email if account.email_verified else None,
                "identity_email": email,
                "picture": account.picture,
            },
            SIGNUP_LIFETIME,
        )
        nickname = (account.name or "").strip()[:50] or None
        return SignupRequired(signup_token, email if account.email_verified else None, nickname)

    async def complete_signup(
        self, signup_token: str, profile: SocialProfile, *, today: date | None = None
    ) -> User:
        try:
            claims = decode_purpose_token(signup_token, SIGNUP_TOKEN)
        except InvalidTokenError as exc:
            raise InvalidFlowError("sign-up took too long; start again") from exc
        if age_on(profile.birth_date, today or date.today()) < MIN_AGE:
            raise AgeRequirementError(MIN_AGE)

        picture = claims.get("picture")
        if not (picture and picture.startswith("https://") and len(picture) <= 500):
            picture = None
        user = User(
            email=claims.get("email"),
            password_hash=None,
            nickname=profile.nickname.strip(),
            handle=profile.handle,
            birth_date=profile.birth_date,
            home_area=profile.home_area,
            avatar_url=picture,
            sports=[],
            photos=[],
        )
        self._users.add(user)
        self._identities.add(
            UserIdentity(
                user=user,
                provider=AuthProvider(claims["provider"]),
                subject=claims["sub"],
                email=claims.get("identity_email"),
            )
        )
        try:
            # The unique constraints decide races: the same external account finishing
            # sign-up twice, an email registered meanwhile, or a handle just taken.
            await self._session.flush()
            if claims["provider"] == AuthProvider.LINE.value:
                # A LINE account that belonged to a deleted account brings its record.
                await self._keys.keep_line(user, claims["sub"])
            await self._session.commit()
        except IntegrityError as exc:
            await self._session.rollback()
            if await self._identities.find(AuthProvider(claims["provider"]), claims["sub"]):
                raise IdentityTakenError from exc
            if await self._users.get_by_handle(profile.handle):
                raise HandleTakenError from exc
            raise EmailBelongsToAnotherAccountError from exc
        return user

    async def link(
        self, user: User, provider_name: str, code: str, state: str, flow_token: str
    ) -> None:
        account = await self._finish_flow(provider_name, "link", code, state, flow_token)
        existing = await self._identities.find(account.provider, account.subject)
        if existing is not None:
            if existing.user_id == user.id:
                return  # already linked; linking again is a no-op
            raise IdentityTakenError
        if any(i.provider == account.provider for i in await self.list_identities(user)):
            raise ProviderAlreadyLinkedError
        self._identities.add(
            UserIdentity(
                user_id=user.id,
                provider=account.provider,
                subject=account.subject,
                email=normalize_email(account.email) if account.email else None,
            )
        )
        try:
            await self._session.flush()
            if account.provider == AuthProvider.LINE:
                await self._keys.keep_line(user, account.subject)
            await self._session.commit()
        except IntegrityError as exc:
            # Raced with another request linking the same account.
            await self._session.rollback()
            raise IdentityTakenError from exc

    async def list_identities(self, user: User) -> list[UserIdentity]:
        return list(await self._identities.list_for_user(user.id))

    async def unlink(self, user: User, provider: AuthProvider) -> None:
        identities = await self._identities.list_for_user(user.id)
        target = next((i for i in identities if i.provider == provider), None)
        if target is None:
            return
        if user.password_hash is None and len(identities) == 1:
            raise LastLoginMethodError
        await self._identities.delete(target)
        await self._session.commit()
