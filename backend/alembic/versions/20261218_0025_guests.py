"""guests: friends without an account who come along with a player

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-18 12:00:00

A player can apply with up to three guests ("+3"). They have no account: the player's
own participation row holds their seats (guest_count), and the player answers for
them. The host decides per game whether guests are allowed and how many per player
(max_guests, 0 = not allowed), and whether an application with guests waits for their
approval in a game that otherwise seats players at once (guests_need_approval).
guests_no_show is set when the host reports that the player's guests did not come.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "games", sa.Column("max_guests", sa.SmallInteger(), server_default="0", nullable=False)
    )
    op.add_column(
        "games",
        sa.Column("guests_need_approval", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_games_max_guests_range"), "games", "max_guests BETWEEN 0 AND 3"
    )
    op.add_column(
        "participations",
        sa.Column("guest_count", sa.SmallInteger(), server_default="0", nullable=False),
    )
    op.add_column(
        "participations",
        sa.Column("guests_no_show", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_participations_guest_count_range"), "participations", "guest_count BETWEEN 0 AND 3"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_participations_guest_count_range"), "participations", type_="check")
    op.drop_column("participations", "guests_no_show")
    op.drop_column("participations", "guest_count")
    op.drop_constraint(op.f("ck_games_max_guests_range"), "games", type_="check")
    op.drop_column("games", "guests_need_approval")
    op.drop_column("games", "max_guests")
