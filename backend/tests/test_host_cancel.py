"""The host calls their own game off."""

import pytest

from app.domain.enums import Attendance, HostTransferStatus
from tests.conftest import bearer
from tests.test_account_deletion import notifications_of
from tests.test_attendance import record, result
from tests.test_host_transfer import ask, statuses
from tests.test_min_players import move_start
from tests.test_participations import create_game, join, joined_ok

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def call_off(client, game: dict, user: dict, note: str | None = None):
    body = {"note": note} if note is not None else None
    return await client.post(
        f"{API}/games/{game['id']}/cancel", headers=bearer(user["access_token"]), json=body
    )


async def fetch(client, game: dict) -> dict:
    return (await client.get(f"{API}/games/{game['id']}")).json()


async def test_host_calls_off_and_everyone_in_it_is_told(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting = await signup(nickname="座る人"), await signup(nickname="待つ人")
    await joined_ok(client, game, seated)
    (entry,) = await joined_ok(client, game, waiting)
    assert entry["status"] == "WAITLISTED"

    response = await call_off(client, game, host, "  雨のため中止します  ")
    assert response.status_code == 204, response.text

    body = await fetch(client, game)
    assert (body["status"], body["cancel_reason"]) == ("CANCELLED", "HOST_CANCELLED")
    assert body["cancel_note"] == "雨のため中止します"
    for player in (seated, waiting):
        (note,) = await notifications_of(player, "GAME_CANCELLED")
        assert note.data == {"reason": "HOST_CANCELLED", "note": "雨のため中止します"}
    assert await notifications_of(host, "GAME_CANCELLED") == []
    # Nobody is charged for it, and a day ahead not even the host.
    for user in (host, seated):
        assert (await result(game, user)).attendance is None
    # Gone from the games to join, and nobody can join it any more.
    listed = (await client.get(f"{API}/games")).json()
    assert all(g["id"] != game["id"] for g in listed)
    assert (await join(client, game, await signup())).status_code == 409


async def test_note_is_optional(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)

    assert (await call_off(client, game, host)).status_code == 204

    assert (await fetch(client, game))["cancel_note"] is None
    (note,) = await notifications_of(player, "GAME_CANCELLED")
    assert note.data == {"reason": "HOST_CANCELLED"}


async def test_only_the_host_of_a_game_still_to_come(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    assert (await call_off(client, game, player)).status_code == 403
    assert (await client.post(f"{API}/games/{game['id']}/cancel")).status_code == 401
    assert (
        await client.post(f"{API}/games/999999999/cancel", headers=bearer(host["access_token"]))
    ).status_code == 404

    assert (await call_off(client, game, host)).status_code == 204
    assert (await call_off(client, game, host)).status_code == 409

    started = await create_game(client, host)
    await move_start(started, hours_ahead=-0.1)
    assert (await call_off(client, started, host)).status_code == 409


async def test_too_long_a_note_is_refused(client, host):
    game = await create_game(client, host)
    assert (await call_off(client, game, host, "あ" * 201)).status_code == 422
    assert (await fetch(client, game))["status"] == "OPEN"


async def test_calling_off_close_to_the_start_is_a_late_cancel_for_the_host(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    await move_start(game, hours_ahead=2)

    assert (await call_off(client, game, host)).status_code == 204

    assert (await result(game, host)).attendance == Attendance.LATE_CANCEL
    assert (await result(game, player)).attendance is None
    assert (await record(client, player, host))["late_cancel"] == 1


async def test_open_hand_over_is_closed(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    assert (await ask(client, game, host, player)).status_code == 201

    assert (await call_off(client, game, host)).status_code == 204

    assert await statuses(game) == [HostTransferStatus.CANCELLED]
    accepted = await client.post(
        f"{API}/games/{game['id']}/host-transfer/accept",
        headers=bearer(player["access_token"]),
    )
    assert accepted.status_code in (404, 409)
