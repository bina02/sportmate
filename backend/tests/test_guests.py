"""Guests: friends without an account who come along on a player's application ("+3")."""

import pytest

from app.domain.abuse import guest_limit
from app.domain.enums import Attendance
from tests.conftest import bearer
from tests.test_attendance import check_in, end_review, finalize, result
from tests.test_games import game_body
from tests.test_min_players import move_start
from tests.test_notifications import inbox
from tests.test_participations import (
    PARK,
    answer,
    game_state,
    joined_ok,
    leave,
    roster,
    roster_url,
)
from tests.test_participations import create_game as _create_game
from tests.test_social import uid

API = "/api/v1"


async def create_game(client, host: dict, **overrides: object) -> dict:
    """These tests are about seats: guests come in without the host's answer unless
    a test asks for it. New games ask the host by default."""
    return await _create_game(client, host, **({"guests_need_approval": False} | overrides))


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def join_with(client, game: dict, player: dict, guests: int):
    return await client.post(
        roster_url(game), headers=bearer(player["access_token"]), json={"guests": guests}
    )


async def set_guests(client, game: dict, player: dict, guests: int):
    return await client.patch(
        f"{roster_url(game)}/me", headers=bearer(player["access_token"]), json={"guests": guests}
    )


async def report_guests(client, game: dict, reporter: dict, player: dict, came: bool):
    return await client.post(
        f"{API}/games/{game['id']}/guest-attendance",
        headers=bearer(reporter["access_token"]),
        json={"user_id": uid(player), "came": came},
    )


@pytest.mark.parametrize(
    ("capacity", "max_guests", "limit"),
    [
        (10, 3, 3),
        (10, 0, 0),
        (10, 1, 1),
        (6, 3, 3),
        (4, 3, 2),
        (3, 3, 1),
        (2, 3, 0),
        (20, 15, 15),
        (20, 30, 18),
        (100, 98, 98),
    ],
)
def test_guest_limit(capacity, max_guests, limit):
    """The host's setting, bounded only by the roster less the host's seat and the player's."""
    assert guest_limit(capacity, max_guests) == limit


async def test_guests_take_seats_with_the_player(client, host, signup):
    game = await create_game(client, host, capacity=10, max_guests=3)
    assert (game["allow_companions"], game["max_group_size"]) == (True, 4)
    player = await signup(nickname="田中")

    response = await join_with(client, game, player, 3)
    assert response.status_code == 201, response.text
    (entry,) = response.json()
    assert (entry["status"], entry["guest_count"]) == ("JOINED", 3)
    assert await game_state(client, game) == (5, "OPEN")
    seen = await roster(client, game)
    assert {row["user"]["id"]: row["guest_count"] for row in seen["joined"]} == {
        uid(host): 0,
        uid(player): 3,
    }

    # Leaving gives back every seat: the player's and their guests'.
    assert (await leave(client, game, player)).status_code == 204
    assert await game_state(client, game) == (1, "OPEN")


async def test_host_may_allow_any_number_of_guests(client, host, signup):
    """The host decides the number; only the roster itself caps it."""
    game = await create_game(client, host, capacity=12, max_guests=9)
    assert game["max_group_size"] == 10
    player = await signup()

    response = await join_with(client, game, player, 9)
    assert response.status_code == 201, response.text
    assert await game_state(client, game) == (11, "OPEN")

    capped = await create_game(client, await signup(), capacity=6, max_guests=20)
    assert capped["max_group_size"] == 5  # every seat but the host's


async def test_host_brings_guests(client, host, signup):
    game = await create_game(client, host, capacity=6, host_guests=2)
    assert await game_state(client, game) == (3, "OPEN")
    seen = await roster(client, game)
    assert {row["user"]["id"]: row["guest_count"] for row in seen["joined"]} == {uid(host): 2}

    # More while seats are free, ahead of nobody: it is the host's own game.
    assert (await set_guests(client, game, host, 4)).status_code == 204
    assert await game_state(client, game) == (5, "OPEN")
    player = await signup()
    assert (await join_with(client, game, player, 0)).status_code == 201
    assert await game_state(client, game) == (6, "CONFIRMED")

    # No seat left for one more; fewer always works and frees the seat.
    response = await set_guests(client, game, host, 5)
    assert (response.status_code, response.json()["detail"]) == (409, "Not enough seats left")
    assert (await set_guests(client, game, host, 1)).status_code == 204
    assert (await game_state(client, game))[0] == 3


async def test_host_guests_must_fit(client, host, signup):
    response = await client.post(
        "/api/v1/games",
        headers=bearer(host["access_token"]),
        json=game_body(location=PARK, capacity=4, host_guests=4),
    )
    assert response.status_code == 422

    full = await create_game(client, await signup(), capacity=4, host_guests=3)
    assert await game_state(client, full) == (4, "CONFIRMED")


async def test_guests_beyond_the_limit_are_refused(client, host, signup):
    player = await signup()
    none_allowed = await create_game(client, host, capacity=10)
    assert none_allowed["max_group_size"] == 1
    response = await join_with(client, none_allowed, player, 1)
    assert (response.status_code, response.json()["detail"]) == (422, "Group too large: at most 1")

    small = await create_game(client, await signup(), capacity=4, max_guests=3)
    response = await join_with(client, small, player, 3)
    assert (response.status_code, response.json()["detail"]) == (422, "Group too large: at most 3")
    assert await game_state(client, small) == (1, "OPEN")


async def test_a_player_with_guests_waits_until_they_all_fit(client, host, signup):
    game = await create_game(client, host, capacity=8, max_guests=3)
    seated = [await signup(nickname=f"p{i}") for i in range(5)]
    for player in seated:
        await joined_ok(client, game, player)
    tanaka = await signup(nickname="田中")

    (entry,) = (await join_with(client, game, tanaka, 2)).json()
    assert entry["status"] == "WAITLISTED"  # 3 needed, 2 left
    alone = await signup(nickname="ひとり")
    assert (await joined_ok(client, game, alone))[0]["status"] == "JOINED"  # 1 fits: 1 left
    assert await game_state(client, game) == (7, "OPEN")

    # Two more seats free up: three in all, enough for 田中 and both guests.
    await leave(client, game, seated[0])
    assert (await roster(client, game, tanaka))["me"]["status"] == "WAITLISTED"
    await leave(client, game, seated[1])
    me = (await roster(client, game, tanaka))["me"]
    assert (me["status"], me["guest_count"]) == ("JOINED", 2)
    assert await game_state(client, game) == (8, "CONFIRMED")


async def test_bringing_fewer_guests_frees_their_seats(client, host, signup):
    game = await create_game(client, host, capacity=6, max_guests=2)
    tanaka, waiting = await signup(nickname="田中"), await signup(nickname="待ち")
    await join_with(client, game, tanaka, 2)
    await joined_ok(client, game, await signup())
    await joined_ok(client, game, await signup())
    assert await game_state(client, game) == (6, "CONFIRMED")
    assert (await joined_ok(client, game, waiting))[0]["status"] == "WAITLISTED"

    assert (await set_guests(client, game, tanaka, 2)).status_code == 422  # unchanged
    assert (await set_guests(client, game, tanaka, 1)).status_code == 204
    # The freed seat went straight to the player waiting.
    assert (await roster(client, game, waiting))["me"]["status"] == "JOINED"
    assert (await roster(client, game, tanaka))["me"]["guest_count"] == 1
    assert await game_state(client, game) == (6, "CONFIRMED")
    assert (await set_guests(client, game, waiting, 0)).status_code == 422  # had none


async def test_host_may_approve_applications_with_guests(client, host, signup):
    game = await create_game(client, host, capacity=8, max_guests=3, guests_need_approval=True)
    assert game["join_policy"] == "FREE"
    alone, tanaka = await signup(), await signup(nickname="田中")

    assert (await joined_ok(client, game, alone))[0]["status"] == "JOINED"  # no guests: at once
    (entry,) = (await join_with(client, game, tanaka, 3)).json()
    assert entry["status"] == "PENDING"
    assert await game_state(client, game) == (2, "OPEN")
    pending = (await roster(client, game, host))["pending"]
    assert [(row["user"]["id"], row["guest_count"]) for row in pending] == [(uid(tanaka), 3)]

    assert (await answer(client, game, host, entry["id"], "approve")).status_code == 204
    assert await game_state(client, game) == (6, "OPEN")

    # Such a request does not wait in the automatic line: the host would be skipped.
    late = await signup()
    response = await join_with(client, game, late, 3)
    assert (response.status_code, response.json()["detail"]) == (409, "Not enough seats left")


async def test_guests_who_do_not_come_count_against_the_player(client, host, signup):
    game = await create_game(client, host, capacity=10, max_guests=3)
    tanaka, sato, other = (
        await signup(nickname="田中"),
        await signup(nickname="佐藤"),
        await signup(),
    )
    await join_with(client, game, tanaka, 2)
    await join_with(client, game, sato, 1)
    await joined_ok(client, game, other)
    await move_start(game, hours_ahead=-5 / 60)
    for player in (host, tanaka, sato, other):
        assert (await check_in(client, game, player)).status_code == 200

    assert (await report_guests(client, game, other, tanaka, False)).status_code == 403
    assert (await report_guests(client, game, host, other, False)).status_code == 404  # no guests
    assert (await report_guests(client, game, host, tanaka, False)).status_code == 204
    assert (await report_guests(client, game, host, sato, False)).status_code == 204
    assert (await report_guests(client, game, host, sato, True)).status_code == 204  # taken back
    sheet = (
        await client.get(
            f"{API}/games/{game['id']}/attendance", headers=bearer(host["access_token"])
        )
    ).json()
    by_id = {p["user"]["id"]: p for p in sheet["players"]}
    assert (by_id[uid(tanaka)]["guest_count"], by_id[uid(tanaka)]["guests_no_show"]) == (2, True)

    await end_review(game)
    await finalize()
    assert (await result(game, tanaka)).attendance == Attendance.NO_SHOW
    assert (await result(game, sato)).attendance == Attendance.ATTENDED
    assert (await result(game, other)).attendance == Attendance.ATTENDED
    assert (await report_guests(client, game, host, sato, False)).status_code == 422  # closed


async def test_a_free_seat_waits_for_the_group_first_in_line(client, host, signup):
    """A group that needs two seats is not passed over by someone who arrives later."""
    game = await create_game(client, host, capacity=8, max_guests=3, min_players=2)
    seated = [await signup(nickname=f"p{i}") for i in range(5)]
    for player in seated:
        await joined_ok(client, game, player)
    tanaka, alone = await signup(nickname="田中"), await signup(nickname="ひとり")

    (entry,) = (await join_with(client, game, tanaka, 2)).json()
    assert entry["status"] == "WAITLISTED"  # 3 needed, 2 left
    assert (await roster(client, game))["line_goes_first"] is True
    # One seat would fit, but the two free seats are waiting for 田中's group.
    (entry,) = await joined_ok(client, game, alone)
    assert (entry["status"], entry["waitlist_position"]) == ("WAITLISTED", 2)
    assert await game_state(client, game) == (6, "OPEN")

    # One more seat frees up: three in all, and the group goes in first.
    await leave(client, game, seated[0])
    me = (await roster(client, game, tanaka))["me"]
    assert (me["status"], me["guest_count"]) == ("JOINED", 2)
    assert (await roster(client, game, alone))["me"]["status"] == "WAITLISTED"
    assert await game_state(client, game) == (8, "CONFIRMED")


async def test_close_to_the_start_a_free_seat_goes_to_whoever_fits(client, host, signup):
    game = await create_game(client, host, capacity=8, max_guests=3, min_players=2)
    for i in range(5):
        await joined_ok(client, game, await signup(nickname=f"p{i}"))
    tanaka, alone = await signup(nickname="田中"), await signup(nickname="ひとり")
    assert (await join_with(client, game, tanaka, 2)).json()[0]["status"] == "WAITLISTED"

    # Inside three hours an empty seat can no longer wait: filling the game comes first.
    await move_start(game, hours_ahead=2.5)
    assert (await roster(client, game))["line_goes_first"] is False
    assert (await joined_ok(client, game, alone))[0]["status"] == "JOINED"
    assert await game_state(client, game) == (7, "OPEN")


async def test_a_request_with_guests_is_withdrawn_when_the_seats_run_short(client, host, signup):
    """It could no longer be approved, and would wait for the host for ever."""
    game = await create_game(client, host, capacity=6, max_guests=2, guests_need_approval=True)
    tanaka = await signup(nickname="田中")
    (entry,) = (await join_with(client, game, tanaka, 2)).json()
    assert entry["status"] == "PENDING"  # 3 seats asked, 5 left

    await joined_ok(client, game, await signup())
    await joined_ok(client, game, await signup())
    assert (await roster(client, game, tanaka))["me"]["status"] == "PENDING"  # 3 left: still fits
    await joined_ok(client, game, await signup())
    assert (await roster(client, game, tanaka))["me"] is None  # 2 left: withdrawn
    assert (await roster(client, game, host))["pending"] == []
    rejected = [n for n in await inbox(client, tanaka) if n["kind"] == "REQUEST_REJECTED"]
    assert [n["data"]["reason"] for n in rejected] == ["NOT_ENOUGH_SEATS"]

    # Withdrawn, not rejected: they may come back with fewer guests.
    (entry,) = (await join_with(client, game, tanaka, 1)).json()
    assert entry["status"] == "PENDING"
    assert (await answer(client, game, host, entry["id"], "approve")).status_code == 204
    assert await game_state(client, game) == (6, "CONFIRMED")


async def test_dropping_the_guests_no_longer_needs_the_hosts_answer(client, host, signup):
    game = await create_game(client, host, capacity=6, max_guests=2, guests_need_approval=True)
    tanaka = await signup(nickname="田中")
    assert (await join_with(client, game, tanaka, 2)).json()[0]["status"] == "PENDING"

    # Fewer guests is still an application with guests.
    assert (await set_guests(client, game, tanaka, 1)).status_code == 204
    assert (await roster(client, game, tanaka))["me"]["status"] == "PENDING"
    # Alone, the player would have been seated at once.
    assert (await set_guests(client, game, tanaka, 0)).status_code == 204
    me = (await roster(client, game, tanaka))["me"]
    assert (me["status"], me["guest_count"]) == ("JOINED", 0)
    assert await game_state(client, game) == (2, "OPEN")
    assert (await roster(client, game, host))["pending"] == []


async def test_a_waiting_player_who_drops_guests_is_seated_if_they_now_fit(client, host, signup):
    game = await create_game(client, host, capacity=6, max_guests=2)
    for _ in range(3):
        await joined_ok(client, game, await signup())
    tanaka = await signup(nickname="田中")
    assert (await join_with(client, game, tanaka, 2)).json()[0]["status"] == "WAITLISTED"

    assert (await set_guests(client, game, tanaka, 1)).status_code == 204
    me = (await roster(client, game, tanaka))["me"]
    assert (me["status"], me["guest_count"]) == ("JOINED", 1)
    assert await game_state(client, game) == (6, "CONFIRMED")


async def guest_answer(client, game: dict, host: dict, participation_id: int, verb: str):
    return await client.post(
        f"{roster_url(game)}/{participation_id}/guests/{verb}",
        headers=bearer(host["access_token"]),
    )


async def test_new_games_ask_the_host_about_guests(client, host, signup):
    game = await _create_game(client, host, capacity=8, max_guests=2)
    assert game["guests_need_approval"] is True
    (entry,) = (await join_with(client, game, await signup(), 2)).json()
    assert entry["status"] == "PENDING"
    # Coming alone needs no answer.
    assert (await joined_ok(client, game, await signup()))[0]["status"] == "JOINED"


async def test_more_guests_wait_for_the_host(client, host, signup):
    # Even in a game whose host lets guests in without asking.
    game = await create_game(client, host, capacity=8, max_guests=3)
    tanaka = await signup(nickname="田中")
    (entry,) = (await join_with(client, game, tanaka, 0)).json()
    assert entry["status"] == "JOINED"

    assert (await set_guests(client, game, tanaka, 4)).status_code == 422  # beyond the limit
    assert (await set_guests(client, game, tanaka, 2)).status_code == 204
    me = (await roster(client, game, tanaka))["me"]
    assert (me["guest_count"], me["requested_guest_count"]) == (0, 2)
    assert await game_state(client, game) == (2, "OPEN")  # nothing taken yet
    (asked,) = [n for n in await inbox(client, host) if n["kind"] == "GUESTS_REQUESTED"]
    assert (asked["data"]["guests"], asked["data"]["current"]) == (2, 0)

    # Only the host answers.
    assert (await guest_answer(client, game, tanaka, entry["id"], "approve")).status_code == 403
    assert (await guest_answer(client, game, host, entry["id"], "approve")).status_code == 204
    me = (await roster(client, game, tanaka))["me"]
    assert (me["guest_count"], me["requested_guest_count"]) == (2, None)
    assert await game_state(client, game) == (4, "OPEN")
    assert "GUESTS_APPROVED" in [n["kind"] for n in await inbox(client, tanaka)]
    # Answered: nothing left to approve.
    assert (await guest_answer(client, game, host, entry["id"], "approve")).status_code == 404


async def test_the_host_may_say_no_to_more_guests(client, host, signup):
    game = await create_game(client, host, capacity=8, max_guests=3)
    tanaka = await signup(nickname="田中")
    (entry,) = (await join_with(client, game, tanaka, 1)).json()
    assert (await set_guests(client, game, tanaka, 3)).status_code == 204
    assert (await guest_answer(client, game, host, entry["id"], "reject")).status_code == 204
    me = (await roster(client, game, tanaka))["me"]
    assert (me["guest_count"], me["requested_guest_count"]) == (1, None)
    assert await game_state(client, game) == (3, "OPEN")
    (no,) = [n for n in await inbox(client, tanaka) if n["kind"] == "GUESTS_REJECTED"]
    assert no["data"]["guests"] == 3


async def test_a_request_for_more_guests_can_be_withdrawn(client, host, signup):
    game = await create_game(client, host, capacity=8, max_guests=3)
    tanaka = await signup()
    (entry,) = (await join_with(client, game, tanaka, 1)).json()
    assert (await set_guests(client, game, tanaka, 2)).status_code == 204
    assert (await set_guests(client, game, tanaka, 1)).status_code == 204  # the number now
    assert (await roster(client, game, tanaka))["me"]["requested_guest_count"] is None
    assert (await guest_answer(client, game, host, entry["id"], "approve")).status_code == 404
    # Bringing fewer also drops the request.
    assert (await set_guests(client, game, tanaka, 3)).status_code == 204
    assert (await set_guests(client, game, tanaka, 0)).status_code == 204
    me = (await roster(client, game, tanaka))["me"]
    assert (me["guest_count"], me["requested_guest_count"]) == (0, None)
    assert await game_state(client, game) == (2, "OPEN")


async def test_more_guests_must_fit_when_the_host_approves(client, host, signup):
    game = await create_game(client, host, capacity=4, max_guests=2)
    tanaka = await signup()
    (entry,) = (await join_with(client, game, tanaka, 0)).json()
    assert (await set_guests(client, game, tanaka, 2)).status_code == 204
    await joined_ok(client, game, await signup())
    assert await game_state(client, game) == (3, "OPEN")
    response = await guest_answer(client, game, host, entry["id"], "approve")
    assert (response.status_code, response.json()["detail"]) == (409, "Not enough seats left")
    # The request stays open for when a seat frees up.
    assert (await roster(client, game, tanaka))["me"]["requested_guest_count"] == 2


async def test_only_a_seated_player_asks_for_more_guests(client, host, signup):
    game = await _create_game(client, host, capacity=8, max_guests=3)
    tanaka = await signup()
    (entry,) = (await join_with(client, game, tanaka, 1)).json()
    assert entry["status"] == "PENDING"
    response = await set_guests(client, game, tanaka, 2)
    assert response.status_code == 409, response.text
