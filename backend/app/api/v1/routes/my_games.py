from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUserDep, ParticipationServiceDep
from app.schemas.participation import MyGameRead

router = APIRouter(prefix="/users/me/games", tags=["participations"])


@router.get("", response_model=list[MyGameRead])
async def list_my_games(
    user: CurrentUserDep,
    service: ParticipationServiceDep,
    when: Annotated[
        Literal["upcoming", "past"],
        Query(description="upcoming: not ended yet, soonest first. past: latest first"),
    ] = "upcoming",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MyGameRead]:
    """Games the player hosts, has joined, waits for, or has asked to join.

    Upcoming games are the ones still on (cancelled games drop out; the notification
    says why); past games are the ones they played in.
    """
    games = await service.games_of(user, upcoming=when == "upcoming", limit=limit, offset=offset)
    return [MyGameRead.build(entry) for entry in games]
