from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.enums import AuthProvider
from app.schemas.auth import TokenResponse
from app.schemas.user import Handle, HomeArea, Nickname


class OAuthProviders(BaseModel):
    providers: list[AuthProvider] = Field(description="Providers configured on this server")


class OAuthStartRequest(BaseModel):
    purpose: Literal["login", "link"] = "login"
    client: Literal["web", "app"] = Field(
        "web",
        description='"app": the mobile app started the sign-in; the web callback page '
        "hands the code to the app (sportmate://) instead of finishing it in the browser",
    )
    app_return: str | None = Field(
        None,
        max_length=100,
        pattern=r"^(sportmate|exps?)://[^\s?#]+$",
        description='With client "app": the app\'s link the callback page hands the code to '
        "(the provider name and query are added), such as sportmate://auth/callback, or "
        "an exp:// link while the app runs in Expo Go. Default sportmate://auth/callback.",
    )


class OAuthStartResponse(BaseModel):
    authorize_url: str
    flow_token: str = Field(
        description="Keep in sessionStorage and send back with the code to /callback or /link"
    )


class OAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=1, max_length=256)
    flow_token: str = Field(min_length=1, max_length=4096)


class OAuthSignedIn(BaseModel):
    result: Literal["signed_in"] = "signed_in"
    session: TokenResponse


class OAuthSignupRequired(BaseModel):
    result: Literal["signup_required"] = "signup_required"
    signup_token: str
    email: str | None = Field(description="Verified email that the new account will use")
    nickname: str | None = Field(description="Name from the provider, to prefill the form")


class OAuthSignupRequest(BaseModel):
    signup_token: str = Field(min_length=1, max_length=4096)
    nickname: Nickname
    handle: Handle
    birth_date: date
    home_area: HomeArea = None


class LinkedIdentity(BaseModel):
    provider: AuthProvider
    email: str | None
    linked_at: datetime


class LoginMethods(BaseModel):
    has_password: bool
    identities: list[LinkedIdentity]
