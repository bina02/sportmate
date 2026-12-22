"""The host edits a posted game, only in ways that cannot hurt its players."""

import pytest

from tests.conftest import bearer
from tests.test_account_deletion import notifications_of
from tests.test_min_players import move_start
from tests.test_participations import create_game, join, joined_ok

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def edit(client, game: dict, user: dict, **body: object):
    return await client.patch(
        f"{API}/games/{game['id']}", headers=bearer(user["access_token"]), json=body
    )


async def test_host_rewrites_the_words(client, host):
    game = await create_game(client, host, notes="ビブスあり", court_no="A")

    response = await edit(
        client, game, host, title="  夜フットサル  ", tagline="初心者歓迎", notes="", court_no="B"
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["title"] == "夜フットサル"
    assert body["tagline"] == "初心者歓迎"
    assert body["notes"] is None  # "" clears it
    assert body["court_no"] == "B"


async def test_fields_left_out_stay_as_they_are(client, host):
    game = await create_game(client, host, notes="ビブスあり")
    body = (await edit(client, game, host, title="新しいタイトル")).json()
    assert body["notes"] == "ビブスあり"
    assert body["capacity"] == game["capacity"]


async def test_capacity_only_goes_up_and_the_new_seat_goes_to_the_waitlist(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting = await signup(), await signup()
    await joined_ok(client, game, seated)
    (entry,) = await joined_ok(client, game, waiting)
    assert entry["status"] == "WAITLISTED"

    assert (await edit(client, game, host, capacity=1)).status_code == 422

    response = await edit(client, game, host, capacity=4)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["capacity"], body["current_count"]) == (4, 3)
    assert body["status"] == "OPEN"
    # Well ahead of the start the waiting player is seated straight away.
    assert await notifications_of(waiting, "SEAT_CONFIRMED")
    # And the last seat is free for anyone.
    assert (await join(client, game, await signup())).status_code == 201


async def test_minimum_only_goes_down_and_never_above_the_capacity(client, host):
    game = await create_game(client, host, capacity=6, min_players=4)
    assert (await edit(client, game, host, min_players=5)).status_code == 422
    # Raising the seats does not let the minimum go above the old one either.
    assert (await edit(client, game, host, capacity=10, min_players=7)).status_code == 422
    response = await edit(client, game, host, min_players=2)
    assert response.status_code == 200, response.text
    assert response.json()["min_players"] == 2


async def test_only_the_host_of_a_game_still_to_come(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    assert (await edit(client, game, player, title="乗っ取り")).status_code == 403
    assert (await client.patch(f"{API}/games/{game['id']}", json={"title": "x"})).status_code == 401
    missing = {"id": 999999999}
    assert (await edit(client, missing, host, title="x")).status_code == 404

    await move_start(game, hours_ahead=-0.5)
    assert (await edit(client, game, host, title="x")).status_code == 409


async def test_a_cancelled_game_cannot_be_edited(client, host):
    game = await create_game(client, host)
    await client.post(f"{API}/games/{game['id']}/cancel", headers=bearer(host["access_token"]))
    assert (await edit(client, game, host, capacity=20)).status_code == 409
