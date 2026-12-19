"""game tagline: the host's one line (ひとこと) shown under the title on lists

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-19 20:00:00

A short line that sets the mood ("初心者歓迎！終わったらご飯行きましょう"), apart from
notes, which holds what players must bring and follow.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("tagline", sa.String(30), nullable=True))


def downgrade() -> None:
    op.drop_column("games", "tagline")
