from decimal import Decimal

from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Municipality
from app.models._types import Geography

# A pin this far past a town's coastline still counts as that town: a beach, a pier,
# or the boundary data (simplified to about 10 m) running just short of the shore.
COAST_TOLERANCE_M = 1000


class MunicipalityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def at(self, lat: Decimal | float, lng: Decimal | float) -> str | None:
        """The municipality a point is in, else the nearest one within COAST_TOLERANCE_M.

        None out at sea. Inside a town the distance is 0, so it always wins over a
        neighbour a few metres away.
        """
        point = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography())
        stmt = (
            select(Municipality.name)
            .where(func.ST_DWithin(Municipality.boundary, point, COAST_TOLERANCE_M))
            .order_by(func.ST_Distance(Municipality.boundary, point))
            .limit(1)
        )
        return await self._session.scalar(stmt)
