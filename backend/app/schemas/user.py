from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator

from app.domain.areas import OKINAWA_MUNICIPALITIES
from app.domain.enums import FriendshipState, SkillLevel, StudentType
from app.models import User, UserSport

Nickname = Annotated[str, Field(min_length=1, max_length=50)]
Bio = Annotated[str, Field(max_length=500)]
AvatarUrl = Annotated[str, Field(max_length=500, pattern=r"^https://")]


def _check_area(value: str | None) -> str | None:
    if value is not None and value not in OKINAWA_MUNICIPALITIES:
        raise ValueError("must be one of the municipalities from GET /areas")
    return value


HomeArea = Annotated[str | None, AfterValidator(_check_area)]


class UserSportItem(BaseModel):
    sport: str = Field(description="Sport code, e.g. futsal")
    skill_level: SkillLevel


class UserSportsUpdate(BaseModel):
    sports: list[UserSportItem] = Field(max_length=20)

    @field_validator("sports")
    @classmethod
    def _unique_sports(cls, value: list[UserSportItem]) -> list[UserSportItem]:
        codes = [item.sport for item in value]
        if len(codes) != len(set(codes)):
            raise ValueError("each sport can be listed once")
        return value


class ProfileUpdate(BaseModel):
    """Partial update: only the fields sent are changed. Send null to clear an optional field."""

    nickname: Nickname | None = None
    avatar_url: AvatarUrl | None = None
    bio: Bio | None = None
    home_area: HomeArea = None
    student_type: StudentType | None = None


class PublicProfile(BaseModel):
    """What other players see. No email and no birth date."""

    id: int
    nickname: str
    avatar_url: str | None
    bio: str | None
    home_area: str | None
    student_type: StudentType
    sports: list[UserSportItem]

    @classmethod
    def from_user(cls, user: User) -> "PublicProfile":
        return cls(**_profile_fields(user))


class UserProfile(PublicProfile):
    """Another player's profile as one viewer sees it."""

    friendship: FriendshipState

    @classmethod
    def build(cls, user: User, friendship: FriendshipState) -> "UserProfile":
        return cls(**_profile_fields(user), friendship=friendship)


class MyProfile(PublicProfile):
    """The signed-in user's own profile, including private fields."""

    email: EmailStr
    birth_date: date

    @classmethod
    def from_user(cls, user: User) -> "MyProfile":
        return cls(**_profile_fields(user), email=user.email, birth_date=user.birth_date)


def _sport_item(row: UserSport) -> UserSportItem:
    return UserSportItem(sport=row.sport.code, skill_level=row.skill_level)


def _profile_fields(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
        "home_area": user.home_area,
        "student_type": user.student_type,
        "sports": [_sport_item(row) for row in user.sports],
    }
