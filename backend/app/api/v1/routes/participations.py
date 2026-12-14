from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUserDep, OptionalUserDep, ParticipationServiceDep
from app.schemas.participation import JoinRequest, ParticipationRead, RosterRead
from app.services.game_service import GameNotFoundError, ScheduleConflictError
from app.services.participation_service import (
    AlreadyAppliedError,
    GameClosedError,
    GameFullError,
    HostCannotLeaveError,
    InvalidCompanionsError,
    NoSeatOfferError,
    NotFriendsError,
    NotHostError,
    NotParticipatingError,
    NotPendingError,
    ParticipationError,
    RequestNotFoundError,
    SeatOfferExpiredError,
)

router = APIRouter(prefix="/games/{game_id}/participations", tags=["participations"])


_Failure = ParticipationError | GameNotFoundError | ScheduleConflictError


def _http_error(exc: _Failure) -> HTTPException:
    """One place that turns rule violations into status codes and stable messages."""
    match exc:
        case GameNotFoundError():
            return HTTPException(404, "Game not found")
        case RequestNotFoundError():
            return HTTPException(404, "Request not found")
        case NotParticipatingError():
            return HTTPException(404, "You are not in this game")
        case NoSeatOfferError():
            return HTTPException(404, "No seat is being held for you")
        case SeatOfferExpiredError():
            return HTTPException(409, "The time to accept this seat has passed")
        case NotHostError():
            return HTTPException(403, "Only the host can answer requests")
        case GameClosedError():
            return HTTPException(409, "This game is no longer taking players")
        case AlreadyAppliedError(user_ids=ids):
            return HTTPException(409, f"Already applied: {', '.join(map(str, ids))}")
        case ScheduleConflictError(user_ids=ids):
            return HTTPException(409, f"Schedule conflict: {', '.join(map(str, ids))}")
        case HostCannotLeaveError():
            return HTTPException(409, "The host cannot leave their own game")
        case NotPendingError():
            return HTTPException(409, "This request has already been answered")
        case GameFullError():
            return HTTPException(409, "Not enough seats left")
        case NotFriendsError(user_ids=ids):
            return HTTPException(422, f"Not your friends: {', '.join(map(str, ids))}")
        case InvalidCompanionsError():
            return HTTPException(422, str(exc))
    raise exc


@router.get("", response_model=RosterRead)
async def get_roster(
    game_id: int, viewer: OptionalUserDep, service: ParticipationServiceDep
) -> RosterRead:
    """Who has joined. Signed-in viewers also get their own status; the host gets requests."""
    try:
        roster = await service.roster(game_id)
    except GameNotFoundError as exc:
        raise _http_error(exc) from None
    return RosterRead.build(roster, viewer)


@router.post("", response_model=list[ParticipationRead], status_code=status.HTTP_201_CREATED)
async def join_game(
    game_id: int, body: JoinRequest, user: CurrentUserDep, service: ParticipationServiceDep
) -> list[ParticipationRead]:
    """Apply, alone or with friends. Each entry comes back JOINED, WAITLISTED or PENDING.

    409 `Schedule conflict: <user ids>` when someone in the request already has a game
    at an overlapping time; the app offers to apply again without those friends.
    """
    try:
        ids = await service.join(game_id, user, body.companion_ids)
        roster = await service.roster(game_id)
    except (ParticipationError, GameNotFoundError, ScheduleConflictError) as exc:
        raise _http_error(exc) from None
    rows = {p.id: p for p in roster.participations}
    return [ParticipationRead.build(rows[pid], roster) for pid in ids]


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def leave_game(
    game_id: int, user: CurrentUserDep, service: ParticipationServiceDep
) -> Response:
    """Cancel your own place, waitlist spot or request. Friends you applied with stay in."""
    try:
        await service.cancel(game_id, user)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/offer/accept", status_code=status.HTTP_204_NO_CONTENT)
async def accept_seat_offer(
    game_id: int, user: CurrentUserDep, service: ParticipationServiceDep
) -> Response:
    """Take the seat being held for you (`offer_expires_at` in your roster entry).

    404 when no seat is held, 409 once the time to accept has passed. To turn the
    seat down, leave the waitlist with `DELETE .../me`; it moves on to the next player.
    """
    try:
        await service.accept_offer(game_id, user)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{participation_id}/approve", status_code=status.HTTP_204_NO_CONTENT)
async def approve_request(
    game_id: int, participation_id: int, host: CurrentUserDep, service: ParticipationServiceDep
) -> Response:
    """Host only. Seats the whole group the request belongs to, or fails with 409."""
    try:
        await service.approve(game_id, participation_id, host)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{participation_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_request(
    game_id: int, participation_id: int, host: CurrentUserDep, service: ParticipationServiceDep
) -> Response:
    """Host only. Turns down the whole group the request belongs to."""
    try:
        await service.reject(game_id, participation_id, host)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
