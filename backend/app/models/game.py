from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import BookingStatus, GameStatus, JoinPolicy, SkillLevel
from app.models._types import geography_point, pg_enum
from app.models.base import Base, TimestampMixin


class Game(TimestampMixin, Base):
    __tablename__ = "games"
    __table_args__ = (
        # Capacity invariant enforced by the database, whatever strategy reserves seats.
        CheckConstraint("current_count <= capacity", name="current_count_within_capacity"),
        CheckConstraint("current_count >= 0", name="current_count_non_negative"),
        CheckConstraint("capacity > 0", name="capacity_positive"),
        # A game is either at a registered venue or at a pinned location.
        CheckConstraint(
            "venue_id IS NOT NULL OR (location_lat IS NOT NULL AND location_lng IS NOT NULL)",
            name="has_location",
        ),
        Index(
            "ix_games_location",
            geography_point("location_lng", "location_lat"),
            postgresql_using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    sport_id: Mapped[int] = mapped_column(ForeignKey("sports.id"))
    venue_id: Mapped[int | None] = mapped_column(ForeignKey("venues.id"), index=True)
    location_lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    location_lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    location_note: Mapped[str | None] = mapped_column(String(200))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    capacity: Mapped[int] = mapped_column(SmallInteger)
    min_players: Mapped[int | None] = mapped_column(SmallInteger)
    current_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    status: Mapped[GameStatus] = mapped_column(
        pg_enum(GameStatus, "game_status"), default=GameStatus.OPEN, index=True
    )
    join_policy: Mapped[JoinPolicy] = mapped_column(
        pg_enum(JoinPolicy, "join_policy"), default=JoinPolicy.FREE
    )
    skill_level: Mapped[SkillLevel] = mapped_column(pg_enum(SkillLevel, "skill_level"))
    booking_status: Mapped[BookingStatus] = mapped_column(pg_enum(BookingStatus, "booking_status"))
    court_no: Mapped[str | None] = mapped_column(String(20))
    # Optimistic-lock counter
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    __mapper_args__ = {"version_id_col": version}
