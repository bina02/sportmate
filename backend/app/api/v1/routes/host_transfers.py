from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUserDep, HostTransferServiceDep
from app.schemas.host_transfer import HostTransferRead, HostTransferRequest
from app.services.game_service import GameNotFoundError
from app.services.host_transfer_service import (
    GameClosedError,
    HostTransferError,
    NotHostError,
    NotOfferedError,
    NoTransferError,
    NotSeatedError,
    SelfTargetError,
    TransferPendingError,
)

router = APIRouter(prefix="/games/{game_id}/host-transfer", tags=["host transfer"])

_NO_CONTENT = status.HTTP_204_NO_CONTENT


def _http_error(exc: HostTransferError | GameNotFoundError) -> HTTPException:
    match exc:
        case GameNotFoundError():
            return HTTPException(404, "Game not found")
        case NoTransferError():
            return HTTPException(404, "No open request to hand this game over")
        case NotHostError():
            return HTTPException(403, "Only the host can hand the game over")
        case NotOfferedError():
            return HTTPException(403, "This game was not offered to you")
        case GameClosedError():
            return HTTPException(409, "This game can no longer change hosts")
        case TransferPendingError():
            return HTTPException(409, "Another player has already been asked")
        case NotSeatedError():
            return HTTPException(422, "The new host must hold a seat in the game")
        case SelfTargetError():
            return HTTPException(422, "You are already the host")
    raise exc


@router.get("", response_model=HostTransferRead | None)
async def get_host_transfer(
    game_id: int, user: CurrentUserDep, service: HostTransferServiceDep
) -> HostTransferRead | None:
    """The open request, or null. Only the host and the player asked see it."""
    try:
        transfer = await service.pending_for(game_id, user)
    except GameNotFoundError as exc:
        raise _http_error(exc) from None
    return HostTransferRead.build(transfer) if transfer else None


@router.post("", response_model=HostTransferRead, status_code=status.HTTP_201_CREATED)
async def request_host_transfer(
    game_id: int, body: HostTransferRequest, host: CurrentUserDep, service: HostTransferServiceDep
) -> HostTransferRead:
    """Host only. Ask a seated player to take the game over; nothing changes until they accept."""
    try:
        transfer = await service.request(game_id, host, body.user_id)
    except (HostTransferError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return HostTransferRead.build(transfer)


@router.delete("", status_code=_NO_CONTENT)
async def withdraw_host_transfer(
    game_id: int, host: CurrentUserDep, service: HostTransferServiceDep
) -> Response:
    """Host only. Take the request back."""
    try:
        await service.withdraw(game_id, host)
    except (HostTransferError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.post("/accept", status_code=_NO_CONTENT)
async def accept_host_transfer(
    game_id: int, user: CurrentUserDep, service: HostTransferServiceDep
) -> Response:
    """Become the host. The former host stays in the game as a player."""
    try:
        await service.accept(game_id, user)
    except (HostTransferError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.post("/decline", status_code=_NO_CONTENT)
async def decline_host_transfer(
    game_id: int, user: CurrentUserDep, service: HostTransferServiceDep
) -> Response:
    try:
        await service.decline(game_id, user)
    except (HostTransferError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)
