from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import GameServiceDep, OptionalUserDep, VerifiedUserDep
from app.schemas.game import GameCreate, GameDetail, GameSummary
from app.services.game_service import (
    GameNotFoundError,
    InvalidGameError,
    NotFriendsError,
    ScheduleConflictError,
)

router = APIRouter(prefix="/games", tags=["games"])


@router.get("", response_model=list[GameSummary])
async def search_games(
    service: GameServiceDep,
    viewer: OptionalUserDep,
    sport: Annotated[str | None, Query(description="Sport code, e.g. futsal")] = None,
    area: Annotated[str | None, Query(description="Municipality, e.g. 那覇市")] = None,
    date_from: Annotated[date | None, Query(description="First day, Okinawa time")] = None,
    date_to: Annotated[date | None, Query(description="Last day (inclusive)")] = None,
    has_seats: Annotated[bool, Query(description="Only games that are not full")] = False,
    friends: Annotated[
        bool, Query(description="Only games a friend hosts or has joined (signed-in)")
    ] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[GameSummary]:
    """Upcoming games (open or confirmed), soonest first.

    Signed-in viewers do not get games hosted by users they have blocked.
    """
    if friends and viewer is None:
        raise HTTPException(401, "Sign in to see your friends' games")
    if date_from and date_to and date_to < date_from:
        raise HTTPException(422, "date_to must not be before date_from")
    games = await service.search(
        sport=sport,
        area=area,
        date_from=date_from,
        date_to=date_to,
        only_with_seats=has_seats,
        viewer=viewer,
        only_with_friends=friends,
        limit=limit,
        offset=offset,
    )
    return [GameSummary.from_game(g) for g in games]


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
    except NotFriendsError as exc:
        raise HTTPException(422, f"Not your friends: {', '.join(map(str, exc.user_ids))}") from None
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
