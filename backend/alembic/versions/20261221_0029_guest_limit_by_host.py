"""guests: the host decides how many, and may bring their own

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-21 12:00:00

max_guests was 0-3 and one group could take at most half the roster. The host now
picks any number up to the roster less their seat and the player's (98 with the
largest roster, 100). The host may also bring guests to their own game, every seat
but theirs (99), held on their own participation row like a player's.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _set_range(high: int) -> None:
    op.drop_constraint(op.f("ck_games_max_guests_range"), "games", type_="check")
    op.create_check_constraint(
        op.f("ck_games_max_guests_range"), "games", f"max_guests BETWEEN 0 AND {high}"
    )
    op.drop_constraint(op.f("ck_participations_guest_count_range"), "participations", type_="check")
    op.create_check_constraint(
        op.f("ck_participations_guest_count_range"),
        "participations",
        f"guest_count BETWEEN 0 AND {high}",
    )


def upgrade() -> None:
    _set_range(99)


def downgrade() -> None:
    # Lossy: settings and applications above the old cap come down to three guests.
    op.execute("UPDATE games SET max_guests = 3 WHERE max_guests > 3")
    op.execute("UPDATE participations SET guest_count = 3 WHERE guest_count > 3")
    _set_range(3)
