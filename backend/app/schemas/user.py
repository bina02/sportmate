from datetime import date
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field, field_validator

from app.core.config import get_settings
from app.domain.areas import OKINAWA_MUNICIPALITIES
from app.domain.enums import AgeGroup, Attendance, FriendshipState, SkillLevel
from app.domain.school import age_group
from app.domain.sports import OTHER_SPORT
from app.models import User, UserSport

Nickname = Annotated[str, Field(min_length=1, max_length=50)]
Bio = Annotated[str, Field(max_length=500)]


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
        if OTHER_SPORT in codes:
            raise ValueError('"other" is for naming a game\'s sport, not a profile sport')
        return value


class ProfileUpdate(BaseModel):
    """Partial update: only the fields sent are changed. Send null to clear an optional field.

    The avatar is not set here: it is uploaded (POST /users/me/avatar), so it is always a
    picture this service checked and stored. An `avatar_url` sent here is ignored.
    """

    nickname: Nickname | None = None
    bio: Bio | None = None
    home_area: HomeArea = None


class ProfilePhoto(BaseModel):
    id: int
    url: str


class PublicProfile(BaseModel):
    """What other players see. No email and no birth date."""

    id: int
    nickname: str
    avatar_url: str | None
    bio: str | None
    home_area: str | None
    age_group: AgeGroup = Field(
        description="From the birth date by Japanese school year; changes each April"
    )
    sports: list[UserSportItem]
    photos: list[ProfilePhoto] = Field(description="Shown with the bio, oldest first")

    @classmethod
    def from_user(cls, user: User) -> "PublicProfile":
        return cls(**_profile_fields(user))


class AttendanceRecord(BaseModel):
    """How the player's games ended. Games cancelled or not played are not counted."""

    attended: int
    no_show: int
    late_cancel: int = Field(description="Left within 3 hours of the start")
    left_early: int = Field(description="Came, then left during the game without an excuse")
    attendance_rate: float | None = Field(
        description="attended / (attended + no_show + late_cancel + left_early); "
        "null before the first game"
    )

    @classmethod
    def from_counts(cls, counts: dict[Attendance, int]) -> "AttendanceRecord":
        attended = counts.get(Attendance.ATTENDED, 0)
        no_show = counts.get(Attendance.NO_SHOW, 0)
        late_cancel = counts.get(Attendance.LATE_CANCEL, 0)
        # A late cancellation leaves the game a player short just like a no-show, so
        # both lower the rate, and so does walking out of a game that was under way.
        # The profile shows only the rate, not the counts.
        left_early = counts.get(Attendance.LEFT_EARLY, 0)
        played = attended + no_show + late_cancel + left_early
        return cls(
            attended=attended,
            no_show=no_show,
            late_cancel=late_cancel,
            left_early=left_early,
            attendance_rate=round(attended / played, 2) if played else None,
        )


class UserProfile(PublicProfile):
    """A player's profile as one viewer sees it."""

    friendship: FriendshipState
    attendance: AttendanceRecord

    @classmethod
    def build(
        cls, user: User, friendship: FriendshipState, counts: dict[Attendance, int]
    ) -> "UserProfile":
        return cls(
            **_profile_fields(user),
            friendship=friendship,
            attendance=AttendanceRecord.from_counts(counts),
        )


class MyProfile(PublicProfile):
    """The signed-in user's own profile, including private fields."""

    email: EmailStr | None
    birth_date: date
    identity_verified: bool = Field(
        description="Verified a phone number by SMS, or signed up / linked with LINE"
    )
    phone_verification_required: bool = Field(
        description="Must verify a phone number before joining or hosting a game"
    )

    @classmethod
    def from_user(cls, user: User) -> "MyProfile":
        verified = user.identity_verified_at is not None
        return cls(
            **_profile_fields(user),
            email=user.email,
            birth_date=user.birth_date,
            identity_verified=verified,
            phone_verification_required=(
                get_settings().phone_verification_enabled and not verified
            ),
        )


class PhoneVerification(BaseModel):
    id_token: str = Field(
        min_length=1, max_length=4096, description="Firebase ID token from a phone sign-in"
    )


def _sport_item(row: UserSport) -> UserSportItem:
    return UserSportItem(sport=row.sport.code, skill_level=row.skill_level)


def _profile_fields(user: User) -> dict[str, object]:
    return {
        "id": user.id,
        "nickname": user.nickname,
        "avatar_url": user.avatar_url,
        "bio": user.bio,
        "home_area": user.home_area,
        "age_group": age_group(user.birth_date),
        "sports": [_sport_item(row) for row in user.sports],
        "photos": [ProfilePhoto(id=p.id, url=p.url) for p in user.photos],
    }


class AccountDeletion(BaseModel):
    # Required for accounts that have a password; accounts made with LINE or Google
    # and no password leave it out.
    password: str | None = Field(default=None, max_length=128)
