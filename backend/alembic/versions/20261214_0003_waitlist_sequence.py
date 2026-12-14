"""waitlist number sequence

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-14 18:00:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE participations_waitlist_no_seq")


def downgrade() -> None:
    op.execute("DROP SEQUENCE participations_waitlist_no_seq")
