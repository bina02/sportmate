"""Reference data the sign-up and profile screens offer as choices."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.api.deps import SessionDep, UserServiceDep
from app.domain.areas import OKINAWA_LAT_RANGE, OKINAWA_LNG_RANGE, OKINAWA_MUNICIPALITIES
from app.repositories.municipality_repository import MunicipalityRepository
from app.schemas.sport import SportRead

router = APIRouter(tags=["reference"])


@router.get("/sports", response_model=list[SportRead])
async def list_sports(service: UserServiceDep) -> list[SportRead]:
    return [SportRead.model_validate(s) for s in await service.list_sports()]


@router.get("/areas", response_model=list[str])
async def list_areas() -> list[str]:
    """Okinawa municipalities accepted as a home area."""
    return list(OKINAWA_MUNICIPALITIES)


class AreaAt(BaseModel):
    area: str | None


@router.get("/areas/at", response_model=AreaAt)
async def area_at(
    session: SessionDep,
    lat: Annotated[Decimal, Query(ge=OKINAWA_LAT_RANGE[0], le=OKINAWA_LAT_RANGE[1])],
    lng: Annotated[Decimal, Query(ge=OKINAWA_LNG_RANGE[0], le=OKINAWA_LNG_RANGE[1])],
) -> AreaAt:
    """The municipality a pin is in, as the game form shows it before posting.

    The same rule POST /games applies to a pinned location. `area` is null out at sea,
    where a game cannot be pinned.
    """
    return AreaAt(area=await MunicipalityRepository(session).at(lat, lng))
