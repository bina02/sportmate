from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.user import Handle, HomeArea, MyProfile, Nickname

# Length over composition rules (NIST SP 800-63B). The upper bound only stops
# someone from posting megabytes to the hashing function.
Password = Annotated[str, Field(min_length=8, max_length=128)]


class PasswordAccountData(BaseModel):
    """An email + password account. There is no sign-up endpoint for these any more
    (new users sign up with LINE or Google); tests and the local demo data create them."""

    email: EmailStr
    password: Password
    nickname: Nickname
    # Left out, the account gets a random one (`user_3f9a1c20be`).
    handle: Handle | None = None
    birth_date: date
    home_area: HomeArea = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")
    user: MyProfile
