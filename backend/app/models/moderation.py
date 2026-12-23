"""Reports about players, and what admins (or the automatic hold) decided about them.

See docs/reports.md.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    false,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.enums import ReportReason, ReportStatus, SanctionKind
from app.models._types import pg_enum
from app.models.base import Base, TimestampMixin


class Sanction(TimestampMixin, Base):
    """A warning, a hold, a suspension or a ban on an account.

    Read through `same_person`, like a block: deleting the account and signing up again
    with the same phone or LINE account does not lift it.
    """

    __tablename__ = "sanctions"
    __table_args__ = (
        CheckConstraint("ends_at IS NULL OR ends_at > created_at", name="ends_after_start"),
        Index("ix_sanctions_user_id_active", "user_id", postgresql_where="lifted_at IS NULL"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    kind: Mapped[SanctionKind] = mapped_column(pg_enum(SanctionKind, "sanction_kind"))
    # None: until lifted (a hold, a ban). A warning ends at once.
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The admin who decided; None for the automatic hold.
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Shown to the player.
    note: Mapped[str | None] = mapped_column(String(500))
    # Set when an admin's later decision replaced it (a hold always ends this way).
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Report(TimestampMixin, Base):
    """One player's report about another.

    Chat messages are never deleted, so a report on a message points at it. A report on
    a profile keeps what the profile showed at the time, because the player can change
    it afterwards.
    """

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("reporter_id <> target_id", name="not_self"),
        Index("ix_reports_target_id_status", "target_id", "status"),
        Index("ix_reports_reporter_id_target_id", "reporter_id", "target_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # SET NULL keeps the report when the reporter deletes their account.
    reporter_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    reason: Mapped[ReportReason] = mapped_column(pg_enum(ReportReason, "report_reason"))
    note: Mapped[str | None] = mapped_column(Text)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("messages.id", ondelete="SET NULL"))
    game_id: Mapped[int | None] = mapped_column(ForeignKey("games.id", ondelete="SET NULL"))
    # nickname, handle, bio, avatar_url and photo urls when the report was made.
    profile_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    # A sexual report with a junior-high or high-school student on either side: the
    # admin list puts it first, however few reports there are.
    urgent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[ReportStatus] = mapped_column(
        pg_enum(ReportStatus, "report_status"), default=ReportStatus.OPEN
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sanction_id: Mapped[int | None] = mapped_column(ForeignKey("sanctions.id", ondelete="SET NULL"))
