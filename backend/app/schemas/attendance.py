from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field, model_validator

from app.domain.attendance import REVIEW_PERIOD, check_in_window
from app.domain.enums import Attendance, CheckInMethod, LeaveReason
from app.models import Participation
from app.schemas.participation import Member
from app.services.attendance_service import AttendanceSheet, Position


class PositionIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    accuracy_m: float = Field(
        default=0, ge=0, description="Accuracy radius the device reports, in metres"
    )

    def to_position(self) -> Position:
        return Position(lat=self.lat, lng=self.lng, accuracy_m=self.accuracy_m)


class CheckInRequest(BaseModel):
    """Either the device's position, or the code scanned from another player's screen."""

    position: PositionIn | None = None
    code: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        if (self.position is None) == (self.code is None):
            raise ValueError("send either position or code")
        return self


class CheckInRead(BaseModel):
    checked_in_at: datetime
    method: CheckInMethod

    @classmethod
    def build(cls, row: Participation) -> Self:
        return cls(checked_in_at=row.checked_in_at, method=row.check_in_method)


class CheckInCode(BaseModel):
    code: str
    expires_at: datetime


class LeaveEarlyRequest(BaseModel):
    reason: LeaveReason


class EarlyLeaveRecord(BaseModel):
    user_id: int = Field(description="The checked-in player who left")
    reason: LeaveReason | None = Field(
        description="INJURY is excused; PERSONAL is recorded as LEFT_EARLY. "
        "null: they did not leave after all"
    )


class AttendanceAnswer(BaseModel):
    user_id: int
    attended: bool = Field(default=True, description="true: they were there. false: they were not")


class GuestAttendance(BaseModel):
    user_id: int = Field(description="The player who brought the guests")
    came: bool = Field(description="false: the guests did not come")


class PlayerAttendanceRead(BaseModel):
    user: Member
    checked_in: bool
    left_early: bool
    leave_reason: LeaveReason | None = Field(description="Why they left, as it stands now")
    leave_confirmed: bool = Field(description="The host confirmed the leave and its reason")
    is_substitute: bool = Field(description="Joined during the game from a call for players")
    can_record_leave: bool = Field(description="You (the host) may record this player's leave")
    attendance: Attendance | None = Field(description="Final result; null until it is decided")
    guest_count: int = Field(description="Guests without an account the player brought")
    guests_no_show: bool = Field(description="The host reported that the guests did not come")
    my_answer: bool | None = Field(description="What you said about this player, if anything")
    can_answer: bool = Field(description="You may vouch for or dispute this player now")


class AttendanceSheetRead(BaseModel):
    """Check-in state of a game, for its seated players."""

    check_in_opens_at: datetime
    check_in_closes_at: datetime
    review_closes_at: datetime = Field(description="Attendance becomes final after this")
    me: PlayerAttendanceRead
    players: list[PlayerAttendanceRead]

    @classmethod
    def build(cls, sheet: AttendanceSheet) -> Self:
        opens_at, closes_at = check_in_window(sheet.game.starts_at)
        players = [
            PlayerAttendanceRead(
                user=Member.from_user(p.participation.user),
                checked_in=p.participation.checked_in_at is not None,
                left_early=p.participation.left_early_at is not None,
                leave_reason=p.participation.leave_reason,
                leave_confirmed=p.participation.leave_confirmed_by_host,
                is_substitute=p.participation.is_substitute,
                can_record_leave=p.can_record_leave,
                attendance=p.participation.attendance,
                guest_count=p.participation.guest_count,
                guests_no_show=p.participation.guests_no_show,
                my_answer=p.my_answer,
                can_answer=p.can_answer,
            )
            for p in sheet.players
        ]
        return cls(
            check_in_opens_at=opens_at,
            # A substitute checks in until the game ends.
            check_in_closes_at=sheet.game.ends_at if sheet.me.is_substitute else closes_at,
            review_closes_at=sheet.game.ends_at + REVIEW_PERIOD,
            me=next(p for p in players if p.user.id == sheet.me.user_id),
            players=players,
        )
