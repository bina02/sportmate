"""municipalities: Okinawa's boundaries, so a pin's area comes from where it is

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-28 00:32:00

A pinned game's area was whatever the host's form sent, and the form could send a
town the pin is not in. `municipalities` holds the 41 boundaries
(data/okinawa_municipalities.geojson) and the server now works the area out from the
pin. Pinned games already saved get the area their pin is in.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BOUNDARIES = Path(__file__).resolve().parents[2] / "data" / "okinawa_municipalities.geojson"


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE municipalities (
            code VARCHAR(5) NOT NULL,
            name VARCHAR(50) NOT NULL,
            boundary geography(MultiPolygon,4326) NOT NULL,
            CONSTRAINT pk_municipalities PRIMARY KEY (code),
            CONSTRAINT uq_municipalities_name UNIQUE (name)
        )
        """
    )
    op.create_index(
        "ix_municipalities_boundary", "municipalities", ["boundary"], postgresql_using="gist"
    )
    insert = sa.text(
        """
        INSERT INTO municipalities (code, name, boundary)
        VALUES (:code, :name, ST_GeomFromGeoJSON(:geometry)::geography)
        """
    )
    features = json.loads(BOUNDARIES.read_text(encoding="utf-8"))["features"]
    op.get_bind().execute(
        insert,
        [
            {
                "code": f["properties"]["code"],
                "name": f["properties"]["name"],
                "geometry": json.dumps(f["geometry"]),
            }
            for f in features
        ],
    )
    # Same rule as MunicipalityRepository.at: the town the pin is in, else the
    # nearest within 1 km (a beach or a pier just past the coastline).
    op.execute(
        """
        UPDATE games SET area = COALESCE((
            SELECT name FROM municipalities
            WHERE ST_DWithin(boundary, pinned.pin, 1000)
            ORDER BY ST_Distance(boundary, pinned.pin)
            LIMIT 1
        ), area)
        FROM (
            SELECT id, ST_SetSRID(ST_MakePoint(location_lng, location_lat), 4326)::geography AS pin
            FROM games WHERE location_lat IS NOT NULL AND location_lng IS NOT NULL
        ) AS pinned
        WHERE games.id = pinned.id
        """
    )


def downgrade() -> None:
    # Corrected areas stay: they are right whichever way the form works.
    op.drop_index("ix_municipalities_boundary", table_name="municipalities")
    op.drop_table("municipalities")
