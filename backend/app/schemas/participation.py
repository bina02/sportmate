from datetime import datetime
from typing import Self
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.abuse import MAX_GUESTS, MAX_HOST_GUESTS
from app.domain.attendance import MonthRecord
from app.domain.enums import Attendance, ParticipationStatus
from app.models import Participation, User
from app.schemas.game import GameSummary
from app.services.participation_queries import MyGame, Roster, RosterView


class Member(BaseModel):
    id: int
    nickname: str
    avatar_url: str | None

    @classmethod
    def from_user(cls, user: User) -> Self:
        return cls(id=user.id, nickname=user.nickname, avatar_url=user.avatar_url)


class FoundUser(Member):
    """A search result. The handle tells apart people with the same nickname."""

    handle: str

    @classmethod
    def from_user(cls, user: User) -> Self:
        return cls(
            id=user.id, nickname=user.nickname, avatar_url=user.avatar_url, handle=user.handle
        )


class JoinRequest(BaseModel):
    guests: int = Field(
        0, ge=0, le=MAX_GUESTS, description="Friends without an account coming with you"
    )


class GuestsUpdate(BaseModel):
    guests: int = Field(
        ge=0, le=MAX_HOST_GUESTS, description="Fewer than now, or more to ask the host"
    )


class ParticipationRead(BaseModel):
    id: int
    user: Member
    status: ParticipationStatus
    guest_count: int = Field(description="Friends without an account coming with this player")
    requested_guest_count: int | None = Field(
        default=None, description="Set while the player asks the host to bring more guests"
    )
    group_id: UUID | None = Field(description="Shared by people who applied together")
    waitlist_position: int | None = Field(description="1 = next in line. Groups count once")
    offer_expires_at: datetime | None = Field(
        description="Set while a freed seat is being held for this waiting player"
    )
    confirm_by: datetime | None = Field(
        description="Set while a friend who was brought along has not said yes yet"
    )
    is_substitute: bool = Field(
        default=False, description="Joined during the game from the host's call for players"
    )
    left_early: bool = Field(
        default=False, description="Checked in, then left while the game was being played"
    )
    joined_at: datetime

    @classmethod
    def build(cls, row: Participation, roster: Roster | RosterView) -> Self:
        return cls(
            id=row.id,
            user=Member.from_user(row.user),
            status=row.status,
            guest_count=row.guest_count,
            requested_guest_count=row.requested_guest_count,
            group_id=row.group_id,
            waitlist_position=roster.waitlist_positions.get(row.id),
            offer_expires_at=roster.offers.get(row.id),
            confirm_by=row.confirm_by,
            is_substitute=row.is_substitute,
            left_early=row.left_early_at is not None,
            joined_at=row.joined_at,
        )


class RosterRead(BaseModel):
    """Who is in a game. Pending requests and the waitlist are listed for the host only,
    one page (`limit`, `offset`) at a time; everyone gets their counts."""

    joined: list[ParticipationRead] = Field(description="Host first, then in order of joining")
    pending_count: int
    waitlist_count: int = Field(description="People waiting, groups counted by size")
    pending: list[ParticipationRead] | None = Field(
        description="Host only: one page, in order of arrival"
    )
    waitlist: list[ParticipationRead] | None = Field(
        description="Host only: one page, in line order"
    )
    me: ParticipationRead | None = Field(description="The signed-in viewer's own entry")
    my_group: list[ParticipationRead] = Field(
        description="Everyone in the viewer's group, the viewer included"
    )
    line_goes_first: bool = Field(
        default=False,
        description="Free seats are being kept for the first group on the waitlist: "
        "a new application joins the line even though the game is not full",
    )

    @classmethod
    def build(cls, roster: RosterView) -> Self:
        def read(rows: list[Participation] | None) -> list[ParticipationRead] | None:
            return None if rows is None else [ParticipationRead.build(r, roster) for r in rows]

        return cls(
            joined=read(roster.joined),
            pending_count=roster.pending_count,
            waitlist_count=roster.waitlist_count,
            pending=read(roster.pending),
            waitlist=read(roster.waitlist),
            me=ParticipationRead.build(roster.me, roster) if roster.me else None,
            my_group=read(roster.my_group),
            line_goes_first=roster.line_goes_first,
        )


class MyGameRead(BaseModel):
    """One of the signed-in player's games, with where they stand in it."""

    game: GameSummary
    is_host: bool
    status: ParticipationStatus
    guest_count: int = Field(description="Friends without an account coming with the player")
    waitlist_position: int | None = Field(description="1 = next in line. Groups count once")
    offer_expires_at: datetime | None = Field(
        description="Set while a freed seat is being held for this player"
    )
    confirm_by: datetime | None = Field(
        description="Set while the player was brought along and has not said yes yet"
    )
    checked_in: bool
    attendance: Attendance | None = Field(description="Final attendance once decided")
    left_early: bool = Field(
        default=False, description="The player checked in, then left during the game"
    )
    pending_count: int = Field(
        description="Requests waiting for the host's answer; 0 unless the player hosts"
    )

    @classmethod
    def build(cls, entry: MyGame) -> Self:
        row = entry.participation
        return cls(
            game=GameSummary.from_game(entry.game),
            is_host=entry.game.host_id == row.user_id,
            status=row.status,
            guest_count=row.guest_count,
            waitlist_position=entry.waitlist_position,
            offer_expires_at=entry.offer_expires_at,
            confirm_by=row.confirm_by,
            checked_in=row.checked_in_at is not None,
            attendance=row.attendance,
            left_early=row.left_early_at is not None,
            pending_count=entry.pending_count,
        )


class OverlappingGame(BaseModel):
    """One of the player's own games at an overlapping time."""

    id: int
    title: str
    starts_at: datetime
    ends_at: datetime


class MonthRecordRead(BaseModel):
    """The player's month in numbers, counted from the games they attended."""

    month: int = Field(description="This month, 1-12 (Okinawa calendar)")
    this_month: int = Field(description="Games attended this month")
    last_month: int = Field(description="Games attended last month")
    streak_weeks: int = Field(
        description="Weeks in a row with a game attended; this week counts once played"
    )
    recent_weeks: list[bool] = Field(
        description="Played in each of the last 7 weeks (Monday to Sunday), oldest first"
    )

    @classmethod
    def build(cls, record: MonthRecord) -> Self:
        return cls(
            month=record.month,
            this_month=record.this_month,
            last_month=record.last_month,
            streak_weeks=record.streak_weeks,
            recent_weeks=record.recent_weeks,
        )
