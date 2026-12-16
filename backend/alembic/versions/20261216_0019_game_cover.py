"""a cover photo the host uploads for a game: games.cover_url

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-16 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("cover_url", sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column("games", "cover_url")
