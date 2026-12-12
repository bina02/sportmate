from collections.abc import Sequence

from app.models import Venue
from app.repositories.venue_repository import VenueRepository


class VenueNotFoundError(Exception):
    pass


class VenueService:
    def __init__(self, venues: VenueRepository) -> None:
        self._venues = venues

    async def search(
        self,
        *,
        sport: str | None,
        area: str | None,
        keyword: str | None,
        limit: int,
        offset: int,
    ) -> Sequence[Venue]:
        return await self._venues.search(
            sport=sport, area=area, keyword=keyword, limit=limit, offset=offset
        )

    async def get(self, venue_id: int) -> Venue:
        venue = await self._venues.get(venue_id)
        if venue is None:
            raise VenueNotFoundError(venue_id)
        return venue
