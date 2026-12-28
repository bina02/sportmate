from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints

from app.domain.chat import MAX_MESSAGE_LENGTH
from app.domain.enums import AgeGroup, ConversationType, GameStatus
from app.domain.school import age_group
from app.schemas.game import SportSummary
from app.schemas.participation import Member
from app.services.chat_service import ConversationView, MessageView

MessageBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE_LENGTH)
]


class DmCreate(BaseModel):
    user_id: int


class MessageCreate(BaseModel):
    body: MessageBody


class ReadMarker(BaseModel):
    message_id: int | None = Field(
        default=None, description="Read up to this message; omit for everything so far"
    )


class MessageRead(BaseModel):
    id: int
    sender: Member
    body: str
    created_at: datetime
    sender_blocked: bool = Field(
        description="You have blocked the sender; the app shows the message folded"
    )

    @classmethod
    def build(cls, view: MessageView) -> Self:
        message = view.message
        return cls(
            id=message.id,
            sender=Member.from_user(message.sender),
            body=message.body,
            created_at=message.created_at,
            sender_blocked=view.sender_blocked,
        )


class DmPartner(Member):
    # Shown at the top of the conversation when the other person is a school student.
    age_group: AgeGroup


class LastMessage(BaseModel):
    id: int
    sender_id: int
    body: str
    created_at: datetime


class ConversationRead(BaseModel):
    id: int
    type: ConversationType
    title: str = Field(description="The other person's nickname, or the game's title")
    other: DmPartner | None = Field(description="DM only")
    game_id: int | None = Field(description="Game chat only")
    game_status: GameStatus | None = Field(description="Game chat only")
    sport: SportSummary | None = Field(description="Game chat only: picks the list thumbnail")
    cover_url: str | None = Field(
        description="Game chat only: the host's photo. None: show the sport's preset picture"
    )
    last_message: LastMessage | None
    unread_count: int
    can_send: bool = Field(
        description="False once you are no longer friends, or the game chat is read-only"
    )
    can_leave: bool = Field(
        description="Game chat only: the game has ended or was cancelled, so you may leave"
    )

    @classmethod
    def build(cls, view: ConversationView) -> Self:
        other, game, last = view.other, view.game, view.last_message
        return cls(
            id=view.conversation.id,
            type=view.conversation.type,
            title=other.nickname if other else game.title,
            other=None
            if other is None
            else DmPartner(
                id=other.id,
                nickname=other.nickname,
                avatar_url=other.avatar_url,
                age_group=age_group(other.birth_date),
            ),
            game_id=view.conversation.game_id,
            game_status=game.status if game else None,
            sport=SportSummary(code=game.sport.code, name=game.sport_name or game.sport.name)
            if game
            else None,
            cover_url=game.cover_url if game else None,
            last_message=None
            if last is None
            else LastMessage(
                id=last.id, sender_id=last.sender_id, body=last.body, created_at=last.created_at
            ),
            unread_count=view.unread_count,
            can_send=view.can_send,
            can_leave=view.can_leave,
        )


class UnreadCount(BaseModel):
    unread_count: int
