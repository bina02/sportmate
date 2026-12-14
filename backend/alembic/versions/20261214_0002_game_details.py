"""game title, end time, area and notes

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14 16:40:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("title", sa.String(length=60), nullable=True))
    op.add_column("games", sa.Column("area", sa.String(length=50), nullable=True))
    op.add_column("games", sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("games", sa.Column("fee_note", sa.String(length=100), nullable=True))
    op.add_column("games", sa.Column("notes", sa.Text(), nullable=True))

    # Backfill rows written before these columns existed, then require them.
    op.execute(
        """
        UPDATE games SET
            title = (SELECT name FROM sports WHERE sports.id = games.sport_id),
            area = (SELECT area FROM venues WHERE venues.id = games.venue_id),
            ends_at = starts_at + interval '2 hours'
        """
    )
    op.alter_column("games", "title", nullable=False)
    op.alter_column("games", "ends_at", nullable=False)

    op.create_check_constraint(op.f("ck_games_ends_after_start"), "games", "ends_at > starts_at")
    op.create_index(op.f("ix_games_area"), "games", ["area"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_games_area"), table_name="games")
    op.drop_constraint(op.f("ck_games_ends_after_start"), "games", type_="check")
    op.drop_column("games", "notes")
    op.drop_column("games", "fee_note")
    op.drop_column("games", "ends_at")
    op.drop_column("games", "area")
    op.drop_column("games", "title")
