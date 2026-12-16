"""The signed-in player's own games: upcoming and past, with their status in each."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app.core.database import SessionLocal
from app.domain.enums import GameStatus
from app.models import Game
from tests.conftest import bearer
from tests.test_games import okinawa_time
from tests.test_participations import create_game, joined_ok, leave

MY_GAMES = "/api/v1/users/me/games"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


def on_day(days_ahead: int) -> dict:
    """Start and end on another day, so a player's games never overlap."""
    start = okinawa_time(days_ahead, 19)
    return {"starts_at": start.isoformat(), "ends_at": (start + timedelta(hours=2)).isoformat()}


async def my_games(client, player: dict, when: str = "upcoming") -> list[dict]:
    response = await client.get(
        MY_GAMES, params={"when": when}, headers=bearer(player["access_token"])
    )
    assert response.status_code == 200, response.text
    return response.json()


async def test_requires_sign_in(client):
    assert (await client.get(MY_GAMES)).status_code == 401


async def test_lists_hosted_joined_and_waiting_games_soonest_first(client, host, signup):
    player, other = await signup(nickname="プレイヤー"), await signup(nickname="別の人")
    later = await create_game(client, host, title="後の試合", **on_day(9))
    sooner = await create_game(client, host, title="先の試合", **on_day(2))
    full = await create_game(client, other, title="満員の試合", capacity=2, **on_day(5))
    await joined_ok(client, sooner, player)
    await joined_ok(client, later, player)
    await joined_ok(client, full, await signup(nickname="先着"))
    await joined_ok(client, full, player)

    games = await my_games(client, player)
    assert [g["game"]["title"] for g in games] == ["先の試合", "満員の試合", "後の試合"]
    by_title = {g["game"]["title"]: g for g in games}
    assert by_title["先の試合"]["status"] == "JOINED"
    assert by_title["先の試合"]["is_host"] is False
    assert by_title["満員の試合"]["status"] == "WAITLISTED"
    assert by_title["満員の試合"]["waitlist_position"] == 1
    assert by_title["満員の試合"]["offer_expires_at"] is None

    hosted = await my_games(client, host)
    assert {g["game"]["title"] for g in hosted} == {"先の試合", "後の試合"}
    assert all(g["is_host"] for g in hosted)


async def test_left_and_cancelled_games_drop_out(client, host, signup):
    player = await signup(nickname="プレイヤー")
    left = await create_game(client, host, title="抜けた試合", **on_day(3))
    cancelled = await create_game(client, host, title="中止の試合", **on_day(4))
    await joined_ok(client, left, player)
    await joined_ok(client, cancelled, player)
    assert (await leave(client, left, player)).status_code == 204
    async with SessionLocal() as session:
        await session.execute(
            update(Game).where(Game.id == cancelled["id"]).values(status=GameStatus.CANCELLED)
        )
        await session.commit()

    assert await my_games(client, player) == []
    assert [g["game"]["title"] for g in await my_games(client, host)] == ["抜けた試合"]


async def test_past_games_are_the_ones_played_latest_first(client, host, signup):
    player = await signup(nickname="プレイヤー")
    first = await create_game(client, host, title="一つ前", **on_day(3))
    second = await create_game(client, host, title="二つ前", **on_day(4))
    for game in (first, second):
        await joined_ok(client, game, player)
    now = datetime.now(UTC)
    async with SessionLocal() as session:
        for game, days_ago in ((first, 1), (second, 2)):
            await session.execute(
                update(Game)
                .where(Game.id == game["id"])
                .values(
                    starts_at=now - timedelta(days=days_ago, hours=2),
                    ends_at=now - timedelta(days=days_ago),
                )
            )
        await session.commit()

    assert await my_games(client, player) == []
    past = await my_games(client, player, "past")
    assert [g["game"]["title"] for g in past] == ["一つ前", "二つ前"]
    assert past[0]["checked_in"] is False


async def test_hosted_approval_games_show_requests_waiting_for_an_answer(client, host, signup):
    game = await create_game(client, host, join_policy="APPROVAL", **on_day(3))
    other = await create_game(
        client, host, title="承認待ちなし", join_policy="APPROVAL", **on_day(4)
    )
    first, second = await signup(), await signup()
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)

    counts = {g["game"]["id"]: g["pending_count"] for g in await my_games(client, host)}
    assert (counts[game["id"]], counts[other["id"]]) == (2, 0)
    # A player's own request is not something for them to answer.
    (mine,) = await my_games(client, first)
    assert (mine["status"], mine["pending_count"]) == ("PENDING", 0)
