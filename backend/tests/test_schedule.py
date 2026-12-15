"""One game at a time per player: overlapping games cannot be joined or hosted."""

import asyncio
from datetime import timedelta

import pytest

from app.core.config import get_settings
from tests.conftest import bearer
from tests.test_games import GAMES, game_body, okinawa_time
from tests.test_participations import (
    PARK,
    answer,
    befriend,
    create_game,
    join,
    joined_ok,
    leave,
    roster,
)

CONFLICT = "Schedule conflict: {}"


def slot(hour: int, minute: int = 0, *, hours: float = 2, days_ahead: int = 7) -> dict:
    starts = okinawa_time(days_ahead, hour, minute)
    return {
        "starts_at": starts.isoformat(),
        "ends_at": (starts + timedelta(hours=hours)).isoformat(),
    }


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


@pytest.fixture
async def other_host(signup, sports) -> dict:
    return await signup(nickname="ホスト2")


@pytest.fixture
def players(signup):
    async def _players(n: int) -> list[dict]:
        return [await signup(nickname=f"プレイヤー{i}") for i in range(n)]

    return _players


def uid(account: dict) -> int:
    return account["user"]["id"]


@pytest.mark.parametrize(
    "second",
    [
        pytest.param(slot(19), id="same time"),
        pytest.param(slot(20, 30), id="starts before the first ends"),
        pytest.param(slot(18), id="ends after the first starts"),
        pytest.param(slot(19, 30, hours=1), id="inside the first"),
        pytest.param(slot(17, hours=6), id="around the first"),
    ],
)
async def test_overlapping_game_is_refused(client, host, other_host, players, second):
    first = await create_game(client, host, **slot(19))
    other = await create_game(client, other_host, **second)
    (player,) = await players(1)
    await joined_ok(client, first, player)

    response = await join(client, other, player)
    assert response.status_code == 409
    assert response.json()["detail"] == CONFLICT.format(uid(player))
    assert (await roster(client, other, player))["me"] is None


async def test_back_to_back_and_other_days_are_fine(client, host, other_host, players):
    first = await create_game(client, host, **slot(19))
    before = await create_game(client, other_host, **slot(17))
    (player,) = await players(1)
    await joined_ok(client, first, player)

    await joined_ok(client, before, player)  # 17:00-19:00, then 19:00-21:00
    third_host = (await players(1))[0]
    next_day = await create_game(client, third_host, **slot(19, days_ahead=8))
    await joined_ok(client, next_day, player)


async def test_waiting_and_pending_also_hold_the_time(client, host, other_host, players):
    full = await create_game(client, host, capacity=2, **slot(19))
    approval = await create_game(client, other_host, join_policy="APPROVAL", **slot(10))
    target = await create_game(client, (await players(1))[0], **slot(10))
    filler, waiting, pending = await players(3)
    await joined_ok(client, full, filler)
    (entry,) = await joined_ok(client, full, waiting)
    assert entry["status"] == "WAITLISTED"
    (request,) = await joined_ok(client, approval, pending)
    assert request["status"] == "PENDING"

    evening = await create_game(client, (await players(1))[0], **slot(20))
    assert (await join(client, evening, waiting)).status_code == 409
    assert (await join(client, target, pending)).status_code == 409


async def test_time_is_free_again_after_leaving_rejection_or_cancellation(
    client, host, other_host, players
):
    first = await create_game(client, host, **slot(19))
    approval = await create_game(client, other_host, join_policy="APPROVAL", **slot(10))
    left, rejected = await players(2)
    evening = await create_game(client, (await players(1))[0], **slot(20))
    morning = await create_game(client, (await players(1))[0], **slot(11))

    await joined_ok(client, first, left)
    assert (await leave(client, first, left)).status_code == 204
    await joined_ok(client, evening, left)

    (request,) = await joined_ok(client, approval, rejected)
    assert (await answer(client, approval, other_host, request["id"], "reject")).status_code == 204
    await joined_ok(client, morning, rejected)


async def test_host_cannot_double_book_themselves(client, host, other_host, players):
    await create_game(client, host, **slot(19))

    second = await client.post(
        GAMES, headers=bearer(host["access_token"]), json=game_body(location=PARK, **slot(20))
    )
    assert second.status_code == 409
    assert second.json()["detail"] == "You already have a game at this time"

    other = await create_game(client, other_host, **slot(20))
    assert (await join(client, other, host)).status_code == 409

    # A player with a seat elsewhere cannot post a game on top of it either.
    (player,) = await players(1)
    await joined_ok(client, other, player)
    posted = await client.post(
        GAMES, headers=bearer(player["access_token"]), json=game_body(location=PARK, **slot(21))
    )
    assert posted.status_code == 409


async def test_group_is_refused_and_names_the_busy_friends(client, host, other_host, players):
    game = await create_game(client, host, **slot(19))
    other = await create_game(client, other_host, **slot(20))
    leader, free, busy = await players(3)
    await befriend(leader, free, busy)
    await joined_ok(client, other, busy)

    response = await join(client, game, leader, [free, busy])
    assert response.status_code == 409
    assert response.json()["detail"] == CONFLICT.format(uid(busy))
    assert len((await roster(client, game))["joined"]) == 1  # nobody was added

    # Applying again without the busy friend goes through.
    entries = await joined_ok(client, game, leader, [free])
    assert [e["status"] for e in entries] == ["JOINED", "JOINED"]


async def test_two_overlapping_games_at_once_only_one_succeeds(
    client, host, other_host, players, monkeypatch
):
    # Ten applications in a row from one player, five of which may go to the same
    # game: past the per-player limits (docs/abuse.md), which this test is not about.
    monkeypatch.setattr(get_settings(), "join_limit_per_hour", 0)
    monkeypatch.setattr(get_settings(), "join_limit_per_game_per_day", 0)
    first = await create_game(client, host, **slot(19))
    second = await create_game(client, other_host, **slot(20))
    (player,) = await players(1)

    for _ in range(5):
        responses = await asyncio.gather(join(client, first, player), join(client, second, player))
        assert sorted(r.status_code for r in responses) == [201, 409]
        winner = first if responses[0].status_code == 201 else second
        assert (await leave(client, winner, player)).status_code == 204


async def test_friend_cannot_be_added_to_two_games_at_once(client, host, other_host, players):
    first = await create_game(client, host, **slot(19))
    second = await create_game(client, other_host, **slot(20))
    a, b, shared = await players(3)
    await befriend(a, shared)
    await befriend(b, shared)

    responses = await asyncio.gather(
        join(client, first, a, [shared]), join(client, second, b, [shared])
    )
    assert sorted(r.status_code for r in responses) == [201, 409]
