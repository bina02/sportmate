from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class NotificationOutbox(TimestampMixin, Base):
    """A user's notification, written with the change it reports.

    The row is inserted in the same transaction as the state change, so a rolled-back
    change notifies nobody and a committed one is never forgotten. `dedupe_key` names
    the event; inserting the same event again does nothing. The row then serves twice:
    as the queue entry the worker pushes out, and as the user's inbox entry.
    """

    __tablename__ = "notification_outbox"
    __table_args__ = (
        # The inbox: one user's notifications, newest first.
        Index("ix_notification_outbox_user_id_id", "user_id", "id"),
        Index(
            "ix_notification_outbox_unsent",
            "id",
            postgresql_where=text("sent_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    game_id: Mapped[int | None] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(40))
    dedupe_key: Mapped[str] = mapped_column(String(120), unique=True)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    # When the worker pushed it to the user's devices.
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # When the user opened it. Unread notifications are counted on the bell.
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
