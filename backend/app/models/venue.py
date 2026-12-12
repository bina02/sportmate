from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, Index, Numeric, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.models._types import geography_point
from app.models.base import Base, TimestampMixin


class Venue(TimestampMixin, Base):
    __tablename__ = "venues"
    __table_args__ = (
        Index("ix_venues_location", geography_point("lng", "lat"), postgresql_using="gist"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    area: Mapped[str | None] = mapped_column(String(50), index=True)
    venue_type: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(String(300))
    lat: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    lng: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    check_in_radius: Mapped[int] = mapped_column(SmallInteger, default=100, server_default="100")
    court_count: Mapped[int] = mapped_column(SmallInteger, default=1, server_default="1")
    # Sport codes (sports.code), e.g. {"futsal", "soccer"}
    sports: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list, server_default="{}")
    booking_url: Mapped[str | None] = mapped_column(String(500))
    source: Mapped[str | None] = mapped_column(String(500))
    notes: Mapped[str | None] = mapped_column(Text)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
