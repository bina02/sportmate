from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.domain.areas import OKINAWA_LAT_RANGE, OKINAWA_LNG_RANGE
from app.domain.enums import BookingStatus, CancelReason, GameStatus, JoinPolicy, SkillLevel
from app.domain.sports import OTHER_SPORT
from app.models import Game
from app.schemas.user import HomeArea

MAX_DURATION = timedelta(hours=12)
MAX_LEAD_TIME = timedelta(days=90)

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Players = Annotated[int, Field(ge=2, le=100)]
SportName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class PinnedLocation(BaseModel):
    """A spot that is not a registered venue, such as a park court or a beach."""

    lat: Annotated[Decimal, Field(ge=OKINAWA_LAT_RANGE[0], le=OKINAWA_LAT_RANGE[1])]
    lng: Annotated[Decimal, Field(ge=OKINAWA_LNG_RANGE[0], le=OKINAWA_LNG_RANGE[1])]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    area: HomeArea = Field(description="Municipality from GET /areas, used by the area filter")

    @model_validator(mode="after")
    def _area_required(self) -> Self:
        if self.area is None:
            raise ValueError("area is required for a pinned location")
        return self


class GameCreate(BaseModel):
    title: Title
    sport: str = Field(description="Sport code, e.g. futsal")
    sport_name: SportName | None = Field(
        None, description='The sport\'s name, required when sport is "other" and only then'
    )
    venue_id: int | None = Field(None, description="A venue from GET /venues")
    location: PinnedLocation | None = Field(None, description="Use instead of venue_id")
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    capacity: Players = Field(description="Total roster size, the host included")
    min_players: Players | None = Field(
        None, description="Below this the game is cancelled 24h before. Default: the sport's"
    )
    join_policy: JoinPolicy = JoinPolicy.FREE
    allow_companions: bool = Field(
        True, description="Whether players may apply with friends (up to half the roster)"
    )
    skill_level: SkillLevel
    booking_status: BookingStatus
    court_no: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    fee_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None
    member_ids: list[int] = Field(
        default_factory=list,
        description="Friends already coming with the host. They are seated at once",
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.sport == OTHER_SPORT) != (self.sport_name is not None):
            raise ValueError('sport_name is required for sport "other" and only for it')
        if (self.venue_id is None) == (self.location is None):
            raise ValueError("give either venue_id or location, not both")
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        if self.ends_at - self.starts_at > MAX_DURATION:
            raise ValueError("a game can last at most 12 hours")
        now = datetime.now(UTC)
        if self.starts_at <= now:
            raise ValueError("starts_at must be in the future")
        if self.starts_at > now + MAX_LEAD_TIME:
            raise ValueError("games can be posted up to 90 days ahead")
        if self.min_players is not None and self.min_players > self.capacity:
            raise ValueError("min_players cannot exceed capacity")
        if len(self.member_ids) != len(set(self.member_ids)):
            raise ValueError("each member can be listed once")
        # At least one seat stays open: a game is posted to find players.
        if 1 + len(self.member_ids) >= self.capacity:
            raise ValueError("the host and their friends must leave at least one seat open")
        return self


class SportSummary(BaseModel):
    code: str
    name: str


class VenueSummary(BaseModel):
    id: int
    name: str
    area: str | None
    address: str | None
    lat: Decimal | None
    lng: Decimal | None
    booking_url: str | None


class HostSummary(BaseModel):
    id: int
    nickname: str


class LocationRead(BaseModel):
    lat: Decimal
    lng: Decimal
    note: str | None


class GameSummary(BaseModel):
    """A row in the game list."""

    id: int
    title: str
    sport: SportSummary
    area: str | None
    place_name: str = Field(description="Venue name, or the host's note for a pinned spot")
    starts_at: datetime
    ends_at: datetime
    capacity: int
    current_count: int
    remaining: int
    status: GameStatus
    cancel_reason: CancelReason | None
    join_policy: JoinPolicy
    skill_level: SkillLevel

    @classmethod
    def from_game(cls, game: Game) -> Self:
        return cls(**_summary_fields(game))


class GameDetail(GameSummary):
    host: HostSummary
    venue: VenueSummary | None
    location: LocationRead | None
    min_players: int | None
    booking_status: BookingStatus
    court_no: str | None
    fee_note: str | None
    notes: str | None
    created_at: datetime
    blocked_user_joined: bool = Field(
        description="A user the signed-in viewer has blocked holds a seat in this game"
    )
    allow_companions: bool
    max_group_size: int = Field(
        description="Most people one application may bring in, the applicant included"
    )

    @classmethod
    def from_game(cls, game: Game, *, blocked_user_joined: bool = False) -> Self:
        venue = game.venue
        location = None
        if game.location_lat is not None and game.location_lng is not None:
            location = LocationRead(
                lat=game.location_lat, lng=game.location_lng, note=game.location_note
            )
        return cls(
            **_summary_fields(game),
            host=HostSummary(id=game.host.id, nickname=game.host.nickname),
            venue=None
            if venue is None
            else VenueSummary(
                id=venue.id,
                name=venue.name,
                area=venue.area,
                address=venue.address,
                lat=venue.lat,
                lng=venue.lng,
                booking_url=venue.booking_url,
            ),
            location=location,
            min_players=game.min_players,
            booking_status=game.booking_status,
            court_no=game.court_no,
            fee_note=game.fee_note,
            notes=game.notes,
            created_at=game.created_at,
            blocked_user_joined=blocked_user_joined,
            allow_companions=game.allow_companions,
            max_group_size=game.max_group_size,
        )


def _summary_fields(game: Game) -> dict[str, object]:
    return {
        "id": game.id,
        "title": game.title,
        "sport": SportSummary(code=game.sport.code, name=game.sport_name or game.sport.name),
        "area": game.area,
        "place_name": game.venue.name if game.venue else (game.location_note or ""),
        "starts_at": game.starts_at,
        "ends_at": game.ends_at,
        "capacity": game.capacity,
        "current_count": game.current_count,
        "remaining": game.remaining,
        "status": game.status,
        "cancel_reason": game.cancel_reason,
        "join_policy": game.join_policy,
        "skill_level": game.skill_level,
    }
