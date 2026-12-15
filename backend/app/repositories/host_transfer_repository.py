from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domain.enums import HostTransferStatus
from app.models import HostTransfer, User


class HostTransferRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, game_id: int, from_user_id: int, to_user_id: int) -> HostTransfer:
        transfer = HostTransfer(
            game_id=game_id,
            from_user_id=from_user_id,
            to_user_id=to_user_id,
            status=HostTransferStatus.PENDING,
        )
        self._session.add(transfer)
        return transfer

    async def pending(self, game_id: int) -> HostTransfer | None:
        """The open request of the game, with the player it was offered to."""
        stmt = (
            select(HostTransfer)
            .where(HostTransfer.game_id == game_id, HostTransfer.status == _PENDING)
            .options(joinedload(HostTransfer.to_user).lazyload(User.sports))
            .execution_options(populate_existing=True)
        )
        return await self._session.scalar(stmt)

    async def cancel_pending_to(self, game_id: int, to_user_id: int, now: datetime) -> None:
        """Close the open request to this player, if there is one (they left the game)."""
        await self._session.execute(
            update(HostTransfer)
            .where(
                HostTransfer.game_id == game_id,
                HostTransfer.to_user_id == to_user_id,
                HostTransfer.status == _PENDING,
            )
            .values(status=HostTransferStatus.CANCELLED, resolved_at=now)
            .execution_options(synchronize_session=False)
        )

    async def cancel_pending(self, game_id: int, now: datetime) -> None:
        """Close the game's open request, if there is one (the game was called off)."""
        await self._session.execute(
            update(HostTransfer)
            .where(HostTransfer.game_id == game_id, HostTransfer.status == _PENDING)
            .values(status=HostTransferStatus.CANCELLED, resolved_at=now)
            .execution_options(synchronize_session=False)
        )


_PENDING = HostTransferStatus.PENDING
