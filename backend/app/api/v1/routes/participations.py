from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import (
    CurrentUserDep,
    OptionalUserDep,
    ParticipationQueryServiceDep,
    ParticipationServiceDep,
    RateLimiterDep,
    VerifiedUserDep,
    WithdrawalServiceDep,
)
from app.core.config import get_settings
from app.core.rate_limit import RateLimiter
from app.domain.errors import (
    AlreadyAppliedError,
    CannotRemoveError,
    GameClosedError,
    GameFullError,
    GameNotFoundError,
    GroupTooLargeError,
    GuestsNotReducedError,
    GuestsNotSeatedError,
    HostCannotLeaveError,
    InvalidCompanionsError,
    InvitationExpiredError,
    JoinNotAllowedError,
    NoInvitationError,
    NoSeatOfferError,
    NotFriendsError,
    NotHostError,
    NotParticipatingError,
    NotPendingError,
    ParticipationError,
    RequestNotFoundError,
    ScheduleConflictError,
    SeatOfferExpiredError,
)
from app.schemas.participation import GuestsUpdate, JoinRequest, ParticipationRead, RosterRead
from app.services.participation_queries import ROSTER_PAGE_DEFAULT, ROSTER_PAGE_MAX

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
            return HTTPException(403, "Only the host can do this")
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
        case GroupTooLargeError(limit=limit):
            return HTTPException(422, f"Group too large: at most {limit}")
        case GuestsNotReducedError():
            return HTTPException(422, "Guests unchanged")
        case GuestsNotSeatedError():
            return HTTPException(409, "Only a seated player can ask for more guests")
        case JoinNotAllowedError(user_ids=ids):
            return HTTPException(403, f"Cannot join this game: {', '.join(map(str, ids))}")
        case NoInvitationError():
            return HTTPException(404, "Nothing is waiting for your answer")
        case InvitationExpiredError():
            return HTTPException(409, "The time to answer this invitation has passed")
        case CannotRemoveError():
            return HTTPException(409, "This player cannot be removed")
    raise exc


@router.get("", response_model=RosterRead)
async def get_roster(
    game_id: int,
    viewer: OptionalUserDep,
    service: ParticipationQueryServiceDep,
    limit: Annotated[
        int,
        Query(ge=1, le=ROSTER_PAGE_MAX, description="Host only: page size of pending/waitlist"),
    ] = ROSTER_PAGE_DEFAULT,
    offset: Annotated[int, Query(ge=0, description="Host only: skip this many of each")] = 0,
) -> RosterRead:
    """Who has joined, and how many wait. Signed-in viewers also get their own status;
    the host gets the pending requests and the waitlist, one page of each."""
    try:
        roster = await service.roster(game_id, viewer, limit=limit, offset=offset)
    except GameNotFoundError as exc:
        raise _http_error(exc) from None
    return RosterRead.build(roster)


def _too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too many applications",
        headers={"Retry-After": str(retry_after)},
    )


async def _check_join_rate(limiter: RateLimiter, game_id: int, user_id: int) -> str:
    """Count the application against the user's limits. Returns the per-game key.

    The hourly limit counts every attempt. The per-game one counts only applications
    that went through (see `join_game`), so a double tap or a schedule conflict that is
    fixed and sent again does not use up one of the player's tries for that game.
    """
    settings = get_settings()
    hourly = await limiter.hit(f"join:{user_id}", limit=settings.join_limit_per_hour, window=_HOUR)
    if not hourly.allowed:
        raise _too_many(hourly.retry_after)
    per_game = f"join:{user_id}:{game_id}"
    verdict = await limiter.peek(per_game, limit=settings.join_limit_per_game_per_day)
    if not verdict.allowed:
        raise _too_many(verdict.retry_after)
    return per_game


_HOUR = 60 * 60
_DAY = 24 * _HOUR


@router.post("", response_model=list[ParticipationRead], status_code=status.HTTP_201_CREATED)
async def join_game(
    game_id: int,
    user: VerifiedUserDep,
    service: ParticipationServiceDep,
    limiter: RateLimiterDep,
    body: JoinRequest | None = None,
) -> list[ParticipationRead]:
    """Apply for your seat, and one for each guest. The entry comes back JOINED,
    WAITLISTED or PENDING.

    `guests`: friends without an account coming with you, up to the game's
    `max_group_size - 1`. You answer for them: if they do not come, you are recorded
    as a no-show. Applying together with friends who have accounts is no longer
    offered; `companion_ids` is ignored.

    422 `Group too large: at most <n>` when the game takes fewer guests. 409 `Not
    enough seats left` when the host approves guests in a game that is otherwise
    first come, first served, and they do not all fit (such requests do not wait).

    409 `Schedule conflict: <user id>` when the player has a game at an overlapping
    time. 403 `Cannot join this game: <user id>` when the host took them out or does
    not want them in. 429 with `Retry-After` when the user applies too often.
    """
    per_game = await _check_join_rate(limiter, game_id, user.id)
    try:
        roster = await service.join(game_id, user, guests=body.guests if body else 0)
    except (ParticipationError, GameNotFoundError, ScheduleConflictError) as exc:
        raise _http_error(exc) from None
    if get_settings().join_limit_per_game_per_day > 0:
        await limiter.add(per_game, window=_DAY)
    return [ParticipationRead.build(row, roster) for row in roster.participations]


@router.patch("/me", status_code=status.HTTP_204_NO_CONTENT)
async def update_my_guests(
    game_id: int, body: GuestsUpdate, user: CurrentUserDep, service: WithdrawalServiceDep
) -> Response:
    """Change how many guests you bring.

    Fewer: the seats they held go to the waitlist at once. More: asks the host
    (`requested_guest_count` in your entry); the seats are taken when the host
    approves. Only a seated player may ask (409). The number you bring now withdraws
    the request; 422 when there is none. The host's own guests need no answer: they
    take free seats at once (409 if they do not fit).
    """
    try:
        await service.reduce_guests(game_id, user, body.guests)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def leave_game(game_id: int, user: CurrentUserDep, service: WithdrawalServiceDep) -> Response:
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


@router.post("/me/confirm", status_code=status.HTTP_204_NO_CONTENT)
async def confirm_invitation(
    game_id: int, user: VerifiedUserDep, service: ParticipationServiceDep
) -> Response:
    """Say yes to a friend who applied with you (`confirm_by` in your roster entry).

    404 when nothing waits for your answer, 409 once the time to answer has passed. To
    say no, leave with `DELETE .../me`; it is not recorded as a late cancellation.
    403 `Phone verification required` until the friend has verified a phone number.
    """
    try:
        await service.confirm(game_id, user)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{participation_id}/remove", status_code=status.HTTP_204_NO_CONTENT)
async def remove_player(
    game_id: int, participation_id: int, host: CurrentUserDep, service: WithdrawalServiceDep
) -> Response:
    """Host only. Takes a seated or waiting player out; they cannot apply again.

    Their seat goes to the next in line. Pending requests are answered with `reject`.
    """
    try:
        await service.remove(game_id, participation_id, host)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{participation_id}/guests/approve", status_code=status.HTTP_204_NO_CONTENT)
async def approve_guests(
    game_id: int, participation_id: int, host: CurrentUserDep, service: WithdrawalServiceDep
) -> Response:
    """Host only. Seats the extra guests a player asked for, or fails with 409.

    404 when the player has no open request for more guests.
    """
    try:
        await service.approve_guests(game_id, participation_id, host)
    except (ParticipationError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{participation_id}/guests/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_guests(
    game_id: int, participation_id: int, host: CurrentUserDep, service: WithdrawalServiceDep
) -> Response:
    """Host only. Says no to more guests; the player keeps the guests they had."""
    try:
        await service.reject_guests(game_id, participation_id, host)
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
