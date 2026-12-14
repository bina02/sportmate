"""cancel reason and minimum-players check marker

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-14 20:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

cancel_reason = postgresql.ENUM("NOT_ENOUGH_PLAYERS", name="cancel_reason")


def upgrade() -> None:
    cancel_reason.create(op.get_bind())
    op.add_column("games", sa.Column("cancel_reason", cancel_reason, nullable=True))
    op.add_column(
        "games", sa.Column("min_players_checked_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Games already inside the 24-hour window are not checked retroactively.
    op.execute(
        "UPDATE games SET min_players_checked_at = now() "
        "WHERE starts_at <= now() + interval '24 hours'"
    )


def downgrade() -> None:
    op.drop_column("games", "min_players_checked_at")
    op.drop_column("games", "cancel_reason")
    cancel_reason.drop(op.get_bind())
