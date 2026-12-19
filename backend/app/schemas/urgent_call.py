from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field

from app.domain.enums import UrgentCallStatus
from app.domain.urgent_call import MAX_SEATS_PER_CALL
from app.services.urgent_call_service import UrgentCallView


class UrgentCallOpen(BaseModel):
    seats: int = Field(1, ge=1, le=MAX_SEATS_PER_CALL, description="Substitutes wanted")


class UrgentCallRead(BaseModel):
    id: int
    status: UrgentCallStatus
    seats: int
    filled: int
    closes_at: datetime
    created_at: datetime


class UrgentCallState(BaseModel):
    """The game's call for substitutes, as the viewer sees it."""

    call: UrgentCallRead | None = Field(description="The most recent call, if any")
    is_open: bool = Field(description="Seats can be taken from it right now")
    seats_left: int
    can_accept: bool = Field(description="You may take a seat now")
    vacancies: int = Field(description="Host only: players the game is short of right now")
    can_open: bool = Field(description="Host only: a call can be opened now")
    calls_left: int = Field(description="Host only: calls that can still be opened")

    @classmethod
    def build(cls, view: UrgentCallView) -> Self:
        call = view.call
        return cls(
            call=UrgentCallRead.model_validate(call, from_attributes=True) if call else None,
            is_open=view.is_open,
            seats_left=call.seats - call.filled if call and view.is_open else 0,
            can_accept=view.can_accept,
            vacancies=view.vacancies,
            can_open=view.can_open,
            calls_left=view.calls_left,
        )
