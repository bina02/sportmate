from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Venue


class VenueRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def search(
        self,
        *,
        sport: str | None = None,
        area: str | None = None,
        keyword: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Sequence[Venue]:
        stmt = select(Venue).order_by(Venue.area.nulls_last(), Venue.name)
        if sport:
            stmt = stmt.where(Venue.sports.contains([sport]))
        if area:
            stmt = stmt.where(Venue.area == area)
        if keyword:
            stmt = stmt.where(Venue.name.ilike(f"%{keyword}%"))
        result = await self._session.scalars(stmt.limit(limit).offset(offset))
        return result.all()

    async def get(self, venue_id: int) -> Venue | None:
        return await self._session.get(Venue, venue_id)
