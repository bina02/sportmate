from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import AttendanceServiceDep, CurrentUserDep, ParticipationQueryServiceDep
from app.schemas.participation import MonthRecordRead, MyGameRead, OverlappingGame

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


@router.get("/overlapping", response_model=list[OverlappingGame])
async def my_overlapping_games(
    user: CurrentUserDep,
    service: ParticipationQueryServiceDep,
    starts_at: Annotated[datetime, Query(description="Start of the slot, with a UTC offset")],
    ends_at: Annotated[datetime, Query(description="End of the slot, with a UTC offset")],
) -> list[OverlappingGame]:
    """The player's own live games (joined, waiting or pending) that overlap a slot.

    Lets the form for posting a game say so on the step where the time is entered,
    instead of only when the game is refused with 409 at the end. Back-to-back games
    do not overlap.
    """
    if starts_at.tzinfo is None or ends_at.tzinfo is None:
        raise HTTPException(422, "starts_at and ends_at need a UTC offset")
    if ends_at <= starts_at:
        raise HTTPException(422, "ends_at must be after starts_at")
    games = await service.overlapping(user, starts_at, ends_at)
    return [
        OverlappingGame(id=g.id, title=g.title, starts_at=g.starts_at, ends_at=g.ends_at)
        for g in games
    ]
