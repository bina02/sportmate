from collections.abc import Collection, Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import SeatOfferStatus
from app.models import Participation, SeatOffer


class SeatOfferRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, participation_id: int, expires_at: datetime) -> SeatOffer:
        offer = SeatOffer(
            participation_id=participation_id,
            expires_at=expires_at,
            status=SeatOfferStatus.OFFERED,
        )
        self._session.add(offer)
        return offer

    async def lock_open(self, participation_id: int) -> SeatOffer | None:
        """The seat currently held for this participation, if any, locked."""
        stmt = (
            select(SeatOffer)
            .where(
                SeatOffer.participation_id == participation_id,
                SeatOffer.status == SeatOfferStatus.OFFERED,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return await self._session.scalar(stmt)

    async def open_for_game(self, game_id: int) -> dict[int, datetime]:
        """Deadline of every seat being held in the game, keyed by participation id."""
        stmt = (
            select(SeatOffer.participation_id, SeatOffer.expires_at)
            .join(Participation, Participation.id == SeatOffer.participation_id)
            .where(Participation.game_id == game_id, SeatOffer.status == SeatOfferStatus.OFFERED)
        )
        return {pid: expires_at for pid, expires_at in (await self._session.execute(stmt)).all()}

    async def open_for(self, participation_ids: Collection[int]) -> dict[int, datetime]:
        """Deadline of the seat held for each of these participations, if any."""
        if not participation_ids:
            return {}
        stmt = select(SeatOffer.participation_id, SeatOffer.expires_at).where(
            SeatOffer.participation_id.in_(participation_ids),
            SeatOffer.status == SeatOfferStatus.OFFERED,
        )
        return {pid: expires_at for pid, expires_at in (await self._session.execute(stmt)).all()}

    async def game_ids_with_due(self, now: datetime) -> list[int]:
        stmt = (
            select(Participation.game_id)
            .join(SeatOffer, SeatOffer.participation_id == Participation.id)
            .where(SeatOffer.status == SeatOfferStatus.OFFERED, SeatOffer.expires_at <= now)
            .distinct()
            .order_by(Participation.game_id)
        )
        return list((await self._session.scalars(stmt)).all())

    async def lock_due(
        self, game_id: int, now: datetime
    ) -> Sequence[tuple[SeatOffer, Participation]]:
        """Offers of the game whose time is up, with their participations, both locked."""
        stmt = (
            select(SeatOffer, Participation)
            .join(Participation, Participation.id == SeatOffer.participation_id)
            .where(
                Participation.game_id == game_id,
                SeatOffer.status == SeatOfferStatus.OFFERED,
                SeatOffer.expires_at <= now,
            )
            .order_by(SeatOffer.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return [(offer, row) for offer, row in (await self._session.execute(stmt)).all()]
