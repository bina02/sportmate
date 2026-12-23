"""reports: players report each other, admins decide, and enough reports hold an account

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-23 00:31:00

`reports` keeps each report with what it pointed at; `sanctions` the warnings, holds,
suspensions and bans that came of them. `users.is_admin` marks who may review them.
See docs/reports.md.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sanctions",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("HOLD", "WARNING", "SUSPENSION", "BAN", name="sanction_kind"),
            nullable=False,
        ),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by", sa.BigInteger(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "ends_at IS NULL OR ends_at > created_at", name=op.f("ck_sanctions_ends_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["users.id"],
            name=op.f("fk_sanctions_decided_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_sanctions_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sanctions")),
    )
    op.create_index(
        "ix_sanctions_user_id_active",
        "sanctions",
        ["user_id"],
        unique=False,
        postgresql_where="lifted_at IS NULL",
    )
    op.create_table(
        "reports",
        sa.Column("id", sa.BigInteger(), nullable=False),
        sa.Column("reporter_id", sa.BigInteger(), nullable=True),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "reason",
            sa.Enum(
                "HARASSMENT",
                "SEXUAL",
                "DANGEROUS_PLAY",
                "SPAM",
                "INAPPROPRIATE_PROFILE",
                "OTHER",
                name="report_reason",
            ),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("message_id", sa.BigInteger(), nullable=True),
        sa.Column("game_id", sa.BigInteger(), nullable=True),
        sa.Column("profile_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("urgent", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "status", sa.Enum("OPEN", "ACTIONED", "DISMISSED", name="report_status"), nullable=False
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by", sa.BigInteger(), nullable=True),
        sa.Column("sanction_id", sa.BigInteger(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("reporter_id <> target_id", name=op.f("ck_reports_not_self")),
        sa.ForeignKeyConstraint(
            ["game_id"], ["games.id"], name=op.f("fk_reports_game_id_games"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["messages.id"],
            name=op.f("fk_reports_message_id_messages"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name=op.f("fk_reports_reporter_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["users.id"],
            name=op.f("fk_reports_resolved_by_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["sanction_id"],
            ["sanctions.id"],
            name=op.f("fk_reports_sanction_id_sanctions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["target_id"], ["users.id"], name=op.f("fk_reports_target_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reports")),
    )
    op.create_index(
        "ix_reports_reporter_id_target_id",
        "reports",
        ["reporter_id", "target_id", "created_at"],
        unique=False,
    )
    op.create_index("ix_reports_target_id_status", "reports", ["target_id", "status"], unique=False)
    op.add_column(
        "users",
        sa.Column("is_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "is_admin")
    op.drop_index("ix_reports_target_id_status", table_name="reports")
    op.drop_index("ix_reports_reporter_id_target_id", table_name="reports")
    op.drop_table("reports")
    op.drop_index(
        "ix_sanctions_user_id_active", table_name="sanctions", postgresql_where="lifted_at IS NULL"
    )
    op.drop_table("sanctions")
    op.execute("DROP TYPE report_status")
    op.execute("DROP TYPE report_reason")
    op.execute("DROP TYPE sanction_kind")
