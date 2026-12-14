from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import HostTransferStatus, NotificationKind, ParticipationStatus
from app.domain.notifications import Notification
from app.models import Game, HostTransfer, User
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.services.game_service import GameNotFoundError


class HostTransferError(Exception):
    """A request that the host-transfer rules turn down."""


class NotHostError(HostTransferError):
    pass


class NotOfferedError(HostTransferError):
    """Only the player the game was offered to can answer."""


class GameClosedError(HostTransferError):
    pass


class NotSeatedError(HostTransferError):
    """The game can only be handed to a player holding a seat in it."""


class TransferPendingError(HostTransferError):
    pass


class NoTransferError(HostTransferError):
    pass


class SelfTargetError(HostTransferError):
    pass


class HostTransferService:
    """Handing a game over to another seated player.

    The host asks, the player accepts, and only then does `games.host_id` change. The
    former host keeps their seat as an ordinary player and may then leave like anyone
    else. Handing over the venue booking is between the two of them.
    """

    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        participations: ParticipationRepository,
        transfers: HostTransferRepository,
        notifications: NotificationRepository,
    ) -> None:
        self._session = session
        self._games = games
        self._participations = participations
        self._transfers = transfers
        self._notifications = notifications

    async def pending_for(self, game_id: int, viewer: User) -> HostTransfer | None:
        """The open request, for the two people it concerns. Nobody else sees it."""
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        transfer = await self._transfers.pending(game_id)
        if transfer is None or viewer.id not in (transfer.from_user_id, transfer.to_user_id):
            return None
        return transfer

    async def request(self, game_id: int, host: User, to_user_id: int) -> HostTransfer:
        if to_user_id == host.id:
            raise SelfTargetError(game_id)
        seated = await self._is_seated(game_id, to_user_id)
        game = await self._open_game(game_id)
        if game.host_id != host.id:
            raise NotHostError(game_id)
        if not seated:
            raise NotSeatedError(to_user_id)
        if await self._transfers.pending(game_id) is not None:
            raise TransferPendingError(game_id)
        transfer = self._transfers.add(game_id, host.id, to_user_id)
        await self._session.flush()
        await self._notify(NotificationKind.HOST_TRANSFER_REQUESTED, to_user_id, transfer, host)
        await self._session.commit()
        return await self._transfers.pending(game_id)

    async def withdraw(self, game_id: int, host: User) -> None:
        await self._locked_game(game_id)
        transfer = await self._transfers.pending(game_id)
        if transfer is None:
            raise NoTransferError(game_id)
        if transfer.from_user_id != host.id:
            raise NotHostError(game_id)
        _close(transfer, HostTransferStatus.CANCELLED)
        await self._session.commit()

    async def accept(self, game_id: int, user: User) -> None:
        """Become the host. The request must still stand and the player still be seated."""
        # The seat row stays locked to the end: the new host cannot leave half-way.
        seated = await self._is_seated(game_id, user.id)
        game = await self._open_game(game_id)
        transfer = await self._offered_to(game_id, user)
        if not seated:
            raise NotSeatedError(user.id)
        game.host_id = user.id
        _close(transfer, HostTransferStatus.ACCEPTED)
        await self._notify(
            NotificationKind.HOST_TRANSFER_ACCEPTED, transfer.from_user_id, transfer, user
        )
        await self._session.commit()

    async def decline(self, game_id: int, user: User) -> None:
        await self._locked_game(game_id)
        transfer = await self._offered_to(game_id, user)
        _close(transfer, HostTransferStatus.DECLINED)
        await self._notify(
            NotificationKind.HOST_TRANSFER_DECLINED, transfer.from_user_id, transfer, user
        )
        await self._session.commit()

    async def _locked_game(self, game_id: int) -> Game:
        """The game, with its row locked: changes to who hosts it run one at a time."""
        await self._games.lock(game_id)
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        return game

    async def _open_game(self, game_id: int) -> Game:
        game = await self._locked_game(game_id)
        if game.status not in LIVE_GAME_STATUSES or game.starts_at <= datetime.now(UTC):
            raise GameClosedError(game_id)
        return game

    async def _offered_to(self, game_id: int, user: User) -> HostTransfer:
        transfer = await self._transfers.pending(game_id)
        if transfer is None:
            raise NoTransferError(game_id)
        if transfer.to_user_id != user.id:
            raise NotOfferedError(game_id)
        return transfer

    async def _is_seated(self, game_id: int, user_id: int) -> bool:
        """Whether the user holds a seat. Locks their row.

        Taken before the game row, the same order as a player leaving the game, so the
        two cannot deadlock.
        """
        row = (await self._participations.lock_for_users(game_id, [user_id])).get(user_id)
        return row is not None and row.status == ParticipationStatus.JOINED

    async def _notify(
        self, kind: NotificationKind, to: int, transfer: HostTransfer, sender: User
    ) -> None:
        await self._notifications.enqueue(
            [
                Notification(
                    user_id=to,
                    kind=kind,
                    game_id=transfer.game_id,
                    dedupe_key=f"{kind.value.lower()}:{transfer.id}",
                    data={"user_id": sender.id, "nickname": sender.nickname},
                )
            ]
        )


def _close(transfer: HostTransfer, status: HostTransferStatus) -> None:
    transfer.status = status
    transfer.resolved_at = datetime.now(UTC)
