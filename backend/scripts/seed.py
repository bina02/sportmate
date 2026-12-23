"""Load reference data: sports and the Okinawa venue list.

Idempotent: rows are upserted by their natural key (sports.code, venues.name),
so the script can run again after the CSV is edited.

    python -m scripts.seed                      # uses data/okinawa_venues_seed.csv
    python -m scripts.seed --venues path/to.csv
"""

import argparse
import asyncio
import csv
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal, engine
from app.models import Sport, Venue
from app.repositories.game_repository import GameRepository

DEFAULT_VENUES_CSV = Path(__file__).resolve().parent.parent / "data" / "okinawa_venues_seed.csv"

# code, display name (ja), default capacity, minimum players, featured.
# Featured sports are the buttons on the game form; the rest are found by search.
SPORTS: list[tuple[str, str, int, int, bool]] = [
    ("soccer", "サッカー", 22, 14, True),
    ("futsal", "フットサル", 10, 8, True),
    ("basketball", "バスケットボール", 10, 6, True),
    ("volleyball", "バレーボール", 12, 8, True),
    ("badminton", "バドミントン", 4, 2, True),
    ("tennis", "テニス", 4, 2, True),
    # No set sport: the players meet and decide what to play (app/domain/sports.py).
    ("free", "フリースポーツ", 10, 2, True),
    ("table_tennis", "卓球", 4, 2, False),
    ("baseball", "野球", 18, 12, False),
    ("softball", "ソフトボール", 18, 12, False),
    ("basketball_3x3", "3x3バスケ", 6, 6, False),
    ("beach_volleyball", "ビーチバレー", 4, 4, False),
    ("beach_soccer", "ビーチサッカー", 10, 8, False),
    ("soft_tennis", "ソフトテニス", 4, 2, False),
    ("pickleball", "ピックルボール", 4, 2, False),
    ("squash", "スカッシュ", 2, 2, False),
    ("handball", "ハンドボール", 14, 10, False),
    ("rugby", "ラグビー", 30, 14, False),
    ("lacrosse", "ラクロス", 20, 12, False),
    ("ultimate", "アルティメット", 14, 10, False),
    ("dodgeball", "ドッジボール", 16, 10, False),
    ("golf", "ゴルフ", 4, 2, False),
    ("bowling", "ボウリング", 6, 2, False),
    ("running", "ランニング", 10, 2, False),
    ("cycling", "サイクリング", 10, 2, False),
    ("hiking", "ハイキング", 10, 2, False),
    ("swimming", "水泳", 6, 2, False),
    ("surfing", "サーフィン", 6, 2, False),
    ("bouldering", "ボルダリング", 6, 2, False),
    ("yoga", "ヨガ", 10, 2, False),
    ("american_football", "アメフト", 22, 10, False),
    ("sup", "SUP(サップ)", 8, 2, False),
    ("kayak", "カヤック", 8, 2, False),
    ("diving", "ダイビング", 6, 2, False),
    ("fitness", "フィットネス", 10, 2, False),
    ("boxing", "ボクシング", 6, 2, False),
    ("karate", "空手", 10, 2, False),
    ("dance", "ダンス", 10, 2, False),
    ("skateboard", "スケートボード", 8, 2, False),
    # Any other sport; the host names it on the game (app/domain/sports.py).
    ("other", "その他", 10, 2, False),
]

# Municipality values sometimes carry an annotation such as "国頭村(名称から推定)".
_ANNOTATION = re.compile(r"[(（](.+?)[)）]\s*$")


def parse_venue_row(row: dict[str, str]) -> dict[str, Any]:
    raw_area = (row.get("municipality") or "").strip()
    notes = [(row.get("notes") or "").strip()]
    area: str | None = raw_area or None
    if raw_area and (match := _ANNOTATION.search(raw_area)):
        area = raw_area[: match.start()].strip() or None
        notes.insert(0, f"市町村: {match.group(1)}")

    def coord(key: str) -> Decimal | None:
        value = (row.get(key) or "").strip()
        return Decimal(value) if value else None

    sports = [s.strip() for s in (row.get("sports") or "").split("|") if s.strip()]
    return {
        "name": row["name"].strip(),
        "area": area,
        "venue_type": (row.get("venue_type") or "").strip() or None,
        "lat": coord("lat"),
        "lng": coord("lng"),
        "sports": sports,
        "source": (row.get("source_url") or "").strip() or None,
        "notes": " / ".join(n for n in notes if n) or None,
        # Seed data comes from public listings and has not been checked on site.
        "verified": False,
    }


def load_venues(csv_path: Path) -> list[dict[str, Any]]:
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        return [parse_venue_row(row) for row in csv.DictReader(f) if row.get("name")]


async def upsert_sports(session: AsyncSession) -> int:
    rows = [
        {"code": c, "name": n, "default_capacity": cap, "min_players": mn, "featured": f}
        for c, n, cap, mn, f in SPORTS
    ]
    stmt = insert(Sport).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Sport.code],
        set_={
            "name": stmt.excluded.name,
            "default_capacity": stmt.excluded.default_capacity,
            "min_players": stmt.excluded.min_players,
            "featured": stmt.excluded.featured,
        },
    )
    await session.execute(stmt)
    return len(rows)


async def upsert_venues(session: AsyncSession, venues: list[dict[str, Any]]) -> int:
    known_sports = {code for code, *_ in SPORTS}
    for venue in venues:
        unknown = set(venue["sports"]) - known_sports
        if unknown:
            raise ValueError(f"{venue['name']}: unknown sport code(s) {sorted(unknown)}")

    stmt = insert(Venue).values(venues)
    updatable = ["area", "venue_type", "lat", "lng", "sports", "source", "notes"]
    stmt = stmt.on_conflict_do_update(
        index_elements=[Venue.name],
        set_={col: stmt.excluded[col] for col in updatable},
    )
    await session.execute(stmt)
    return len(venues)


async def seed(csv_path: Path = DEFAULT_VENUES_CSV) -> tuple[int, int]:
    venues = load_venues(csv_path)
    async with SessionLocal() as session, session.begin():
        sports_count = await upsert_sports(session)
        venue_count = await upsert_venues(session, venues)
        # Games at a venue whose coordinates changed are measured from the new point.
        await GameRepository(session).refresh_venue_points()
    return sports_count, venue_count


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--venues", type=Path, default=DEFAULT_VENUES_CSV)
    args = parser.parse_args()
    try:
        sports_count, venue_count = await seed(args.venues)
    finally:
        await engine.dispose()
    print(f"Seeded {sports_count} sports and {venue_count} venues from {args.venues.name}")


if __name__ == "__main__":
    asyncio.run(main())
