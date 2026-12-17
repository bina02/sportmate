from typing import Annotated, Literal

from fastapi import APIRouter, Query

from app.api.deps import AttendanceServiceDep, CurrentUserDep, ParticipationQueryServiceDep
from app.schemas.participation import MonthRecordRead, MyGameRead

router = APIRouter(prefix="/users/me/games", tags=["participations"])


@router.get("", response_model=list[MyGameRead])
async def list_my_games(
    user: CurrentUserDep,
    service: ParticipationQueryServiceDep,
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


@router.get("/record", response_model=MonthRecordRead)
async def my_month_record(user: CurrentUserDep, service: AttendanceServiceDep) -> MonthRecordRead:
    """Games attended this month and last, and weeks in a row with a game attended.

    The home screen's 〇月の記録, counted on the server so the app does not page
    through every past game for three numbers.
    """
    return MonthRecordRead.build(await service.month_record(user))
