from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import ConversationType
from app.models._types import pg_enum
from app.models.base import Base, TimestampMixin
from app.models.user import User


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint(
            "(type = 'GAME' AND game_id IS NOT NULL) OR (type = 'DM' AND game_id IS NULL)",
            name="game_id_matches_type",
        ),
        CheckConstraint("(type = 'DM') = (dm_key IS NOT NULL)", name="dm_key_matches_type"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    type: Mapped[ConversationType] = mapped_column(pg_enum(ConversationType, "conversation_type"))
    game_id: Mapped[int | None] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), unique=True
    )
    # "<lower user id>:<higher user id>" for a DM, so two people share exactly one.
    dm_key: Mapped[str | None] = mapped_column(String(40), unique=True)


class ConversationMember(Base):
    """Members of DM conversations. Game chat members come from participations."""

    __tablename__ = "conversation_members"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Message(TimestampMixin, Base):
    __tablename__ = "messages"
    # Pages are read newest first by id, which follows insertion order.
    __table_args__ = (Index(None, "conversation_id", "id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)

    sender: Mapped[User] = relationship(lazy="raise")


class ConversationRead(Base):
    """How far a user has read a conversation. Unread = newer messages from others."""

    __tablename__ = "conversation_reads"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    last_read_message_id: Mapped[int] = mapped_column(BigInteger)


class ConversationLeave(Base):
    """A player who left the chat of a game that is over. The chat drops out of their
    list, they get no more of its messages, and they cannot open it again."""

    __tablename__ = "conversation_leaves"

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    left_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
