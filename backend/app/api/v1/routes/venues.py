from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import VenueServiceDep
from app.schemas.venue import VenueRead
from app.services.venue_service import VenueNotFoundError

router = APIRouter(prefix="/venues", tags=["venues"])


@router.get("", response_model=list[VenueRead])
async def search_venues(
    service: VenueServiceDep,
    sport: Annotated[str | None, Query(description="Sport code, e.g. futsal")] = None,
    area: Annotated[str | None, Query(description="Municipality, e.g. 那覇市")] = None,
    q: Annotated[str | None, Query(description="Part of the venue name")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[VenueRead]:
    venues = await service.search(sport=sport, area=area, keyword=q, limit=limit, offset=offset)
    return [VenueRead.model_validate(v) for v in venues]


@router.get("/{venue_id}", response_model=VenueRead)
async def get_venue(venue_id: int, service: VenueServiceDep) -> VenueRead:
    try:
        venue = await service.get(venue_id)
    except VenueNotFoundError:
        raise HTTPException(status_code=404, detail="Venue not found") from None
    return VenueRead.model_validate(venue)
