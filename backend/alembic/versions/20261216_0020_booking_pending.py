"""book the venue once enough players join: booking_status PENDING, BOOKING_NOT_MADE

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-16 18:00:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ADD VALUE cannot run inside a transaction block on older PostgreSQL releases.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'PENDING'")
        op.execute("ALTER TYPE cancel_reason ADD VALUE IF NOT EXISTS 'BOOKING_NOT_MADE'")


def downgrade() -> None:
    # PostgreSQL cannot drop an enum value; both stay in their types. Games still
    # waiting for a booking fall back to "booked", the closest of the old values.
    op.execute("UPDATE games SET booking_status = 'BOOKED' WHERE booking_status = 'PENDING'")
