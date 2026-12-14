from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, Field

from app.domain.enums import StudentType
from app.schemas.user import HomeArea, MyProfile, Nickname

# Length over composition rules (NIST SP 800-63B). The upper bound only stops
# someone from posting megabytes to the hashing function.
Password = Annotated[str, Field(min_length=8, max_length=128)]


class SignupRequest(BaseModel):
    email: EmailStr
    password: Password
    nickname: Nickname
    birth_date: date
    student_type: StudentType = StudentType.NONE
    home_area: HomeArea = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(max_length=128)]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")
    user: MyProfile
