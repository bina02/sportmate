import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.enums import FriendshipStatus, GameStatus
from app.models import Friendship, Game
from tests.conftest import bearer
from tests.test_games import create_game as _create_game
from tests.test_games import okinawa_time

PARK = {"lat": 26.316, "lng": 127.757, "note": "北谷公園 北側コート", "area": "北谷町"}


async def create_game(client, host: dict, **overrides: object) -> dict:
    return await _create_game(client, host, location=PARK, **overrides)


def roster_url(game: dict) -> str:
    return f"/api/v1/games/{game['id']}/participations"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


@pytest.fixture
def players(signup):
    async def _players(n: int) -> list[dict]:
        return [await signup(nickname=f"プレイヤー{i}") for i in range(n)]

    return _players


async def join(client, game: dict, player: dict):
    return await client.post(roster_url(game), headers=bearer(player["access_token"]))


async def joined_ok(client, game: dict, player: dict) -> list[dict]:
    response = await join(client, game, player)
    assert response.status_code == 201, response.text
    return response.json()


async def leave(client, game: dict, player: dict):
    return await client.delete(f"{roster_url(game)}/me", headers=bearer(player["access_token"]))


async def roster(client, game: dict, viewer: dict | None = None) -> dict:
    headers = bearer(viewer["access_token"]) if viewer else {}
    response = await client.get(roster_url(game), headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def game_state(client, game: dict) -> tuple[int, str]:
    body = (await client.get(f"/api/v1/games/{game['id']}")).json()
    return body["current_count"], body["status"]


async def answer(client, game: dict, host: dict, participation_id: int, action: str):
    return await client.post(
        f"{roster_url(game)}/{participation_id}/{action}", headers=bearer(host["access_token"])
    )


async def befriend(a: dict, *others: dict) -> None:
    async with SessionLocal() as session:
        for other in others:
            session.add(
                Friendship(
                    user_id=other["user"]["id"],
                    friend_id=a["user"]["id"],
                    status=FriendshipStatus.ACCEPTED,
                )
            )
        await session.commit()


# --- Free games ---------------------------------------------------------------------


async def test_join_takes_a_seat(client, host, players):
    game = await create_game(client, host, capacity=4)
    (player,) = await players(1)

    (entry,) = await joined_ok(client, game, player)
    assert entry["status"] == "JOINED"
    assert entry["user"]["id"] == player["user"]["id"]
    assert entry["waitlist_position"] is None
    assert await game_state(client, game) == (2, "OPEN")

    seen_by_player = await roster(client, game, player)
    assert [p["user"]["nickname"] for p in seen_by_player["joined"]] == ["ホスト", "プレイヤー0"]
    assert seen_by_player["me"]["status"] == "JOINED"
    assert seen_by_player["pending"] is None  # host-only lists

    anonymous = await roster(client, game)
    assert anonymous["me"] is None
    assert len(anonymous["joined"]) == 2


async def test_each_application_is_for_one_seat(client, host, players):
    """Applying together with friends is gone: friends listed by an older app are ignored."""
    game = await create_game(client, host, capacity=6)
    player, friend = await players(2)
    await befriend(player, friend)

    response = await client.post(
        roster_url(game),
        headers=bearer(player["access_token"]),
        json={"companion_ids": [friend["user"]["id"]]},
    )
    assert response.status_code == 201, response.text
    assert [row["user"]["id"] for row in response.json()] == [player["user"]["id"]]
    assert await game_state(client, game) == (2, "OPEN")


async def test_join_requires_sign_in(client, host):
    game = await create_game(client, host)
    response = await client.post(roster_url(game), json={})
    assert response.status_code == 401


async def test_cannot_join_twice(client, host, players):
    game = await create_game(client, host)
    (player,) = await players(1)
    await joined_ok(client, game, player)

    again = await join(client, game, player)
    assert again.status_code == 409
    host_again = await join(client, game, host)  # the host already holds a seat
    assert host_again.status_code == 409
    assert await game_state(client, game) == (2, "OPEN")


async def test_full_game_confirms_and_then_waitlists(client, host, players):
    game = await create_game(client, host, capacity=2)
    first, second, third = await players(3)

    await joined_ok(client, game, first)
    assert await game_state(client, game) == (2, "CONFIRMED")

    (waiting,) = await joined_ok(client, game, second)
    assert (waiting["status"], waiting["waitlist_position"]) == ("WAITLISTED", 1)
    (waiting,) = await joined_ok(client, game, third)
    assert waiting["waitlist_position"] == 2
    assert await game_state(client, game) == (2, "CONFIRMED")

    # The first in line leaves, so the other moves up.
    assert (await leave(client, game, second)).status_code == 204
    view = await roster(client, game, third)
    assert view["me"]["waitlist_position"] == 1
    assert view["waitlist_count"] == 1


async def test_cancel_frees_the_seat_and_reopens(client, host, players):
    game = await create_game(client, host, capacity=2)
    player, waiting = await players(2)
    await joined_ok(client, game, player)
    await joined_ok(client, game, waiting)

    assert (await leave(client, game, player)).status_code == 204
    # The seat goes straight to the waiting player (tests/test_waitlist.py).
    assert (await roster(client, game, waiting))["me"]["status"] == "JOINED"
    assert await game_state(client, game) == (2, "CONFIRMED")

    assert (await leave(client, game, waiting)).status_code == 204
    assert await game_state(client, game) == (1, "OPEN")
    # A cancelled player can apply again; their row is reused.
    (back,) = await joined_ok(client, game, player)
    assert back["status"] == "JOINED"
    assert await game_state(client, game) == (2, "CONFIRMED")


async def test_cancel_rules(client, host, players):
    game = await create_game(client, host)
    (stranger,) = await players(1)

    not_in = await leave(client, game, stranger)
    assert not_in.status_code == 404
    host_leaving = await leave(client, game, host)
    assert host_leaving.status_code == 409
    missing = await client.delete(
        "/api/v1/games/999999999/participations/me", headers=bearer(stranger["access_token"])
    )
    assert missing.status_code == 404


async def test_closed_games_take_no_players(client, host, players):
    cancelled = await create_game(client, host)
    later = okinawa_time(8, 19)
    started = await create_game(
        client,
        host,
        starts_at=later.isoformat(),
        ends_at=(later + timedelta(hours=2)).isoformat(),
    )
    (player,) = await players(1)
    async with SessionLocal() as session:
        await session.execute(
            update(Game).where(Game.id == cancelled["id"]).values(status=GameStatus.CANCELLED)
        )
        await session.execute(
            update(Game)
            .where(Game.id == started["id"])
            .values(starts_at=datetime.now(UTC) - timedelta(minutes=5))
        )
        await session.commit()

    for game in (cancelled, started):
        response = await join(client, game, player)
        assert response.status_code == 409, game
        assert response.json()["detail"] == "This game is no longer taking players"


# --- Applying together --------------------------------------------------------------


async def test_my_friends(client, players):
    me, friend, pending_friend = await players(3)
    await befriend(me, friend)
    async with SessionLocal() as session:
        session.add(Friendship(user_id=me["user"]["id"], friend_id=pending_friend["user"]["id"]))
        await session.commit()

    response = await client.get("/api/v1/users/me/friends", headers=bearer(me["access_token"]))
    assert response.status_code == 200
    assert [f["id"] for f in response.json()] == [friend["user"]["id"]]


# --- Approval games -----------------------------------------------------------------


async def test_approval_flow(client, host, players):
    game = await create_game(client, host, capacity=3, join_policy="APPROVAL")
    accepted, declined = await players(2)

    (request,) = await joined_ok(client, game, accepted)
    assert request["status"] == "PENDING"
    assert await game_state(client, game) == (1, "OPEN")  # a request takes no seat
    (other,) = await joined_ok(client, game, declined)

    assert (await roster(client, game, accepted))["pending"] is None
    host_view = await roster(client, game, host)
    assert host_view["pending_count"] == 2
    assert [p["id"] for p in host_view["pending"]] == [request["id"], other["id"]]

    not_host = await answer(client, game, accepted, request["id"], "approve")
    assert not_host.status_code == 403

    assert (await answer(client, game, host, request["id"], "approve")).status_code == 204
    assert (await roster(client, game, accepted))["me"]["status"] == "JOINED"
    assert await game_state(client, game) == (2, "OPEN")

    assert (await answer(client, game, host, other["id"], "reject")).status_code == 204
    assert (await roster(client, game, declined))["me"] is None
    # Answered requests cannot be answered again, and a declined player cannot re-apply.
    assert (await answer(client, game, host, other["id"], "approve")).status_code == 409
    assert (await join(client, game, declined)).status_code == 409


async def test_filling_up_declines_remaining_requests(client, host, players):
    game = await create_game(client, host, capacity=2, join_policy="APPROVAL")
    chosen, left_over = await players(2)
    (request,) = await joined_ok(client, game, chosen)
    await joined_ok(client, game, left_over)

    assert (await answer(client, game, host, request["id"], "approve")).status_code == 204
    assert await game_state(client, game) == (2, "CONFIRMED")
    host_view = await roster(client, game, host)
    assert host_view["pending"] == []
    assert (await roster(client, game, left_over))["me"] is None


async def test_full_approval_game_waitlists_requests(client, host, players):
    game = await create_game(client, host, capacity=2, join_policy="APPROVAL")
    chosen, late = await players(2)
    (request,) = await joined_ok(client, game, chosen)
    await answer(client, game, host, request["id"], "approve")

    (entry,) = await joined_ok(client, game, late)
    assert (entry["status"], entry["waitlist_position"]) == ("WAITLISTED", 1)


async def test_roster_pages_the_waitlist_for_the_host_and_counts_it_for_everyone(
    client, host, players
):
    game = await create_game(client, host, capacity=2)
    seated, *waiting = await players(5)
    await joined_ok(client, game, seated)
    for player in waiting:
        await joined_ok(client, game, player)

    seen_by_player = await roster(client, game, waiting[2])
    assert (seen_by_player["waitlist_count"], seen_by_player["waitlist"]) == (4, None)
    assert seen_by_player["me"]["waitlist_position"] == 3
    assert [p["user"]["id"] for p in seen_by_player["joined"]] == [
        host["user"]["id"],
        seated["user"]["id"],
    ]

    response = await client.get(
        roster_url(game), headers=bearer(host["access_token"]), params={"limit": 2, "offset": 1}
    )
    assert response.status_code == 200, response.text
    page = response.json()
    assert page["waitlist_count"] == 4
    assert [(p["user"]["id"], p["waitlist_position"]) for p in page["waitlist"]] == [
        (waiting[1]["user"]["id"], 2),
        (waiting[2]["user"]["id"], 3),
    ]
    assert len((await roster(client, game, host))["waitlist"]) == 4  # first page: all
    too_big = await client.get(roster_url(game), params={"limit": 1000})
    assert too_big.status_code == 422


# --- Concurrency --------------------------------------------------------------------


async def test_concurrent_joins_never_overbook(client, host, players):
    capacity = 4
    game = await create_game(client, host, capacity=capacity)
    crowd = await players(10)

    responses = await asyncio.gather(*(join(client, game, p) for p in crowd))
    assert all(r.status_code == 201 for r in responses), [r.text for r in responses]
    statuses = [r.json()[0]["status"] for r in responses]
    assert statuses.count("JOINED") == capacity - 1
    assert statuses.count("WAITLISTED") == 10 - (capacity - 1)
    assert await game_state(client, game) == (capacity, "CONFIRMED")

    # Read once everything has settled: a position in a response is the place in
    # line at that moment, and requests ahead may still have been in flight.
    waitlist = (await roster(client, game, host))["waitlist"]
    assert sorted(p["waitlist_position"] for p in waitlist) == list(
        range(1, 10 - (capacity - 1) + 1)
    )


async def test_double_tap_counts_once(client, host, players):
    game = await create_game(client, host)
    (player,) = await players(1)

    responses = await asyncio.gather(*(join(client, game, player) for _ in range(3)))
    assert sorted(r.status_code for r in responses) == [201, 409, 409]
    assert await game_state(client, game) == (2, "OPEN")
    async with SessionLocal() as session:
        count = await session.scalar(select(Game.current_count).where(Game.id == game["id"]))
    assert count == 2
