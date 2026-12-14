from typing import Self

from pydantic import BaseModel, Field

from app.domain.enums import FriendshipState
from app.schemas.participation import Member
from app.services.social_service import FriendRequests


class FriendRequestCreate(BaseModel):
    user_id: int


class FriendRequestResult(BaseModel):
    state: FriendshipState = Field(
        description="REQUEST_SENT, or FRIENDS when the other user had already asked you"
    )


class FriendRequestsRead(BaseModel):
    incoming: list[Member] = Field(description="Waiting for your answer, newest first")
    outgoing: list[Member] = Field(description="Sent by you and not answered yet")

    @classmethod
    def build(cls, requests: FriendRequests) -> Self:
        return cls(
            incoming=[Member.from_user(u) for u in requests.incoming],
            outgoing=[Member.from_user(u) for u in requests.outgoing],
        )
