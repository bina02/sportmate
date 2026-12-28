from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile, status

from app.api.deps import (
    CurrentUserDep,
    GameBookingServiceDep,
    GameCoverServiceDep,
    GameEditServiceDep,
    GameServiceDep,
    OptionalUserDep,
    VerifiedUserDep,
    WithdrawalServiceDep,
)
from app.api.v1.uploads import UPLOAD_GUARDS, UPLOAD_RESPONSES, read_upload
from app.domain.errors import (
    GameClosedError,
    GameNotFoundError,
    NotHostError,
    ScheduleConflictError,
)
from app.domain.images import InvalidImageError
from app.models import User
from app.repositories.game_repository import GeoPoint
from app.schemas.game import GameBooked, GameCancel, GameCreate, GameDetail, GameEdit, GameSummary
from app.services.game_edit_service import GameChanges, GameEditRefusedError
from app.services.game_service import GameService, InvalidGameError

router = APIRouter(prefix="/games", tags=["games"])


@router.get("", response_model=list[GameSummary])
async def search_games(
    service: GameServiceDep,
    viewer: OptionalUserDep,
    sport: Annotated[str | None, Query(description="Sport code, e.g. futsal")] = None,
    sports: Annotated[
        str | None,
        Query(max_length=300, description="Comma-separated sport codes: games of any of them"),
    ] = None,
    area: Annotated[str | None, Query(description="Municipality, e.g. 那覇市")] = None,
    date_from: Annotated[date | None, Query(description="First day, Okinawa time")] = None,
    date_to: Annotated[date | None, Query(description="Last day (inclusive)")] = None,
    has_seats: Annotated[bool, Query(description="Only games that are not full")] = False,
    friends: Annotated[
        bool, Query(description="Only games a friend hosts or has joined (signed-in)")
    ] = False,
    exclude_mine: Annotated[
        bool,
        Query(description="Leave out games the viewer hosts or has applied to (signed-in)"),
    ] = False,
    within_hours: Annotated[
        int | None, Query(ge=1, le=72, description="Only games starting in the next N hours")
    ] = None,
    sort: Annotated[
        Literal["soon", "near"], Query(description="soon: soonest first. near: nearest first")
    ] = "soon",
    lat: Annotated[float | None, Query(ge=-90, le=90, description="The viewer's position")] = None,
    lng: Annotated[float | None, Query(ge=-180, le=180)] = None,
    radius_km: Annotated[
        float | None, Query(gt=0, le=100, description="Only games within this distance")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[GameSummary]:
    """Upcoming games (open or confirmed), soonest first, or nearest first with `sort=near`.

    With `lat` and `lng` every game carries `distance_m`, measured to its pinned spot or
    its venue. `sort=near` and `radius_km` need them. The position is used for this
    request only and is not stored.

    Games already under way whose host is calling for substitutes (急募) come first,
    with `urgent_seats`, unless `date_from` is after today.

    Signed-in viewers do not get games hosted by users they have blocked.
    """
    if friends and viewer is None:
        raise HTTPException(401, "Sign in to see your friends' games")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be before date_from")
    if (lat is None) != (lng is None):
        raise HTTPException(422, "lat and lng go together")
    near = GeoPoint(lat=lat, lng=lng) if lat is not None and lng is not None else None
    if near is None and (sort == "near" or radius_km is not None):
        raise HTTPException(422, "sort=near and radius_km need lat and lng")
    rows = await service.search(
        sport=sport,
        sports=tuple(c.strip() for c in (sports or "").split(",") if c.strip()),
        area=area,
        date_from=date_from,
        date_to=date_to,
        only_with_seats=has_seats,
        viewer=viewer,
        only_with_friends=friends,
        exclude_own=exclude_mine,
        within_hours=within_hours,
        near=near,
        radius_km=radius_km,
        nearest_first=sort == "near",
        limit=limit,
        offset=offset,
    )
    return [GameSummary.from_game(g, distance_m=d, urgent_seats=u) for g, d, u in rows]


@router.post("", response_model=GameDetail, status_code=status.HTTP_201_CREATED)
async def create_game(
    body: GameCreate, user: VerifiedUserDep, service: GameServiceDep, response: Response
) -> GameDetail:
    """Post a game. The host takes the first seat.

    403 `Phone verification required` until the host has verified a phone number.
    """
    try:
        game = await service.create(user, body)
    except InvalidGameError as exc:
        raise HTTPException(422, str(exc)) from None
    except ScheduleConflictError as exc:
        if exc.user_ids == [user.id]:
            raise HTTPException(409, "You already have a game at this time") from None
        raise HTTPException(
            409, f"Schedule conflict: {', '.join(map(str, exc.user_ids))}"
        ) from None
    response.headers["Location"] = f"{router.prefix}/{game.id}"
    return GameDetail.from_game(game)


@router.get("/{game_id}", response_model=GameDetail)
async def get_game(game_id: int, service: GameServiceDep, viewer: OptionalUserDep) -> GameDetail:
    try:
        game = await service.get(game_id)
    except GameNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found") from None
    return GameDetail.from_game(
        game, blocked_user_joined=await service.blocked_user_joined(game_id, viewer)
    )


@router.patch(
    "/{game_id}",
    response_model=GameDetail,
    responses={
        403: {"description": "Not the host"},
        404: {"description": "No such game"},
        409: {"description": "The game was cancelled, has started or has finished"},
        422: {"description": "The change would make the game worse for its players"},
    },
)
async def edit_game(
    game_id: int,
    body: GameEdit,
    host: CurrentUserDep,
    edits: GameEditServiceDep,
    games: GameServiceDep,
) -> GameDetail:
    """Host only. Change the game in ways that cannot hurt the players already in it.

    The title, ひとこと, court number and 持ち物・ルール can be rewritten (`""` clears an
    optional one), the capacity raised and the minimum lowered. New seats go to the
    waitlist first. Everything else stays as posted: call the game off to change it.
    """
    given = body.model_fields_set
    texts = {"tagline", "court_no", "notes"}
    changes = GameChanges(
        **{
            name: (getattr(body, name) or None) if name in texts else getattr(body, name)
            for name in given
            if name in texts or getattr(body, name) is not None
        }
    )
    try:
        await edits.edit(game_id, host, changes)
    except GameNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found") from None
    except NotHostError:
        raise HTTPException(403, "Only the host can change this game") from None
    except GameClosedError:
        raise HTTPException(409, "This game can no longer be changed") from None
    except GameEditRefusedError as exc:
        raise HTTPException(422, str(exc)) from None
    return await _detail(game_id, host, games)


@router.post("/{game_id}/cancel", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_game(
    game_id: int,
    host: CurrentUserDep,
    service: WithdrawalServiceDep,
    body: GameCancel | None = None,
) -> Response:
    """Host only. Call the game off before it starts; everyone in it is told.

    Within three hours of the start it is recorded on the host as a late cancellation.
    """
    try:
        await service.call_off(game_id, host, body.note if body else None)
    except GameNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found") from None
    except NotHostError:
        raise HTTPException(403, "Only the host can cancel this game") from None
    except GameClosedError:
        raise HTTPException(409, "This game can no longer be cancelled") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{game_id}/booked",
    response_model=GameDetail,
    responses={
        403: {"description": "Not the host"},
        404: {"description": "No such game"},
        409: {"description": "The game was cancelled or has finished"},
    },
)
async def mark_booked(
    game_id: int,
    host: CurrentUserDep,
    booking: GameBookingServiceDep,
    games: GameServiceDep,
    body: GameBooked | None = None,
) -> GameDetail:
    """Host only. The venue is booked (予約完了).

    For a game posted with `booking_status` PENDING: it becomes BOOKED, and the game is
    no longer cancelled for want of a booking 24 hours before the start.
    """
    try:
        await booking.mark_booked(game_id, host, body.court_no if body else None)
    except GameNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Game not found") from None
    except NotHostError:
        raise HTTPException(403, "Only the host can change the booking") from None
    except GameClosedError:
        raise HTTPException(409, "This game can no longer be changed") from None
    return await _detail(game_id, host, games)


_cover_errors: dict[int | str, dict[str, object]] = {
    403: {"description": "Not the host"},
    404: {"description": "No such game"},
    409: {"description": "The game was cancelled or has finished"},
}


@router.put(
    "/{game_id}/cover",
    response_model=GameDetail,
    dependencies=UPLOAD_GUARDS,
    responses=UPLOAD_RESPONSES | _cover_errors,
)
async def upload_cover(
    game_id: int,
    file: UploadFile,
    host: CurrentUserDep,
    covers: GameCoverServiceDep,
    games: GameServiceDep,
) -> GameDetail:
    """Host only. Set the photo at the top of the game. JPEG, PNG or WebP up to 10 MB.

    Fitted inside 1280px and stored as WebP without its metadata. Without one, the
    game shows its sport's preset picture.
    """
    try:
        await covers.set_cover(game_id, host, await read_upload(file))
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (GameNotFoundError, NotHostError, GameClosedError) as exc:
        raise _cover_error(exc) from None
    return await _detail(game_id, host, games)


@router.delete("/{game_id}/cover", response_model=GameDetail, responses=_cover_errors)
async def delete_cover(
    game_id: int, host: CurrentUserDep, covers: GameCoverServiceDep, games: GameServiceDep
) -> GameDetail:
    """Host only. Go back to the sport's preset picture."""
    try:
        await covers.remove_cover(game_id, host)
    except (GameNotFoundError, NotHostError, GameClosedError) as exc:
        raise _cover_error(exc) from None
    return await _detail(game_id, host, games)


async def _detail(game_id: int, viewer: User, games: GameService) -> GameDetail:
    blocked = await games.blocked_user_joined(game_id, viewer)
    return GameDetail.from_game(await games.get(game_id), blocked_user_joined=blocked)


def _cover_error(exc: Exception) -> HTTPException:
    if isinstance(exc, GameNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Game not found")
    if isinstance(exc, NotHostError):
        return HTTPException(403, "Only the host can change the cover")
    return HTTPException(409, "This game can no longer be changed")
