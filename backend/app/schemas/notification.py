from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, Field

from app.domain.enums import NotificationKind
from app.models import NotificationOutbox


class NotificationRead(BaseModel):
    id: int
    kind: NotificationKind
    game_id: int | None
    game_title: str | None
    data: dict[str, Any] = Field(
        description="Details by kind, e.g. `expires_at` for SEAT_OFFERED, `nickname` for requests"
    )
    created_at: datetime
    read_at: datetime | None

    @classmethod
    def build(cls, row: NotificationOutbox, game_title: str | None) -> Self:
        return cls(
            id=row.id,
            kind=NotificationKind(row.kind),
            game_id=row.game_id,
            game_title=game_title,
            data=row.data,
            created_at=row.created_at,
            read_at=row.read_at,
        )


class UnreadNotifications(BaseModel):
    unread_count: int
