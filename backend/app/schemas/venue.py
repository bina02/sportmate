from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class VenueRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    area: str | None
    venue_type: str | None
    address: str | None
    lat: Decimal | None
    lng: Decimal | None
    check_in_radius: int
    court_count: int
    sports: list[str]
    booking_url: str | None
    verified: bool
