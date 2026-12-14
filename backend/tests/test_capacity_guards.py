"""Every seat-reservation strategy against the same races.

The `naive` strategy is the baseline: the first test shows it giving the last seat to
two requests. The other three must pass everything here.
"""

import asyncio
from collections import Counter

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.core.redis import redis_client
from app.domain.enums import ParticipationStatus
from app.models import Game, Participation
from app.repositories.capacity_guard import RedisCounterGuard, build_capacity_guard
from tests.test_participations import (
    answer,
    befriend,
    create_game,
    game_state,
    join,
    leave,
    roster,
)

SAFE_STRATEGIES = ["pessimistic_lock", "conditional_update", "redis_counter"]


@pytest.fixture
def use_guard(monkeypatch):
    def _use(strategy: str) -> None:
        monkeypatch.setattr(get_settings(), "capacity_guard", strategy)

    return _use


@pytest.fixture(params=SAFE_STRATEGIES)
def safe_guard(request, use_guard) -> str:
    use_guard(request.param)
    return request.param


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


@pytest.fixture
def crowd(signup):
    async def _crowd(n: int) -> list[dict]:
        return list(await asyncio.gather(*(signup(nickname=f"プレイヤー{i}") for i in range(n))))

    return _crowd


async def seats_in_db(game: dict) -> tuple[int, int, int]:
    """(`current_count`, joined rows, capacity) as stored, bypassing the API."""
    async with SessionLocal() as session:
        count, capacity = (
            await session.execute(
                select(Game.current_count, Game.capacity).where(Game.id == game["id"])
            )
        ).one()
        joined = await session.scalar(
            select(func.count())
            .select_from(Participation)
            .where(
                Participation.game_id == game["id"],
                Participation.status == ParticipationStatus.JOINED,
            )
        )
    return count, joined, capacity


async def last_seat_race(strategy: str, game_id: int) -> list[bool]:
    """Two transactions ask for the last seat; the second starts before the first commits."""
    async with SessionLocal() as first, SessionLocal() as second:
        took_first = await build_capacity_guard(strategy, first, redis_client).try_reserve(
            game_id, 1
        )
        racing = asyncio.create_task(
            build_capacity_guard(strategy, second, redis_client).try_reserve(game_id, 1)
        )
        # Long enough for the second request to read the row, or to queue behind the
        # first one's lock.
        await asyncio.sleep(0.2)
        await first.commit()
        took_second = await racing
        await second.commit()
    return [took_first, took_second]


async def test_naive_guard_gives_the_last_seat_twice(client, host):
    game = await create_game(client, host, capacity=2)

    assert await last_seat_race("naive", game["id"]) == [True, True]
    # Both requests were told they got in, yet the counter looks fine: a lost update.
    count, _, capacity = await seats_in_db(game)
    assert (count, capacity) == (2, 2)


@pytest.mark.parametrize("strategy", SAFE_STRATEGIES)
async def test_last_seat_goes_to_one_request(client, host, strategy):
    game = await create_game(client, host, capacity=2)

    assert await last_seat_race(strategy, game["id"]) == [True, False]
    count, _, _ = await seats_in_db(game)
    assert count == 2


async def test_rush_fills_the_game_exactly(client, host, crowd, safe_guard):
    capacity, applicants = 6, 40
    game = await create_game(client, host, capacity=capacity)
    players = await crowd(applicants)

    responses = await asyncio.gather(*(join(client, game, p) for p in players))

    assert [r.status_code for r in responses] == [201] * applicants, safe_guard
    statuses = Counter(r.json()[0]["status"] for r in responses)
    assert statuses == {"JOINED": capacity - 1, "WAITLISTED": applicants - (capacity - 1)}
    assert await seats_in_db(game) == (capacity, capacity, capacity)
    assert await game_state(client, game) == (capacity, "CONFIRMED")
    # Everyone who did not get in has a place in line of their own.
    waitlist = (await roster(client, game, host))["waitlist"]
    assert sorted(p["waitlist_position"] for p in waitlist) == list(
        range(1, applicants - (capacity - 1) + 1)
    )


async def test_groups_rushing_are_seated_whole_or_not_at_all(client, host, crowd, safe_guard):
    capacity = 8  # 7 seats left for five groups of three: two fit, one seat stays free
    game = await create_game(client, host, capacity=capacity)
    players = await crowd(15)
    groups = [players[i : i + 3] for i in range(0, 15, 3)]
    for leader, *friends in groups:
        await befriend(leader, *friends)

    responses = await asyncio.gather(
        *(join(client, game, leader, friends) for leader, *friends in groups)
    )

    assert [r.status_code for r in responses] == [201] * 5
    outcomes = [{entry["status"] for entry in r.json()} for r in responses]
    assert all(len(outcome) == 1 for outcome in outcomes), "a group was split"
    assert Counter(next(iter(o)) for o in outcomes) == {"JOINED": 2, "WAITLISTED": 3}
    assert await seats_in_db(game) == (7, 7, capacity)


async def test_joins_and_cancellations_keep_the_count_true(client, host, crowd, safe_guard):
    capacity = 6
    game = await create_game(client, host, capacity=capacity)
    seated = await crowd(5)
    arriving = await crowd(20)
    for player in seated:
        assert (await join(client, game, player)).status_code == 201
    assert await game_state(client, game) == (capacity, "CONFIRMED")

    # Three players leave while twenty more apply.
    responses = await asyncio.gather(
        *(leave(client, game, p) for p in seated[:3]),
        *(join(client, game, p) for p in arriving),
    )

    assert sorted({r.status_code for r in responses}) == [201, 204]
    count, joined, _ = await seats_in_db(game)
    assert count == joined <= capacity
    status = (await game_state(client, game))[1]
    assert status == ("CONFIRMED" if count == capacity else "OPEN")


async def test_host_approving_from_two_devices_cannot_overbook(client, host, crowd, safe_guard):
    capacity = 3
    game = await create_game(client, host, capacity=capacity, join_policy="APPROVAL")
    players = await crowd(6)
    requests = [(await join(client, game, p)).json()[0] for p in players]
    assert {r["status"] for r in requests} == {"PENDING"}

    responses = await asyncio.gather(
        *(answer(client, game, host, r["id"], "approve") for r in requests)
    )

    # Two seats were left: two approvals go through, the rest are refused.
    assert Counter(r.status_code for r in responses) == {204: 2, 409: 4}
    assert await seats_in_db(game) == (capacity, capacity, capacity)


# --- Redis counter drift ------------------------------------------------------------


async def test_redis_counter_that_is_too_high_is_overruled_by_the_database(
    client, host, crowd, use_guard
):
    use_guard("redis_counter")
    game = await create_game(client, host, capacity=2)
    first, second = await crowd(2)
    await redis_client.set(RedisCounterGuard.key(game["id"]), 5)

    assert (await join(client, game, first)).json()[0]["status"] == "JOINED"
    # The counter still claims four seats, but the game is full.
    late = await join(client, game, second)

    assert late.json()[0]["status"] == "WAITLISTED"
    assert await seats_in_db(game) == (2, 2, 2)
    # The wrong counter was dropped; the next request reloads it from the database.
    assert await redis_client.get(RedisCounterGuard.key(game["id"])) is None


async def test_redis_counter_that_is_too_low_recovers_when_it_expires(
    client, host, crowd, use_guard
):
    use_guard("redis_counter")
    game = await create_game(client, host, capacity=3)
    first, second = await crowd(2)
    key = RedisCounterGuard.key(game["id"])
    # A request died after the Redis decrement: Redis says full, the database does not.
    await redis_client.set(key, 0, ex=RedisCounterGuard.COUNTER_TTL_SECONDS)

    assert (await join(client, game, first)).json()[0]["status"] == "WAITLISTED"
    assert 0 < await redis_client.ttl(key) <= RedisCounterGuard.COUNTER_TTL_SECONDS

    await redis_client.delete(key)  # what the expiry does
    assert (await join(client, game, second)).json()[0]["status"] == "JOINED"
    assert await seats_in_db(game) == (2, 2, 3)


async def test_redis_counter_follows_cancellations(client, host, crowd, use_guard):
    use_guard("redis_counter")
    game = await create_game(client, host, capacity=2)
    first, second = await crowd(2)
    key = RedisCounterGuard.key(game["id"])

    assert (await join(client, game, first)).json()[0]["status"] == "JOINED"
    assert await redis_client.get(key) == "0"
    assert (await leave(client, game, first)).status_code == 204
    assert await redis_client.get(key) == "1"
    assert (await join(client, game, second)).json()[0]["status"] == "JOINED"
    assert await seats_in_db(game) == (2, 2, 2)


# --- Settings -----------------------------------------------------------------------


def test_naive_guard_is_refused_outside_local_and_test():
    secret = "0123456789abcdef0123456789abcdef"
    with pytest.raises(ValidationError, match="naive"):
        Settings(app_env="production", jwt_secret=secret, capacity_guard="naive")
    assert Settings(app_env="test", capacity_guard="naive").capacity_guard == "naive"
