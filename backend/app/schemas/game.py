from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.domain.abuse import MAX_GUESTS, MAX_HOST_GUESTS, host_guest_limit
from app.domain.areas import OKINAWA_LAT_RANGE, OKINAWA_LNG_RANGE
from app.domain.enums import BookingStatus, CancelReason, GameLevel, GameStatus, JoinPolicy
from app.domain.schedule import BOOKING_DEADLINE_BEFORE
from app.domain.sports import OTHER_SPORT
from app.models import Game

MAX_DURATION = timedelta(hours=12)
MAX_LEAD_TIME = timedelta(days=90)

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=60)]
Players = Annotated[int, Field(ge=2, le=100)]
Tagline = Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]
CourtNo = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)]
SportName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class PinnedLocation(BaseModel):
    """A spot that is not a registered venue, such as a park court or a beach."""

    lat: Annotated[Decimal, Field(ge=OKINAWA_LAT_RANGE[0], le=OKINAWA_LAT_RANGE[1])]
    lng: Annotated[Decimal, Field(ge=OKINAWA_LNG_RANGE[0], le=OKINAWA_LNG_RANGE[1])]
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    # No area: the server works it out from lat/lng (GET /areas/at shows it beforehand).
    # An `area` sent by an older client is ignored.


class GameCreate(BaseModel):
    title: Title
    tagline: Tagline | None = Field(
        None,
        description="ひとこと: one line that sets the mood, e.g. 初心者歓迎！ゆるくやりましょう",
    )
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
    max_guests: int = Field(
        0,
        ge=0,
        le=MAX_GUESTS,
        description="Friends without an account each player may bring (0: none). At most "
        "the roster less your seat and theirs",
    )
    host_guests: int = Field(
        0,
        ge=0,
        le=MAX_HOST_GUESTS,
        description="Friends without an account you bring yourself. They take seats at once",
    )
    guests_need_approval: bool = Field(
        True,
        description="Applications with guests wait for your answer, even in a FREE game. "
        "Asking for more guests later always waits for it",
    )
    skill_level: GameLevel = Field(description="ANY: open to every level")
    booking_status: BookingStatus = Field(
        description="PENDING: booked once enough players join; cancelled if still "
        "unbooked 24 hours before the start"
    )
    court_no: CourtNo | None = None
    fee_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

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
        if self.host_guests > host_guest_limit(self.capacity):
            raise ValueError("host_guests must leave your own seat within capacity")
        if (
            self.booking_status == BookingStatus.PENDING
            and self.starts_at - now <= BOOKING_DEADLINE_BEFORE
        ):
            # It would be cancelled by the next run of the worker.
            raise ValueError(
                "booking_status PENDING needs a start more than 24 hours away; book the venue first"
            )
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
    tagline: str | None = Field(description="ひとこと: the host's one line about the game")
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
    cancel_note: str | None = Field(description="The host's words when they called it off")
    join_policy: JoinPolicy
    skill_level: GameLevel
    booking_status: BookingStatus = Field(description="PENDING: the venue is not booked yet")
    cover_url: str | None = Field(
        description="The host's photo. None: show the sport's preset picture"
    )
    distance_m: int | None = Field(
        None,
        description="Metres from the lat/lng given to the search. None without them, "
        "or when the place has no coordinates",
    )
    urgent_seats: int | None = Field(
        None,
        description="The game is under way and its host is calling for this many more "
        "substitutes (急募). Only in the search; None otherwise",
    )

    @classmethod
    def from_game(
        cls, game: Game, *, distance_m: float | None = None, urgent_seats: int | None = None
    ) -> Self:
        return cls(
            **_summary_fields(game),
            distance_m=None if distance_m is None else round(distance_m),
            urgent_seats=urgent_seats,
        )


class GameDetail(GameSummary):
    host: HostSummary
    venue: VenueSummary | None
    location: LocationRead | None
    min_players: int | None
    court_no: str | None
    fee_note: str | None
    notes: str | None
    created_at: datetime
    blocked_user_joined: bool = Field(
        description="A user the signed-in viewer has blocked holds a seat in this game"
    )
    allow_companions: bool = Field(description="Players may bring guests")
    max_group_size: int = Field(
        description="Most people one application may bring in, the applicant included"
    )
    guests_need_approval: bool = Field(
        description="Applications with guests wait for the host's answer"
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
            court_no=game.court_no,
            fee_note=game.fee_note,
            notes=game.notes,
            created_at=game.created_at,
            blocked_user_joined=blocked_user_joined,
            allow_companions=game.max_group_size > 1,
            max_group_size=game.max_group_size,
            guests_need_approval=game.guests_need_approval,
        )


def shown_count(game: Game) -> int:
    """The players a game has as people see it, its host included."""
    return max(0, game.current_count + game.seat_change_on_the_day)


def _summary_fields(game: Game) -> dict[str, object]:
    return {
        "id": game.id,
        "title": game.title,
        "tagline": game.tagline,
        "sport": SportSummary(code=game.sport.code, name=game.sport_name or game.sport.name),
        "area": game.area,
        "place_name": game.venue.name if game.venue else (game.location_note or ""),
        "starts_at": game.starts_at,
        "ends_at": game.ends_at,
        "capacity": game.capacity,
        # Who is there now: during the game, players who left are not counted and
        # substitutes are (`seat_change_on_the_day`).
        "current_count": (count := shown_count(game)),
        "remaining": max(0, game.capacity - count),
        "status": game.status,
        "cancel_reason": game.cancel_reason,
        "cancel_note": game.cancel_note,
        "join_policy": game.join_policy,
        "skill_level": game.skill_level,
        "booking_status": game.booking_status,
        "cover_url": game.cover_url,
    }


class GameEdit(BaseModel):
    """Only what cannot hurt the players already in the game. Omitted fields stay."""

    title: Title | None = None
    tagline: Tagline | None = Field(None, description='"" clears it')
    court_no: CourtNo | None = Field(None, description='"" clears it')
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = Field(
        None, description='"" clears it'
    )
    capacity: Players | None = Field(None, description="Can only be raised")
    min_players: Players | None = Field(None, description="Can only be lowered")


class GameBooked(BaseModel):
    court_no: CourtNo | None = Field(None, description="Replaces the court number, if given")


class GameCancel(BaseModel):
    note: str | None = Field(
        None, max_length=200, description="Shown to the players, e.g. 雨のため中止します"
    )
