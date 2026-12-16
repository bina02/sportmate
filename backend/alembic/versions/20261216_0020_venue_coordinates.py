"""venue coordinates: fill lat/lng for the seeded venues that had none

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-16 17:00:00

Distance search (sort=near, radius_km) measures games at a venue from the venue's
point, so a venue without one never shows a distance. The seed CSV now carries
coordinates for these venues too; this migration brings databases that were seeded
before (production included) up to date. Only rows that still have no coordinates
are touched, so a venue someone has since placed by hand keeps its point.

Three venues also get the municipality that was missing or wrong in the CSV
(サッカーパークあかんま is in Ishigaki, not Onna); games held there that have no
area yet take it too, so the area filter finds them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# name, lat, lng, municipality (None: keep the current one)
VENUES: list[tuple[str, str, str, str | None]] = [
    ("沖縄県総合運動公園陸上競技場", "26.308515", "127.821196", None),
    ("かいぎんフィールド国頭", "26.725281", "128.161581", "国頭村"),
    ("西原町民陸上競技場", "26.235786", "127.756617", None),
    ("西原町東崎公園サッカー場", "26.213214", "127.770325", None),
    ("糸満市西崎陸上競技場", "26.147141", "127.662785", None),
    ("恩納村赤間サッカー場", "26.471746", "127.840778", None),
    ("南風原町黄金森陸上競技場", "26.190438", "127.733563", None),
    ("中城村ごさまる陸上競技場", "26.258945", "127.791790", None),
    ("南城市陸上競技場", "26.145057", "127.769845", None),
    ("八重瀬町東風平サッカー場", "26.157025", "127.716544", None),
    ("豊見城陸上競技場", "26.174200", "127.692255", None),
    ("フットサルティーダイン沖縄", "26.163670", "127.666466", None),
    ("フットサルパーク東浜", "26.204437", "127.757188", None),
    ("サッカーパークあかんま", "24.424171", "124.210663", "石垣市"),
    ("ドリームコート(花・水・緑の大回廊公園)", "26.195312", "127.739688", "南風原町"),
    ("QUGA FOOTBALL PARK OKINAWA", "26.178562", "127.652438", "那覇市"),
    ("ラウンドワンスタジアム沖縄宜野湾店", "26.275896", "127.731022", None),
    ("ぎのわん海浜公園 多目的運動場", "26.280219", "127.735879", None),
    ("沖縄県総合運動公園レクリエーションドーム", "26.306977", "127.825002", None),
    ("嘉手納町スポーツドーム", "26.369230", "127.772590", None),
    ("うるま市具志川ドーム", "26.358253", "127.865133", None),
    ("かりゆしホテルズボールパーク宜野座DOME", "26.484160", "127.974245", None),
    ("奥武山多目的屋内運動場", "26.204619", "127.673902", None),
    ("那覇市民体育館", "26.201782", "127.715164", None),
    ("沖縄市体育館(コザ運動公園)", "26.332996", "127.787724", None),
    ("浦添市民体育館", "26.250579", "127.722851", None),
    ("宜野湾市立体育館", "26.280188", "127.735937", None),
    ("豊見城市民体育館", "26.162689", "127.654711", None),
    ("中城村民体育館", "26.258563", "127.792187", None),
    ("本部町民体育館", "26.675937", "127.895562", None),
    ("今帰仁総合運動公園 村民体育館", "26.695062", "127.977937", None),
]


def upgrade() -> None:
    conn = op.get_bind()
    for name, lat, lng, area in VENUES:
        conn.execute(
            sa.text(
                "UPDATE venues SET lat = CAST(:lat AS numeric), lng = CAST(:lng AS numeric) "
                "WHERE name = :name AND lat IS NULL AND lng IS NULL"
            ),
            {"name": name, "lat": lat, "lng": lng},
        )
        if area is not None:
            conn.execute(
                sa.text(
                    "UPDATE venues SET area = :area "
                    "WHERE name = :name AND (area IS NULL OR area <> :area)"
                ),
                {"name": name, "area": area},
            )
            conn.execute(
                sa.text(
                    "UPDATE games SET area = :area FROM venues "
                    "WHERE games.venue_id = venues.id AND venues.name = :name "
                    "AND games.area IS NULL"
                ),
                {"name": name, "area": area},
            )


def downgrade() -> None:
    # Data only: the coordinates are correct whichever schema version runs, so they stay.
    pass
