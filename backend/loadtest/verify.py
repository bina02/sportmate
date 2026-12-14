"""Check what a load-test run left in the database.

    python -m loadtest.verify            # exits 1 if any rule below is broken

For every game in the plan:

- overbooked: joined players beyond the capacity (the rule the run is about)
- counter drift: `current_count` differs from joined players plus held seats
- stranded: a seat is free while a single player is on the waitlist
- duplicate waitlist numbers
"""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import func, select

from app.core.database import SessionLocal, engine
from app.domain.enums import ParticipationStatus, SeatOfferStatus
from app.models import Game, Participation, SeatOffer
from loadtest.prepare import DEFAULT_PLAN


async def verify(plan: dict) -> dict:
    game_ids = plan["game_ids"]
    async with SessionLocal() as session:
        games = (
            await session.execute(
                select(Game.id, Game.capacity, Game.current_count).where(Game.id.in_(game_ids))
            )
        ).all()
        by_status = {
            (game_id, status): n
            for game_id, status, n in (
                await session.execute(
                    select(Participation.game_id, Participation.status, func.count())
                    .where(Participation.game_id.in_(game_ids))
                    .group_by(Participation.game_id, Participation.status)
                )
            ).all()
        }
        held = dict(
            (
                await session.execute(
                    select(Participation.game_id, func.count())
                    .join(SeatOffer, SeatOffer.participation_id == Participation.id)
                    .where(
                        Participation.game_id.in_(game_ids),
                        SeatOffer.status == SeatOfferStatus.OFFERED,
                    )
                    .group_by(Participation.game_id)
                )
            ).all()
        )
        duplicate_numbers = await session.scalar(
            select(func.count() - func.count(Participation.waitlist_no.distinct())).where(
                Participation.game_id.in_(game_ids),
                Participation.status == ParticipationStatus.WAITLISTED,
            )
        )
    await engine.dispose()

    report = {
        "games": len(games),
        "seats": sum(g.capacity for g in games),
        "joined": 0,
        "waitlisted": 0,
        "overbooked_games": 0,
        "overbooked_seats": 0,
        "counter_drift_games": 0,
        "stranded_games": 0,
        "duplicate_waitlist_numbers": duplicate_numbers,
    }
    for game in games:
        joined = by_status.get((game.id, ParticipationStatus.JOINED), 0)
        waiting = by_status.get((game.id, ParticipationStatus.WAITLISTED), 0)
        holding = held.get(game.id, 0)
        report["joined"] += joined
        report["waitlisted"] += waiting
        if joined > game.capacity:
            report["overbooked_games"] += 1
            report["overbooked_seats"] += joined - game.capacity
        if game.current_count != joined + holding:
            report["counter_drift_games"] += 1
        if joined + holding < game.capacity and waiting - holding > 0:
            report["stranded_games"] += 1
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    parser.add_argument("--out", type=Path, help="also write the report as JSON")
    args = parser.parse_args()
    report = asyncio.run(verify(json.loads(args.plan.read_text())))
    for key, value in report.items():
        print(f"{key:28} {value}")
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    broken = [
        key
        for key in (
            "overbooked_seats",
            "counter_drift_games",
            "stranded_games",
            "duplicate_waitlist_numbers",
        )
        if report[key]
    ]
    if broken:
        sys.exit(f"FAILED: {', '.join(broken)}")
    print("OK: no game has more players than seats")


if __name__ == "__main__":
    main()
