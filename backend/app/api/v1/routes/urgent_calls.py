from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUserDep, OptionalUserDep, UrgentCallServiceDep, VerifiedUserDep
from app.domain.errors import (
    AlreadyAppliedError,
    GameNotFoundError,
    JoinNotAllowedError,
    NotHostError,
    ParticipationError,
    ScheduleConflictError,
)
from app.schemas.urgent_call import UrgentCallOpen, UrgentCallState
from app.services.urgent_call_service import (
    CallAlreadyOpenError,
    CallFilledError,
    CallWindowClosedError,
    NoOpenCallError,
    NoVacancyError,
    TooManyCallsError,
    UrgentCallError,
)

router = APIRouter(prefix="/games/{game_id}/urgent-call", tags=["urgent call"])

_NO_CONTENT = status.HTTP_204_NO_CONTENT

_FAILURES = (UrgentCallError, ParticipationError, GameNotFoundError, ScheduleConflictError)
_Failure = UrgentCallError | ParticipationError | GameNotFoundError | ScheduleConflictError


def _http_error(exc: _Failure) -> HTTPException:
    match exc:
        case GameNotFoundError():
            return HTTPException(404, "Game not found")
        case NoOpenCallError():
            return HTTPException(404, "This game is not calling for players")
        case NotHostError():
            return HTTPException(403, "Only the host can do this")
        case JoinNotAllowedError():
            return HTTPException(403, "Cannot join this game")
        case CallFilledError():
            return HTTPException(409, "Someone else took the seat")
        case AlreadyAppliedError():
            return HTTPException(409, "You are already in this game")
        case ScheduleConflictError():
            return HTTPException(409, "Schedule conflict")
        case CallAlreadyOpenError():
            return HTTPException(409, "A call is already open")
        case TooManyCallsError():
            return HTTPException(409, "No more calls can be opened for this game")
        case CallWindowClosedError():
            return HTTPException(409, "Players can only be called for while the game is on")
        case NoVacancyError(vacancies=vacancies):
            return HTTPException(409, f"The game is short of {vacancies} player(s)")
    raise exc


@router.get("", response_model=UrgentCallState)
async def get_urgent_call(
    game_id: int, viewer: OptionalUserDep, service: UrgentCallServiceDep
) -> UrgentCallState:
    """Whether the game is calling for substitutes, and what the viewer can do about it."""
    try:
        view = await service.view(game_id, viewer)
    except GameNotFoundError as exc:
        raise _http_error(exc) from None
    return UrgentCallState.build(view)


@router.post("", response_model=UrgentCallState, status_code=status.HTTP_201_CREATED)
async def open_urgent_call(
    game_id: int, body: UrgentCallOpen, host: CurrentUserDep, service: UrgentCallServiceDep
) -> UrgentCallState:
    """Host only: call for substitutes while the game is on.

    From the start until 15 minutes before the end, for at most as many players as the
    game is short of (seated players who have not checked in or who left, and seats
    nobody took). Players who were waiting for this game and players in the same area
    (those of the game's sport first) are notified, and the game shows in the search;
    the first to accept get the seats.
    """
    try:
        await service.open(game_id, host, body.seats)
        view = await service.view(game_id, host)
    except _FAILURES as exc:
        raise _http_error(exc) from None
    return UrgentCallState.build(view)


@router.delete("", status_code=_NO_CONTENT)
async def close_urgent_call(
    game_id: int, host: CurrentUserDep, service: UrgentCallServiceDep
) -> Response:
    """Host only: stop taking substitutes. Players who already accepted stay in."""
    try:
        await service.close(game_id, host)
    except _FAILURES as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.post("/accept", status_code=_NO_CONTENT)
async def accept_urgent_call(
    game_id: int, user: VerifiedUserDep, service: UrgentCallServiceDep
) -> Response:
    """Take a seat from the open call. First come, first served.

    You are in the game at once and check in when you arrive, any time until the game
    ends. `409` when someone else was faster or you have another game at that time.
    """
    try:
        await service.accept(game_id, user)
    except _FAILURES as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)
