"""account deletion: deleted_at, nullable birth date, HOST_WITHDREW cancel reason

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-15 12:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    # A deleted account keeps its row but not its birth date.
    op.alter_column("users", "birth_date", existing_type=sa.Date(), nullable=True)
    # ADD VALUE cannot run inside a transaction block on older PostgreSQL releases.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE cancel_reason ADD VALUE IF NOT EXISTS 'HOST_WITHDREW'")


def downgrade() -> None:
    # PostgreSQL cannot drop an enum value; HOST_WITHDREW stays in the type.
    # Deleted accounts keep their rows for the games and messages that point at them,
    # but the older schema needs an email, a password and a birth date on every row.
    # Fill them with values that can never sign in (no hash verifies "!").
    op.execute(
        "UPDATE users SET email = 'deleted-' || id || '@invalid',"
        " password_hash = '!', birth_date = DATE '1900-01-01'"
        " WHERE deleted_at IS NOT NULL"
    )
    op.alter_column("users", "birth_date", existing_type=sa.Date(), nullable=False)
    op.drop_column("users", "deleted_at")
