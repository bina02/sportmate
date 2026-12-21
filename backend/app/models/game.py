from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.abuse import guest_limit
from app.domain.enums import (
    BookingStatus,
    CancelReason,
    GameLevel,
    GameStatus,
    HostTransferStatus,
    JoinPolicy,
)
from app.models._types import geography_point, pg_enum
from app.models.base import Base, TimestampMixin
from app.models.sport import Sport
from app.models.user import User
from app.models.venue import Venue

# Games that are still on: they take players and block their players' time.
LIVE_GAME_STATUSES = (GameStatus.OPEN, GameStatus.CONFIRMED)


class Game(TimestampMixin, Base):
    __tablename__ = "games"
    __table_args__ = (
        # Capacity invariant enforced by the database, whatever strategy reserves seats.
        CheckConstraint("current_count <= capacity", name="current_count_within_capacity"),
        CheckConstraint("current_count >= 0", name="current_count_non_negative"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
        CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        CheckConstraint("max_guests BETWEEN 0 AND 99", name="max_guests_range"),
        # A game is either at a registered venue or at a pinned location.
        CheckConstraint(
            "venue_id IS NOT NULL OR (location_lat IS NOT NULL AND location_lng IS NOT NULL)",
            name="has_location",
        ),
        # Distance search (sort=near, radius_km) runs on this one expression.
        Index(
            "ix_games_point",
            geography_point("point_lng", "point_lat"),
            postgresql_using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"))
    # The host's own name for the sport when sport is "other" (その他), e.g. ピックルボール.
    sport_name: Mapped[str | None] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(60))
    # ひとこと: one line from the host that sets the mood, shown on lists under the
    # title. What players must follow (gear, rules) goes in `notes`.
    tagline: Mapped[str | None] = mapped_column(String(30))
    venue_id: Mapped[int | None] = mapped_column(ForeignKey("venues.id"), index=True)
    # Municipality used by the area filter. Copied from the venue, or chosen by the host
    # for a pinned location, so filtering never needs to join venues.
    area: Mapped[str | None] = mapped_column(String(50), index=True)
    location_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    location_lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    location_note: Mapped[str | None] = mapped_column(String(200))
    # Where the game takes place, for distance search: the pinned spot, else the venue's
    # point; NULL when neither is known. A copy, so the nearby search uses one GiST
    # index (ix_games_point) instead of measuring COALESCE(pin, venue) row by row. Set
    # by `place_at_venue` / `pin`; the seed refreshes it when a venue's coordinates change.
    point_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    point_lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    capacity: Mapped[int] = mapped_column(SmallInteger)
    min_players: Mapped[int | None] = mapped_column(SmallInteger)
    current_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    status: Mapped[GameStatus] = mapped_column(
        pg_enum(GameStatus, "game_status"), default=GameStatus.OPEN, index=True
    )
    cancel_reason: Mapped[CancelReason | None] = mapped_column(
        pg_enum(CancelReason, "cancel_reason")
    )
    # What the host told the players when calling the game off (HOST_CANCELLED).
    cancel_note: Mapped[str | None] = mapped_column(String(200))
    # When the minimum-players check ran, or was waived because the game was posted
    # less than 24 hours before it starts. Set once, so the check never runs twice.
    min_players_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    join_policy: Mapped[JoinPolicy] = mapped_column(
        pg_enum(JoinPolicy, "join_policy"), default=JoinPolicy.FREE
    )
    # Applying together with friends who have accounts is gone; always False now.
    allow_companions: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Guests without an account each player may bring (0 = none). See `guest_limit`.
    max_guests: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    # An application with guests waits for the host's answer even in a FREE game. On
    # unless the host turns it off: a player should not bring friends unasked.
    guests_need_approval: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    skill_level: Mapped[GameLevel] = mapped_column(pg_enum(GameLevel, "game_level"))
    booking_status: Mapped[BookingStatus] = mapped_column(pg_enum(BookingStatus, "booking_status"))
    court_no: Mapped[str | None] = mapped_column(String(20))
    fee_note: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    # A photo the host uploaded. None: the sport's own picture is shown (sportCover.ts).
    cover_url: Mapped[str | None] = mapped_column(String(300))
    # Optimistic-lock counter
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    __mapper_args__ = {"version_id_col": version}

    # lazy="raise": every query states what it loads, so a list never issues N+1 SELECTs.
    host: Mapped[User] = relationship(lazy="raise")
    sport: Mapped[Sport] = relationship(lazy="raise")
    venue: Mapped[Venue | None] = relationship(lazy="raise")

    def place_at_venue(self, venue: Venue) -> None:
        self.venue_id = venue.id
        self.area = venue.area
        self.point_lat, self.point_lng = venue.lat, venue.lng

    def pin(self, lat: Decimal, lng: Decimal, note: str | None, area: str | None) -> None:
        """Hold the game at a spot on the map instead of a registered venue."""
        self.location_lat = self.point_lat = lat
        self.location_lng = self.point_lng = lng
        self.location_note = note
        self.area = area

    @property
    def remaining(self) -> int:
        return self.capacity - self.current_count

    @property
    def guest_limit(self) -> int:
        """The most guests one player may bring to this game."""
        return guest_limit(self.capacity, self.max_guests)

    @property
    def max_group_size(self) -> int:
        """The most people one application may bring in, the applicant included."""
        return 1 + self.guest_limit

    def needs_approval(self, guest_count: int) -> bool:
        """Whether an application waits for the host's answer before it takes seats."""
        return self.join_policy == JoinPolicy.APPROVAL or (
            guest_count > 0 and self.guests_need_approval
        )


class HostTransfer(TimestampMixin, Base):
    """The host asking a seated player to take the game over. Takes effect on acceptance."""

    __tablename__ = "host_transfers"
    __table_args__ = (
        # One open request per game.
        Index(
            "uq_host_transfers_pending_game",
            "game_id",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    from_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    to_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[HostTransferStatus] = mapped_column(
        pg_enum(HostTransferStatus, "host_transfer_status"), default=HostTransferStatus.PENDING
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    to_user: Mapped[User] = relationship(lazy="raise", foreign_keys=[to_user_id])
