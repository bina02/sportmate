from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AttendanceServiceDep, CurrentUserDep
from app.domain.errors import GameNotFoundError
from app.schemas.attendance import (
    AttendanceAnswer,
    AttendanceSheetRead,
    CheckInCode,
    CheckInRead,
    CheckInRequest,
    EarlyLeaveRecord,
    GuestAttendance,
    LeaveEarlyRequest,
)
from app.services.attendance_service import (
    AttendanceError,
    CheckInClosedError,
    InvalidCodeError,
    NoCoordinatesError,
    NoGuestsError,
    NotCheckedInError,
    NotGameHostError,
    NotPlayerError,
    OutOfRangeError,
    RelatedPlayerError,
    ReviewClosedError,
    SelfTargetError,
    TargetCheckedInError,
    TargetNotCheckedInError,
    TargetNotFoundError,
)

router = APIRouter(prefix="/games/{game_id}", tags=["attendance"])

_NO_CONTENT = status.HTTP_204_NO_CONTENT


def _http_error(exc: AttendanceError | GameNotFoundError) -> HTTPException:
    match exc:
        case GameNotFoundError():
            return HTTPException(404, "Game not found")
        case TargetNotFoundError():
            return HTTPException(404, "This user holds no seat in the game")
        case NoGuestsError():
            return HTTPException(404, "This player brought no guests")
        case NotGameHostError():
            return HTTPException(403, "Only the host can do this")
        case NotPlayerError():
            return HTTPException(403, "Only players in the game can do this")
        case NotCheckedInError():
            return HTTPException(403, "Check in first")
        case RelatedPlayerError():
            return HTTPException(
                403, "Friends and people who applied together cannot check each other in"
            )
        case ReviewClosedError():
            return HTTPException(409, "Attendance can no longer be changed")
        case TargetCheckedInError():
            return HTTPException(409, "This player has checked in")
        case TargetNotCheckedInError():
            return HTTPException(409, "This player has not checked in")
        case CheckInClosedError():
            return HTTPException(422, "Check-in is not open")
        case OutOfRangeError(distance=distance, allowed=allowed):
            return HTTPException(
                422, f"Too far from the venue: {distance:.0f} m away, {allowed:.0f} m allowed"
            )
        case NoCoordinatesError():
            return HTTPException(422, "This venue has no location on record")
        case InvalidCodeError():
            return HTTPException(422, "This code is not valid")
        case SelfTargetError():
            return HTTPException(422, "You cannot answer for yourself")
    raise exc


@router.get("/attendance", response_model=AttendanceSheetRead)
async def get_attendance(
    game_id: int, user: CurrentUserDep, service: AttendanceServiceDep
) -> AttendanceSheetRead:
    """Who has checked in. For players holding a seat in the game."""
    try:
        sheet = await service.sheet(game_id, user)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return AttendanceSheetRead.build(sheet)


@router.post("/check-in", response_model=CheckInRead)
async def check_in(
    game_id: int, body: CheckInRequest, user: CurrentUserDep, service: AttendanceServiceDep
) -> CheckInRead:
    """Check in, from 30 minutes before the start until 30 minutes after it.

    By position: within the venue's radius (100 m unless set otherwise), widened by
    the reported accuracy up to 300 m. The position is not stored. By code: scanned
    from a player who has already checked in and is neither a friend nor someone you
    applied with.
    """
    try:
        position = body.position.to_position() if body.position else None
        row = await service.check_in(game_id, user, position=position, code=body.code)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return CheckInRead.build(row)


@router.get("/check-in/code", response_model=CheckInCode)
async def get_check_in_code(
    game_id: int, user: CurrentUserDep, service: AttendanceServiceDep
) -> CheckInCode:
    """A code for other players to scan. Only for players who have checked in."""
    try:
        code, expires_at = await service.code(game_id, user)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return CheckInCode(code=code, expires_at=expires_at)


@router.post("/check-in/leave", status_code=_NO_CONTENT)
async def leave_early(
    game_id: int, body: LeaveEarlyRequest, user: CurrentUserDep, service: AttendanceServiceDep
) -> Response:
    """Say that you have to leave during the game. The host is told.

    Recorded as `LEFT_EARLY` when attendance is made final, unless the host confirms
    a reason that excuses it (an injury).
    """
    try:
        await service.leave_early(game_id, user, body.reason)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.post("/early-leaves", status_code=_NO_CONTENT)
async def record_leave(
    game_id: int, body: EarlyLeaveRecord, user: CurrentUserDep, service: AttendanceServiceDep
) -> Response:
    """Host only: say that a checked-in player left during the game, and why.

    The host's reason decides the record: `INJURY` keeps the player as attended,
    `PERSONAL` is recorded as `LEFT_EARLY`. `reason: null` takes the leave back. From
    the start of the game until 24 hours after its end.
    """
    try:
        await service.record_leave(game_id, user, body.user_id, body.reason)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.post("/attendance-confirmations", status_code=_NO_CONTENT)
async def answer_attendance(
    game_id: int, body: AttendanceAnswer, user: CurrentUserDep, service: AttendanceServiceDep
) -> Response:
    """Vouch for a player who could not check in, or say they were not there.

    From the start of the game until 24 hours after its end. Two vouches and no
    dispute count as attended.
    """
    try:
        await service.answer(game_id, user, body.user_id, attended=body.attended)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.post("/guest-attendance", status_code=_NO_CONTENT)
async def report_guests(
    game_id: int, body: GuestAttendance, user: CurrentUserDep, service: AttendanceServiceDep
) -> Response:
    """Host only: say whether the guests a player brought came.

    Guests have no account and cannot check in. `came: false` records the player who
    brought them as a no-show when attendance is made final; `came: true` takes that
    back. From the start of the game until 24 hours after its end.
    """
    try:
        await service.report_guests(game_id, user, body.user_id, came=body.came)
    except (AttendanceError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=_NO_CONTENT)
