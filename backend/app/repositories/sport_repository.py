from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Sport


class SportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self) -> Sequence[Sport]:
        # Featured sports first, as the game form shows them.
        stmt = select(Sport).order_by(Sport.featured.desc(), Sport.id)
        return (await self._session.scalars(stmt)).all()

    async def get_by_codes(self, codes: set[str]) -> dict[str, Sport]:
        result = await self._session.scalars(select(Sport).where(Sport.code.in_(codes)))
        return {sport.code: sport for sport in result}
