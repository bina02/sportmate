"""the host calls a game off: HOST_CANCELLED cancel reason, games.cancel_note

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-16 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("cancel_note", sa.String(200), nullable=True))
    # ADD VALUE cannot run inside a transaction block on older PostgreSQL releases.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE cancel_reason ADD VALUE IF NOT EXISTS 'HOST_CANCELLED'")


def downgrade() -> None:
    # PostgreSQL cannot drop an enum value; HOST_CANCELLED stays in the type.
    op.drop_column("games", "cancel_note")
