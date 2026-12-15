"""game sport name for sport "other"

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-15 10:20:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("sport_name", sa.String(length=30), nullable=True))


def downgrade() -> None:
    op.drop_column("games", "sport_name")
