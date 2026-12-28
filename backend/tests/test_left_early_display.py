"""A player who left during the game (途中離脱), as other people see the game.

They stay in the game (its record, its chat) and on the member list with a mark,
but no longer count among its players, and their own home moves on to their next game.
"""

import pytest

from tests.conftest import bearer
from tests.test_attendance import record_leave
from tests.test_participations import roster
from tests.test_social import uid
from tests.test_urgent_call import accept, call, leave_early, under_way

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def count(client, game: dict) -> tuple[int, int]:
    body = (await client.get(f"{API}/games/{game['id']}")).json()
    return body["current_count"], body["remaining"]


async def my_upcoming(client, player: dict) -> dict:
    response = await client.get(f"{API}/users/me/games", headers=bearer(player["access_token"]))
    assert response.status_code == 200, response.text
    return {g["game"]["id"]: g for g in response.json()}


async def test_a_player_who_left_is_marked_and_no_longer_counted(client, signup, host):
    game, (a, b, c) = await under_way(client, signup, host)
    assert await count(client, game) == (4, 0)

    await leave_early(client, game, a, reason="INJURY")
    # Whatever the reason, the seat shows as free.
    assert await count(client, game) == (3, 1)
    listed = {p["user"]["id"]: p for p in (await roster(client, game))["joined"]}
    assert len(listed) == 4  # still on the list
    assert listed[uid(a)]["left_early"] is True
    assert listed[uid(b)]["left_early"] is False

    # The host records that another player left, then takes it back.
    assert (await record_leave(client, game, host, b, "PERSONAL")).status_code == 204
    assert await count(client, game) == (2, 2)
    assert (await record_leave(client, game, host, b, None)).status_code == 204
    assert await count(client, game) == (3, 1)

    # A substitute fills the seat again.
    assert (await call(client, game, host)).status_code == 201
    sub = await signup(nickname="かけつけ")
    assert (await accept(client, game, sub)).status_code == 204
    assert await count(client, game) == (4, 0)


async def test_the_player_who_left_still_has_the_game_marked_as_left(client, signup, host):
    game, (a, b, _) = await under_way(client, signup, host)
    await leave_early(client, game, a)

    mine = await my_upcoming(client, a)
    assert mine[game["id"]]["left_early"] is True
    assert mine[game["id"]]["game"]["current_count"] == 3
    assert (await my_upcoming(client, b))[game["id"]]["left_early"] is False
