"""Create the players and games for one load-test run and write the plan file.

    python -m loadtest.prepare --users 1000 --games 10

Players are inserted directly (no sign-up, no password) and get an access token each,
so the run measures joining and nothing else. Every game is a 22-seat soccer game with
the host already in it; the games are spaced apart so that one player can apply for
all of them without a schedule conflict.

Use a database you can throw away: the rows are not cleaned up.
"""

import argparse
import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import insert, select

from app.core.database import SessionLocal, engine
from app.core.security import create_access_token
from app.domain.enums import BookingStatus, GameLevel, ParticipationStatus
from app.models import Game, Participation, Sport, User
from scripts.seed import upsert_sports

DEFAULT_PLAN = Path(__file__).resolve().parent / "results" / "plan.json"
CAPACITY = 22


async def prepare(users: int, games: int, plan_path: Path) -> dict:
    run = uuid4().hex[:8]
    async with SessionLocal() as session:
        await upsert_sports(session)
        soccer_id = await session.scalar(select(Sport.id).where(Sport.code == "soccer"))

        def account(name: str) -> dict:
            return {
                "email": f"load-{run}-{name}@example.com",
                # Not a valid hash: these accounts cannot log in, they only hold tokens.
                "password_hash": "!",
                "nickname": name,
                "birth_date": date(2000, 4, 1),
            }

        accounts = [account("host"), *(account(f"p{i}") for i in range(users))]
        ids = list((await session.scalars(insert(User).returning(User.id), accounts)).all())
        host_id, player_ids = min(ids), sorted(ids)[1:]

        first_start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) + timedelta(
            days=7
        )
        game_ids = []
        for n in range(games):
            starts_at = first_start + timedelta(hours=3 * n)
            game = Game(
                host_id=host_id,
                sport_id=soccer_id,
                title=f"load test {run} #{n + 1}",
                location_lat=26.316,
                location_lng=127.757,
                point_lat=26.316,
                point_lng=127.757,
                area="北谷町",
                starts_at=starts_at,
                ends_at=starts_at + timedelta(hours=2),
                capacity=CAPACITY,
                min_players=14,
                current_count=1,
                skill_level=GameLevel.BEGINNER,
                booking_status=BookingStatus.BOOKED,
            )
            session.add(game)
            await session.flush()
            session.add(
                Participation(game_id=game.id, user_id=host_id, status=ParticipationStatus.JOINED)
            )
            game_ids.append(game.id)
        await session.commit()
    await engine.dispose()

    plan = {
        "run": run,
        "capacity": CAPACITY,
        "game_ids": game_ids,
        "tokens": [create_access_token(user_id)[0] for user_id in player_ids],
    }
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(plan))
    return plan


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--users", type=int, default=1000)
    parser.add_argument("--games", type=int, default=10)
    parser.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    args = parser.parse_args()
    plan = asyncio.run(prepare(args.users, args.games, args.plan))
    print(f"run {plan['run']}: {args.users} players, games {plan['game_ids']} -> {args.plan}")


if __name__ == "__main__":
    main()
