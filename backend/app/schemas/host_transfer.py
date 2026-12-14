from datetime import datetime
from typing import Self

from pydantic import BaseModel

from app.models import HostTransfer
from app.schemas.participation import Member


class HostTransferRequest(BaseModel):
    user_id: int


class HostTransferRead(BaseModel):
    """An open request to take a game over."""

    from_user_id: int
    to_user: Member
    created_at: datetime

    @classmethod
    def build(cls, transfer: HostTransfer) -> Self:
        return cls(
            from_user_id=transfer.from_user_id,
            to_user=Member.from_user(transfer.to_user),
            created_at=transfer.created_at,
        )
