from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AdminUserDep, CurrentUserDep, ReportServiceDep
from app.schemas.report import (
    CaseRead,
    CaseSummary,
    DecisionCreate,
    ReportCreate,
    Restriction,
    SanctionRead,
)
from app.services.report_service import (
    AlreadyReportedError,
    InvalidDecisionError,
    ReportedGameNotFoundError,
    ReportedMessageNotFoundError,
    ReportError,
    ReportLimitError,
    SelfReportError,
)
from app.services.user_service import UserNotFoundError

router = APIRouter(tags=["reports"])


def _http_error(exc: ReportError | UserNotFoundError) -> HTTPException:
    match exc:
        case UserNotFoundError():
            return HTTPException(404, "User not found")
        case ReportedMessageNotFoundError():
            return HTTPException(404, "Message not found")
        case ReportedGameNotFoundError():
            return HTTPException(404, "Game not found")
        case SelfReportError():
            return HTTPException(422, "You cannot report yourself")
        case AlreadyReportedError():
            return HTTPException(409, "You have already reported this user today")
        case ReportLimitError():
            return HTTPException(429, "Too many reports today")
        case InvalidDecisionError():
            return HTTPException(422, str(exc))
    raise exc


@router.post("/reports", status_code=status.HTTP_204_NO_CONTENT)
async def create_report(
    body: ReportCreate, user: CurrentUserDep, service: ReportServiceDep
) -> Response:
    """Report a player. They are not told. With `block` (the default) they are also
    blocked.

    `message_id` points at a chat message of theirs in a conversation you can read;
    `game_id` at a game you were both in. Once per player and day (409), and at most
    `REPORT_LIMIT_PER_DAY` reports a day in all (429).
    """
    try:
        await service.report(user, body.draft())
    except (ReportError, UserNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/users/me/restriction", response_model=Restriction)
async def my_restriction(user: CurrentUserDep, service: ReportServiceDep) -> Restriction:
    """Whether you are held, suspended or banned, and until when."""
    return Restriction.build(await service.restriction(user))


# Admin pages. 404 for anyone who is not an admin.


@router.get("/admin/reports", response_model=list[CaseSummary])
async def list_cases(admin: AdminUserDep, service: ReportServiceDep) -> list[CaseSummary]:
    """Players with open reports: urgent ones first, then held ones, then by how many
    players reported them."""
    return [CaseSummary.build(case) for case in await service.open_cases()]


@router.get("/admin/reports/users/{user_id}", response_model=CaseRead)
async def get_case(user_id: int, admin: AdminUserDep, service: ReportServiceDep) -> CaseRead:
    """Every report on the player (and their earlier accounts), with the chat around
    each reported message, and what was decided before."""
    try:
        return CaseRead.build(await service.case(user_id))
    except UserNotFoundError as exc:
        raise _http_error(exc) from None


@router.post("/admin/reports/users/{user_id}/decision", response_model=SanctionRead | None)
async def decide(
    user_id: int, body: DecisionCreate, admin: AdminUserDep, service: ReportServiceDep
) -> SanctionRead | None:
    """Close the player's open reports. Any decision ends an automatic hold; a
    suspension or ban replaces one in force. The player is notified unless dismissed."""
    try:
        sanction = await service.decide(admin, user_id, body.action, days=body.days, note=body.note)
    except (ReportError, UserNotFoundError) as exc:
        raise _http_error(exc) from None
    return SanctionRead.build(sanction) if sanction else None


@router.post("/admin/users/{user_id}/lift", status_code=status.HTTP_204_NO_CONTENT)
async def lift(user_id: int, admin: AdminUserDep, service: ReportServiceDep) -> Response:
    """End every hold, suspension and ban in force on the player."""
    try:
        await service.lift(admin, user_id)
    except UserNotFoundError as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
