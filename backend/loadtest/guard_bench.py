"""Time the seat reservation step on its own, one strategy after another.

    python -m loadtest.guard_bench --requests 2000 --concurrency 50

A full join request spends most of its time elsewhere (authentication, schedule
check, inserting the participation), which hides how the strategies differ. Here each
"request" is only a transaction around `CapacityGuard.try_reserve` for one seat of the
same 22-seat game, so what is measured is the contention on that game.
"""

import argparse
import asyncio
import json
import statistics
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.domain.enums import BookingStatus, GameLevel
from app.models import Game, Sport, User
from app.repositories.capacity_guard import build_capacity_guard
from scripts.seed import upsert_sports

STRATEGIES = ["naive", "pessimistic_lock", "conditional_update", "redis_counter"]
CAPACITY = 22


async def new_game(sessions: async_sessionmaker) -> int:
    async with sessions() as session:
        await upsert_sports(session)
        host = User(
            email=f"bench-{uuid4().hex[:10]}@example.com",
            password_hash="!",
            nickname="bench",
            birth_date=date(2000, 4, 1),
        )
        session.add(host)
        await session.flush()
        starts_at = datetime.now(UTC) + timedelta(days=7)
        game = Game(
            host_id=host.id,
            sport_id=await session.scalar(select(Sport.id).where(Sport.code == "soccer")),
            title="guard bench",
            location_lat=26.316,
            location_lng=127.757,
            point_lat=26.316,
            point_lng=127.757,
            starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=2),
            capacity=CAPACITY,
            current_count=1,
            skill_level=GameLevel.BEGINNER,
            booking_status=BookingStatus.BOOKED,
        )
        session.add(game)
        await session.commit()
        return game.id


async def bench(strategy: str, requests: int, concurrency: int) -> dict:
    settings = get_settings()
    engine = create_async_engine(settings.database_url, pool_size=concurrency, max_overflow=0)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    game_id = await new_game(sessions)
    todo = iter(range(requests))
    latencies: list[float] = []
    granted = 0

    async def client() -> None:
        nonlocal granted
        for _ in todo:
            started = time.perf_counter()
            async with sessions() as session:
                took = await build_capacity_guard(strategy, session, redis).try_reserve(game_id, 1)
                await session.commit()
            latencies.append((time.perf_counter() - started) * 1000)
            granted += took

    async def connect() -> None:
        async with sessions() as session:
            await session.execute(select(1))
            await asyncio.sleep(0.2)

    # Open every pooled connection first, so connecting is not part of the timing.
    await asyncio.gather(*(connect() for _ in range(concurrency)))

    started = time.perf_counter()
    await asyncio.gather(*(client() for _ in range(concurrency)))
    elapsed = time.perf_counter() - started
    await redis.aclose()
    await engine.dispose()

    cuts = statistics.quantiles(latencies, n=100)
    return {
        "strategy": strategy,
        "requests": requests,
        "concurrency": concurrency,
        "per_second": round(requests / elapsed),
        "p50_ms": round(cuts[49], 1),
        "p95_ms": round(cuts[94], 1),
        "p99_ms": round(cuts[98], 1),
        "seats_free": CAPACITY - 1,
        "seats_granted": granted,
    }


async def run(requests: int, concurrency: int, rounds: int) -> list[dict]:
    results = []
    for strategy in STRATEGIES:
        # The median round, so one slow run does not decide the comparison.
        runs = [await bench(strategy, requests, concurrency) for _ in range(rounds)]
        runs.sort(key=lambda r: r["per_second"])
        result = runs[len(runs) // 2]
        result["seats_granted"] = max(r["seats_granted"] for r in runs)
        results.append(result)
        print(result)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--requests", type=int, default=2000)
    parser.add_argument("--concurrency", type=int, default=50)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    results = asyncio.run(run(args.requests, args.concurrency, args.rounds))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()
