"""The signed-in player's own games: upcoming and past, with their status in each."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import update

from app.api.deps import get_attendance_service
from app.core.database import SessionLocal
from app.domain.attendance import month_record, week_start
from app.domain.enums import Attendance, GameStatus
from app.domain.time import OKINAWA_TZ
from app.models import Game, Participation, User
from tests.conftest import bearer
from tests.test_games import okinawa_time
from tests.test_participations import create_game, joined_ok, leave
from tests.test_social import uid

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


async def test_month_record_counts_attended_games_on_the_okinawa_calendar(client, host, signup):
    player = await signup()
    fresh = await client.get(f"{MY_GAMES}/record", headers=bearer(player["access_token"]))
    assert fresh.status_code == 200, fresh.text
    assert fresh.json() == {
        "month": fresh.json()["month"],
        "this_month": 0,
        "last_month": 0,
        "streak_weeks": 0,
        "recent_weeks": [False] * 7,
    }

    # Wednesday 16 December 2026; its week began on Monday the 14th.
    now = datetime(2026, 12, 16, 12, tzinfo=OKINAWA_TZ)
    played = {
        datetime(2026, 12, 15, 19): Attendance.ATTENDED,
        datetime(2026, 12, 8, 19): Attendance.ATTENDED,
        # 00:30 on 1 December in Okinawa is still 30 November in UTC.
        datetime(2026, 12, 1, 0, 30): Attendance.ATTENDED,
        datetime(2026, 11, 24, 19): Attendance.NO_SHOW,  # breaks the streak
        datetime(2026, 11, 20, 19): Attendance.ATTENDED,
    }
    for i, (start, attendance) in enumerate(played.items()):
        game = await create_game(client, host, **on_day(20 + i))
        await joined_ok(client, game, player)
        starts_at = start.replace(tzinfo=OKINAWA_TZ)
        async with SessionLocal() as session:
            await session.execute(
                update(Game)
                .where(Game.id == game["id"])
                .values(starts_at=starts_at, ends_at=starts_at + timedelta(hours=2))
            )
            await session.execute(
                update(Participation)
                .where(Participation.game_id == game["id"], Participation.user_id == uid(player))
                .values(attendance=attendance)
            )
            await session.commit()

    async with SessionLocal() as session:
        service = get_attendance_service(session)
        user = await session.get(User, uid(player))
        record = await service.month_record(user, now)
    assert (record.month, record.this_month, record.last_month) == (12, 3, 1)
    assert record.streak_weeks == 3
    # Weeks of 11/2, 11/9, 11/16, 11/23, 11/30, 12/7, 12/14.
    assert record.recent_weeks == [False, False, True, False, True, True, True]


def test_a_week_not_yet_played_does_not_break_the_streak():
    played = [date(2026, 12, 7), date(2026, 11, 30), date(2026, 11, 16)]
    record = month_record(date(2026, 12, 16), 1, 0, played)
    assert record.streak_weeks == 2
    assert record.recent_weeks[-3:] == [True, True, False]
    assert week_start(date(2026, 12, 20)) == date(2026, 12, 14)  # a Sunday


async def test_recommendations_can_leave_out_the_players_own_games(client, host, signup):
    # Days 60-62 are used by this test only.
    window = {
        "date_from": okinawa_time(60, 0).date().isoformat(),
        "date_to": okinawa_time(62, 0).date().isoformat(),
        "limit": 100,
    }
    player = await signup(nickname="田中")
    joined = await create_game(client, host, **on_day(60))
    pending = await create_game(client, host, join_policy="APPROVAL", **on_day(61))
    other = await create_game(client, host, **on_day(62))
    await joined_ok(client, joined, player)
    await joined_ok(client, pending, player)
    ours = {joined["id"], pending["id"], other["id"]}

    async def ids(viewer: dict | None, **params: object) -> list[int]:
        headers = bearer(viewer["access_token"]) if viewer else {}
        response = await client.get("/api/v1/games", params=window | params, headers=headers)
        assert response.status_code == 200, response.text
        return [g["id"] for g in response.json() if g["id"] in ours]

    assert sorted(await ids(player)) == sorted(ours)
    # Not the ones they are in or have asked to join, and not the ones they host.
    assert await ids(player, exclude_mine=True) == [other["id"]]
    assert await ids(host, exclude_mine=True) == []
    # Signed out there is nobody to leave games out for.
    assert sorted(await ids(None, exclude_mine=True)) == sorted(ours)

    # Leaving puts the game back among the ones to pick from.
    await leave(client, joined, player)
    assert await ids(player, exclude_mine=True) == [joined["id"], other["id"]]


async def test_overlapping_games_are_reported_for_a_slot(client, host, signup):
    """What the form for posting a game asks on the step where the time is entered."""
    player = await signup(nickname="田中")
    game = await create_game(client, host, title="夜のフットサル", **on_day(63))
    await joined_ok(client, game, player)
    start = okinawa_time(63, 19)

    async def overlapping(viewer: dict, starts: datetime, hours: float):
        return await client.get(
            f"{MY_GAMES}/overlapping",
            params={
                "starts_at": starts.isoformat(),
                "ends_at": (starts + timedelta(hours=hours)).isoformat(),
            },
            headers=bearer(viewer["access_token"]),
        )

    response = await overlapping(player, start + timedelta(hours=1), 2)
    assert response.status_code == 200, response.text
    assert [(g["id"], g["title"]) for g in response.json()] == [(game["id"], "夜のフットサル")]
    assert [g["id"] for g in (await overlapping(host, start - timedelta(hours=1), 2)).json()] == [
        game["id"]
    ]
    # Back to back is not an overlap, and other people's games are not the viewer's.
    assert (await overlapping(player, start + timedelta(hours=2), 2)).json() == []
    assert (await overlapping(await signup(), start, 2)).json() == []
    assert (await overlapping(player, start, 0)).status_code == 422
    assert (await client.get(f"{MY_GAMES}/overlapping")).status_code == 401

    # A game the player has left no longer blocks the slot.
    await leave(client, game, player)
    assert (await overlapping(player, start, 2)).json() == []
