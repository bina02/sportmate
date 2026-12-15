from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domain.enums import Attendance, ParticipationStatus
from app.models import Participation, User
from app.schemas.game import GameSummary
from app.services.participation_service import MAX_COMPANIONS, MyGame, Roster


class JoinRequest(BaseModel):
    companion_ids: list[int] = Field(
        default_factory=list,
        max_length=MAX_COMPANIONS,
        description="Friends applying together with you (up to 3). They join or wait together.",
    )

    @field_validator("companion_ids")
    @classmethod
    def _unique(cls, value: list[int]) -> list[int]:
        if len(value) != len(set(value)):
            raise ValueError("each companion can be listed once")
        return value


class Member(BaseModel):
    id: int
    nickname: str
    avatar_url: str | None

    @classmethod
    def from_user(cls, user: User) -> Self:
        return cls(id=user.id, nickname=user.nickname, avatar_url=user.avatar_url)


class ParticipationRead(BaseModel):
    id: int
    user: Member
    status: ParticipationStatus
    group_id: UUID | None = Field(description="Shared by people who applied together")
    waitlist_position: int | None = Field(description="1 = next in line. Groups count once")
    offer_expires_at: datetime | None = Field(
        description="Set while a freed seat is being held for this waiting player"
    )
    confirm_by: datetime | None = Field(
        description="Set while a friend who was brought along has not said yes yet"
    )
    joined_at: datetime

    @classmethod
    def build(cls, row: Participation, roster: Roster) -> Self:
        return cls(
            id=row.id,
            user=Member.from_user(row.user),
            status=row.status,
            group_id=row.group_id,
            waitlist_position=roster.waitlist_positions.get(row.id),
            offer_expires_at=roster.offers.get(row.id),
            confirm_by=row.confirm_by,
            joined_at=row.joined_at,
        )


class RosterRead(BaseModel):
    """Who is in a game. Pending requests and the waitlist are listed for the host only."""

    joined: list[ParticipationRead] = Field(description="Host first, then in order of joining")
    pending_count: int
    waitlist_count: int = Field(description="People waiting, groups counted by size")
    pending: list[ParticipationRead] | None = Field(description="Host only")
    waitlist: list[ParticipationRead] | None = Field(description="Host only, in line order")
    me: ParticipationRead | None = Field(description="The signed-in viewer's own entry")
    my_group: list[ParticipationRead] = Field(
        description="Everyone in the viewer's group, the viewer included"
    )

    @classmethod
    def build(cls, roster: Roster, viewer: User | None) -> Self:
        def read(rows: list[Participation]) -> list[ParticipationRead]:
            return [ParticipationRead.build(row, roster) for row in rows]

        host_id = roster.game.host_id
        joined = sorted(
            roster.with_status(ParticipationStatus.JOINED), key=lambda p: p.user_id != host_id
        )
        pending = roster.with_status(ParticipationStatus.PENDING)
        waitlist = sorted(
            roster.with_status(ParticipationStatus.WAITLISTED),
            key=lambda p: (roster.waitlist_positions.get(p.id, 0), p.id),
        )
        is_host = viewer is not None and viewer.id == host_id
        mine = roster.of_user(viewer.id) if viewer else None
        return cls(
            joined=read(joined),
            pending_count=len(pending),
            waitlist_count=len(waitlist),
            pending=read(pending) if is_host else None,
            waitlist=read(waitlist) if is_host else None,
            me=ParticipationRead.build(mine, roster) if mine else None,
            my_group=read(roster.group_of(mine)) if mine and mine.group_id else [],
        )


class MyGameRead(BaseModel):
    """One of the signed-in player's games, with where they stand in it."""

    game: GameSummary
    is_host: bool
    status: ParticipationStatus
    waitlist_position: int | None = Field(description="1 = next in line. Groups count once")
    offer_expires_at: datetime | None = Field(
        description="Set while a freed seat is being held for this player"
    )
    confirm_by: datetime | None = Field(
        description="Set while the player was brought along and has not said yes yet"
    )
    checked_in: bool
    attendance: Attendance | None = Field(description="Final attendance once decided")

    @classmethod
    def build(cls, entry: MyGame) -> Self:
        row = entry.participation
        return cls(
            game=GameSummary.from_game(entry.game),
            is_host=entry.game.host_id == row.user_id,
            status=row.status,
            waitlist_position=entry.waitlist_position,
            offer_expires_at=entry.offer_expires_at,
            confirm_by=row.confirm_by,
            checked_in=row.checked_in_at is not None,
            attendance=row.attendance,
        )
