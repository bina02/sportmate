"""Sign up / log in with LINE or Google, and link them to an existing account."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response, status

from app.api.deps import CurrentUserDep, OAuthServiceDep, UserServiceDep
from app.domain.enums import AuthProvider
from app.domain.handles import normalize_handle
from app.schemas.auth import TokenResponse
from app.schemas.oauth import (
    LinkedIdentity,
    LoginMethods,
    OAuthCallbackRequest,
    OAuthProviders,
    OAuthSignedIn,
    OAuthSignupRequest,
    OAuthSignupRequired,
    OAuthStartRequest,
    OAuthStartResponse,
)
from app.schemas.user import HandleAvailability, MyProfile
from app.services.auth_service import MIN_AGE, AgeRequirementError, AuthService
from app.services.oauth.providers import OAuthError
from app.services.oauth.service import (
    EmailBelongsToAnotherAccountError,
    IdentityTakenError,
    InvalidFlowError,
    LastLoginMethodError,
    OAuthService,
    ProviderAlreadyLinkedError,
    SignedIn,
    SocialProfile,
    UnknownProviderError,
)
from app.services.user_service import HandleTakenError

router = APIRouter(prefix="/auth", tags=["auth"])

# Fixed `detail` strings the web app matches on to show its own message.
EMAIL_IN_USE = "email_in_use"
IDENTITY_TAKEN = "identity_taken"
HANDLE_TAKEN = "handle_taken"


def _session(user) -> TokenResponse:
    token, expires_in = AuthService.issue_token(user)
    return TokenResponse(access_token=token, expires_in=expires_in, user=MyProfile.from_user(user))


def _flow_errors(exc: Exception) -> HTTPException:
    match exc:
        case UnknownProviderError():
            return HTTPException(status.HTTP_404_NOT_FOUND, "This sign-in method is not available")
        case InvalidFlowError() | OAuthError():
            # The code, state or flow token was wrong, expired or already used.
            return HTTPException(status.HTTP_400_BAD_REQUEST, "Sign-in failed; please try again")
        case EmailBelongsToAnotherAccountError():
            return HTTPException(status.HTTP_409_CONFLICT, EMAIL_IN_USE)
        case IdentityTakenError():
            return HTTPException(status.HTTP_409_CONFLICT, IDENTITY_TAKEN)
        case HandleTakenError():
            return HTTPException(status.HTTP_409_CONFLICT, HANDLE_TAKEN)
    raise exc


@router.get("/oauth/providers", response_model=OAuthProviders)
async def providers(service: OAuthServiceDep) -> OAuthProviders:
    """Which social sign-in buttons to show."""
    return OAuthProviders(providers=service.enabled_providers())


@router.post("/oauth/{provider}/start", response_model=OAuthStartResponse)
async def start(
    provider: str, body: OAuthStartRequest, service: OAuthServiceDep
) -> OAuthStartResponse:
    """URL to send the browser to, and the token to send back with the returned code."""
    try:
        url, flow_token = service.start(
            provider, body.purpose, client=body.client, app_return=body.app_return
        )
    except UnknownProviderError as exc:
        raise _flow_errors(exc) from None
    return OAuthStartResponse(authorize_url=url, flow_token=flow_token)


@router.post("/oauth/{provider}/callback", response_model=OAuthSignedIn | OAuthSignupRequired)
async def callback(
    provider: str, body: OAuthCallbackRequest, service: OAuthServiceDep
) -> OAuthSignedIn | OAuthSignupRequired:
    """Finish a login. A new LINE/Google account gets a sign-up token for /oauth/signup.

    409 `email_in_use`: an account with this email exists; log in with its password and
    link from settings.
    """
    try:
        outcome = await service.login(provider, body.code, body.state, body.flow_token)
    except Exception as exc:  # noqa: BLE001 - mapped or re-raised by _flow_errors
        raise _flow_errors(exc) from None
    if isinstance(outcome, SignedIn):
        return OAuthSignedIn(session=_session(outcome.user))
    return OAuthSignupRequired(
        signup_token=outcome.signup_token, email=outcome.email, nickname=outcome.nickname
    )


@router.get("/handles/{handle}", response_model=HandleAvailability)
async def handle_availability(
    handle: Annotated[str, Path(max_length=40)], service: UserServiceDep
) -> HandleAvailability:
    """Whether a new account could take this ID, for the sign-up form to say so early.

    Also false for an ID that is malformed or reserved. No sign-in needed: the form is
    filled in before the account exists, and a handle is public anyway.
    """
    handle = normalize_handle(handle)
    return HandleAvailability(handle=handle, available=await service.handle_available(handle))


@router.post("/oauth/signup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: OAuthSignupRequest, service: OAuthServiceDep) -> TokenResponse:
    """Create the account for a new LINE/Google user with the profile fields they entered.

    409 `handle_taken`: someone has this ID; the same sign-up token works with another.
    """
    profile = SocialProfile(
        nickname=body.nickname,
        handle=body.handle,
        birth_date=body.birth_date,
        home_area=body.home_area,
    )
    try:
        user = await service.complete_signup(body.signup_token, profile)
    except AgeRequirementError:
        raise HTTPException(422, f"You must be at least {MIN_AGE} to sign up") from None
    except Exception as exc:  # noqa: BLE001
        raise _flow_errors(exc) from None
    return _session(user)


@router.get("/identities", response_model=LoginMethods)
async def login_methods(user: CurrentUserDep, service: OAuthServiceDep) -> LoginMethods:
    """How the signed-in user can log in: password and/or linked LINE/Google accounts."""
    return await _login_methods(user, service)


@router.post("/oauth/{provider}/link", response_model=LoginMethods)
async def link(
    provider: str, body: OAuthCallbackRequest, user: CurrentUserDep, service: OAuthServiceDep
) -> LoginMethods:
    """Link a LINE/Google account to the signed-in user (start with purpose "link")."""
    try:
        await service.link(user, provider, body.code, body.state, body.flow_token)
    except ProviderAlreadyLinkedError:
        raise HTTPException(409, "Another account of this service is already linked") from None
    except Exception as exc:  # noqa: BLE001
        raise _flow_errors(exc) from None
    return await _login_methods(user, service)


@router.delete("/identities/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink(
    provider: AuthProvider, user: CurrentUserDep, service: OAuthServiceDep
) -> Response:
    try:
        await service.unlink(user, provider)
    except LastLoginMethodError:
        raise HTTPException(
            409, "This is your only way to log in. Set a password or link another first."
        ) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _login_methods(user, service: OAuthService) -> LoginMethods:
    identities = await service.list_identities(user)
    return LoginMethods(
        has_password=user.password_hash is not None,
        identities=[
            LinkedIdentity(provider=i.provider, email=i.email, linked_at=i.created_at)
            for i in identities
        ],
    )
