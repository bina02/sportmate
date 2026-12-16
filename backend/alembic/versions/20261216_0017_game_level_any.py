"""games can be open to every level (ANY)

Games get their own enum, game_level, so that a user's own level stays one of
BEGINNER, INTERMEDIATE and ADVANCED.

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

game_level = sa.Enum("ANY", "BEGINNER", "INTERMEDIATE", "ADVANCED", name="game_level")


def upgrade() -> None:
    game_level.create(op.get_bind())
    op.execute(
        "ALTER TABLE games ALTER COLUMN skill_level TYPE game_level"
        " USING skill_level::text::game_level"
    )


def downgrade() -> None:
    # skill_level has no ANY; such games fall back to BEGINNER, the most welcoming level.
    op.execute(
        "ALTER TABLE games ALTER COLUMN skill_level TYPE skill_level"
        " USING (CASE WHEN skill_level = 'ANY' THEN 'BEGINNER'"
        " ELSE skill_level::text END)::skill_level"
    )
    game_level.drop(op.get_bind())
