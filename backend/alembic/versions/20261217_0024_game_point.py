"""game point: one indexed copy of where each game takes place, for distance search

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-16 19:00:00

The nearby search measured COALESCE(pinned spot, venue point) for each game, an
expression neither ix_games_location nor ix_venues_location can serve. games now
carries the effective point itself (point_lat/point_lng: the pin, else the venue's
coordinates) with a GiST index on it, and the pin-only index goes.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("games", sa.Column("point_lat", sa.Numeric(9, 6), nullable=True))
    op.add_column("games", sa.Column("point_lng", sa.Numeric(9, 6), nullable=True))
    op.execute(
        """
        UPDATE games SET point_lat = location_lat, point_lng = location_lng
        WHERE location_lat IS NOT NULL AND location_lng IS NOT NULL
        """
    )
    op.execute(
        """
        UPDATE games SET point_lat = venues.lat, point_lng = venues.lng
        FROM venues
        WHERE games.venue_id = venues.id AND games.location_lat IS NULL
        """
    )
    op.create_index(
        "ix_games_point",
        "games",
        [sa.literal_column("(ST_SetSRID(ST_MakePoint(point_lng, point_lat), 4326)::geography)")],
        postgresql_using="gist",
    )
    op.drop_index("ix_games_location", table_name="games", postgresql_using="gist")


def downgrade() -> None:
    op.create_index(
        "ix_games_location",
        "games",
        [
            sa.literal_column(
                "(ST_SetSRID(ST_MakePoint(location_lng, location_lat), 4326)::geography)"
            )
        ],
        postgresql_using="gist",
    )
    op.drop_index("ix_games_point", table_name="games", postgresql_using="gist")
    op.drop_column("games", "point_lng")
    op.drop_column("games", "point_lat")
