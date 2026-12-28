"""Calling for substitutes during a game (急募): who can be called, who gets the seat."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.enums import Attendance, NotificationKind, ParticipationStatus
from app.domain.urgent_call import SeatOnTheDay, vacancies
from app.models import Participation
from app.repositories.game_repository import GameRepository
from app.repositories.urgent_call_repository import UrgentCallRepository
from tests.conftest import bearer
from tests.test_attendance import (
    AT_VENUE,
    check_in,
    code_of,
    end_review,
    finalize,
    inbox,
    result,
    sheet,
)
from tests.test_games import create_game as create_game_at
from tests.test_min_players import move_start
from tests.test_participations import PARK, create_game, join, joined_ok, roster
from tests.test_social import block, uid

API = "/api/v1"
# An area few other tests use, so "players nearby" stays a short list.
ISLAND = PARK | {"lat": 26.372, "lng": 127.142, "note": "渡名喜島の広場"}


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


def url(game: dict, path: str = "") -> str:
    return f"{API}/games/{game['id']}/urgent-call{path}"


async def call(client, game: dict, host: dict, seats: int = 1):
    return await client.post(url(game), headers=bearer(host["access_token"]), json={"seats": seats})


async def accept(client, game: dict, player: dict):
    return await client.post(url(game, "/accept"), headers=bearer(player["access_token"]))


async def state(client, game: dict, viewer: dict) -> dict:
    response = await client.get(url(game), headers=bearer(viewer["access_token"]))
    assert response.status_code == 200, response.text
    return response.json()


async def under_way(
    client, signup, host: dict, *, capacity: int = 4, minutes_in: float = 20
) -> tuple[dict, list[dict]]:
    """A full game that started `minutes_in` ago; everyone seated has checked in."""
    game = await create_game(client, host, capacity=capacity)
    seated = [await signup(nickname=f"プレイヤー{i}") for i in range(capacity - 1)]
    for player in seated:
        await joined_ok(client, game, player)
    await move_start(game, hours_ahead=-5 / 60)
    for player in (host, *seated):
        assert (await check_in(client, game, player)).status_code == 200
    await move_start(game, hours_ahead=-minutes_in / 60)
    return game, seated


async def leave_early(client, game: dict, player: dict, reason: str = "PERSONAL") -> None:
    response = await client.post(
        f"{API}/games/{game['id']}/check-in/leave",
        headers=bearer(player["access_token"]),
        json={"reason": reason},
    )
    assert response.status_code == 204, response.text


def test_vacancies():
    here = SeatOnTheDay(seats=1, checked_in=True, left_early=False)
    left = SeatOnTheDay(seats=1, checked_in=True, left_early=True)
    absent = SeatOnTheDay(seats=1, checked_in=False, left_early=False)
    coming = SeatOnTheDay(seats=1, checked_in=False, left_early=False, on_the_way=True)
    with_guests = SeatOnTheDay(seats=3, checked_in=True, left_early=False)

    assert vacancies(4, [here, here, here, here]) == 0
    assert vacancies(4, [here, here, left, absent]) == 2
    assert vacancies(4, [here, here]) == 2  # seats nobody took before the start
    assert vacancies(4, [here, here, left, coming]) == 1  # a substitute on the way counts
    assert vacancies(4, [with_guests, here]) == 0
    assert vacancies(2, [with_guests]) == 0  # never negative


async def test_host_calls_and_the_first_to_accept_gets_the_seat(client, signup, host):
    game, (a, b, c) = await under_way(client, signup, host)
    # Nobody is missing yet: nothing to call for.
    assert (await state(client, game, host))["can_open"] is False
    assert (await call(client, game, host)).status_code == 409

    await leave_early(client, game, a)
    seen = await state(client, game, host)
    assert (seen["vacancies"], seen["can_open"], seen["is_open"]) == (1, True, False)
    assert (await call(client, game, b)).status_code == 403  # host only
    assert (await call(client, game, host, seats=2)).status_code == 409  # short of one only

    opened = await call(client, game, host)
    assert opened.status_code == 201, opened.text
    assert opened.json()["call"]["seats"] == 1
    assert (await call(client, game, host)).status_code == 409  # one call at a time

    first, second = await signup(nickname="かけつけ"), await signup(nickname="おそい")
    assert (await state(client, game, first))["can_accept"] is True
    assert (await state(client, game, b))["can_accept"] is False  # already playing
    assert (await accept(client, game, b)).status_code == 409
    assert (await accept(client, game, first)).status_code == 204
    assert (await accept(client, game, second)).status_code == 404  # filled: no open call
    assert (await accept(client, game, first)).status_code == 404

    seen = await state(client, game, host)
    assert (seen["call"]["status"], seen["call"]["filled"], seen["is_open"]) == ("FILLED", 1, False)
    # On the way: the seat is spoken for, the host cannot call for it again.
    assert (seen["vacancies"], seen["can_open"]) == (0, False)
    # The substitute is on the roster; the game's own seat count is untouched.
    listed = {p["user"]["id"]: p for p in (await roster(client, game))["joined"]}
    assert listed[uid(first)]["is_substitute"] is True
    assert listed[uid(a)]["is_substitute"] is False
    assert (await client.get(f"{API}/games/{game['id']}")).json()["current_count"] == 4
    told = await inbox(host, NotificationKind.URGENT_CALL_ACCEPTED, game)
    assert [n.data["user_id"] for n in told] == [uid(first)]


async def test_a_substitute_checks_in_until_the_game_ends(client, signup, host):
    # 50 minutes in: check-in closed 20 minutes ago for everyone else.
    game, (a, b, c) = await under_way(client, signup, host, minutes_in=50)
    await leave_early(client, game, a)
    assert (await call(client, game, host)).status_code == 201
    sub = await signup(nickname="かけつけ")
    assert (await accept(client, game, sub)).status_code == 204

    mine = await sheet(client, game, sub)
    assert mine["me"]["is_substitute"] is True
    assert datetime.fromisoformat(mine["check_in_closes_at"]) > datetime.now(UTC)
    # By the code of a player who is there, or by position.
    code = (await code_of(client, game, b)).json()["code"]
    assert (await check_in(client, game, sub, code=code)).status_code == 200

    await end_review(game)
    await finalize()
    assert (await result(game, sub)).attendance == Attendance.ATTENDED
    assert (await result(game, a)).attendance == Attendance.LEFT_EARLY


async def test_a_substitute_who_does_not_come_is_a_no_show_and_can_be_replaced(
    client, signup, host
):
    game, (a, b, c) = await under_way(client, signup, host, minutes_in=10)
    await leave_early(client, game, a)
    assert (await call(client, game, host)).status_code == 201
    flake = await signup(nickname="こない")
    assert (await accept(client, game, flake)).status_code == 204
    assert (await state(client, game, host))["vacancies"] == 0

    # Half an hour later they have still not checked in: the place is open again.
    async with SessionLocal() as session:
        await session.execute(
            update(Participation)
            .where(Participation.game_id == game["id"], Participation.user_id == uid(flake))
            .values(joined_at=datetime.now(UTC) - timedelta(minutes=31))
        )
        await session.commit()
    assert (await state(client, game, host))["vacancies"] == 1
    assert (await call(client, game, host)).status_code == 201
    sub = await signup(nickname="かけつけ")
    assert (await accept(client, game, sub)).status_code == 204
    assert (await check_in(client, game, sub, position=AT_VENUE)).status_code == 200

    await end_review(game)
    await finalize()
    assert (await result(game, flake)).attendance == Attendance.NO_SHOW
    assert (await result(game, sub)).attendance == Attendance.ATTENDED


async def test_when_a_call_can_be_opened(client, signup, host):
    game = await create_game(client, host, capacity=4)
    player = await signup(nickname="プレイヤー")
    await joined_ok(client, game, player)
    # Before the start, joining the usual way is still open.
    assert (await call(client, game, host)).status_code == 409
    assert (await state(client, game, host))["can_open"] is False

    await move_start(game, hours_ahead=-10 / 60)
    # Two seats nobody took, and two seated players who have not checked in.
    assert (await state(client, game, host))["vacancies"] == 4
    assert (await call(client, game, host, seats=3)).status_code == 201
    closed = await client.delete(url(game), headers=bearer(player["access_token"]))
    assert closed.status_code == 403
    closed = await client.delete(url(game), headers=bearer(host["access_token"]))
    assert closed.status_code == 204
    late = await signup(nickname="おそい")
    assert (await accept(client, game, late)).status_code == 404
    assert (await client.delete(url(game), headers=bearer(host["access_token"]))).status_code == 404

    # Three calls per game.
    assert (await call(client, game, host)).status_code == 201
    await client.delete(url(game), headers=bearer(host["access_token"]))
    assert (await call(client, game, host)).status_code == 201
    await client.delete(url(game), headers=bearer(host["access_token"]))
    assert (await state(client, game, host))["calls_left"] == 0
    assert (await call(client, game, host)).status_code == 409


async def test_a_call_closes_fifteen_minutes_before_the_end(client, signup, host):
    game, (a, b, c) = await under_way(client, signup, host, minutes_in=30)
    await leave_early(client, game, a)
    assert (await call(client, game, host)).status_code == 201
    # 1 h 50 min into a two-hour game.
    await move_start(game, hours_ahead=-110 / 60)
    seen = await state(client, game, host)
    assert (seen["is_open"], seen["can_open"]) == (False, False)
    assert (await accept(client, game, await signup())).status_code == 404
    assert (await call(client, game, host)).status_code == 409


async def test_who_may_not_step_in(client, signup, host):
    game, (a, b, c) = await under_way(client, signup, host)
    await leave_early(client, game, a)
    await leave_early(client, game, b)
    assert (await call(client, game, host, seats=2)).status_code == 201

    blocked = await signup(nickname="ブロック")
    await block(client, host, blocked)
    assert (await accept(client, game, blocked)).status_code == 403

    busy = await signup(nickname="べつの試合")
    other = await create_game(client, await signup(nickname="べつのホスト"), capacity=4)
    await joined_ok(client, other, busy)
    await move_start(other, hours_ahead=-20 / 60)
    assert (await accept(client, game, busy)).status_code == 409

    assert (await accept(client, game, host)).status_code == 409
    assert (await client.post(url(game, "/accept"))).status_code == 401
    # The player who left does not come back in through the call.
    assert (await accept(client, game, a)).status_code == 409


async def test_one_seat_goes_to_one_of_many_who_accept_at_once(client, signup, host):
    game, (a, b, c) = await under_way(client, signup, host)
    await leave_early(client, game, a)
    assert (await call(client, game, host)).status_code == 201
    rivals = [await signup(nickname=f"ライバル{i}") for i in range(8)]

    responses = await asyncio.gather(*(accept(client, game, rival) for rival in rivals))

    codes = sorted(r.status_code for r in responses)
    assert codes.count(204) == 1, codes
    assert set(codes) <= {204, 404, 409}
    async with SessionLocal() as session:
        substitutes = await session.scalars(
            select(Participation.user_id).where(
                Participation.game_id == game["id"],
                Participation.urgent_call_id.is_not(None),
                Participation.status == ParticipationStatus.JOINED,
            )
        )
        assert len(substitutes.all()) == 1
    assert (await state(client, game, host))["call"]["filled"] == 1


async def test_the_waitlist_is_told_and_can_step_in(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting = await signup(nickname="さき"), await signup(nickname="まち")
    await joined_ok(client, game, seated)
    assert (await join(client, game, waiting)).json()[0]["status"] == "WAITLISTED"
    await move_start(game, hours_ahead=-10 / 60)
    await check_in(client, game, host)
    # `seated` never came.

    assert (await call(client, game, host)).status_code == 201
    told = await inbox(waiting, NotificationKind.URGENT_CALL, game)
    assert len(told) == 1
    assert (told[0].data["seats"], "expires_at" in told[0].data) == (1, True)
    assert not await inbox(seated, NotificationKind.URGENT_CALL, game)
    assert (await state(client, game, waiting))["can_accept"] is True
    assert (await accept(client, game, waiting)).status_code == 204
    row = await result(game, waiting)
    assert (row.status, row.waitlist_no, row.is_substitute) == ("JOINED", None, True)


async def test_players_nearby_are_picked_by_area_and_schedule_sport_first(client, signup, host):
    game = await create_game_at(client, host, capacity=4, location=ISLAND)

    async def player(nickname: str, area: str = "渡名喜村", sport: str = "futsal") -> dict:
        account = await signup(nickname=nickname, home_area=area)
        response = await client.put(
            f"{API}/users/me/sports",
            headers=bearer(account["access_token"]),
            json={"sports": [{"sport": sport, "skill_level": "BEGINNER"}]},
        )
        assert response.status_code == 200, response.text
        return account

    near = await player("ちかい")
    far = await player("とおい", area="那覇市")
    other_sport = await player("テニス", sport="tennis")
    no_sport = await signup(nickname="未登録", home_area="渡名喜村")
    blocked = await player("ブロック")
    await block(client, host, blocked)
    seated = await player("参加中")
    await joined_ok(client, game, seated)
    busy = await player("べつの試合")
    other = await create_game(client, await signup(nickname="べつのホスト"), capacity=4)
    await joined_ok(client, other, busy)

    await move_start(game, hours_ahead=-10 / 60)
    await move_start(other, hours_ahead=-20 / 60)
    async with SessionLocal() as session:
        row = await GameRepository(session).get(game["id"])
        ordered = await UrgentCallRepository(session).nearby_player_ids(row, 10_000)
    picked = set(ordered)
    # Any sport, or none listed: the area is what counts.
    assert {uid(near), uid(other_sport), uid(no_sport)} <= picked
    # Players of the game's sport take the places first.
    assert ordered.index(uid(near)) < ordered.index(uid(other_sport))
    assert ordered.index(uid(near)) < ordered.index(uid(no_sport))
    assert not picked & {
        uid(far),
        uid(blocked),
        uid(seated),
        uid(busy),
        uid(host),
    }

    assert (await call(client, game, host)).status_code == 201
    told = await inbox(near, NotificationKind.URGENT_CALL, game)
    assert len(told) == 1
    assert told[0].data["sport"] == "フットサル"
    assert len(await inbox(other_sport, NotificationKind.URGENT_CALL, game)) == 1
    assert not await inbox(far, NotificationKind.URGENT_CALL, game)


async def test_a_game_calling_for_players_shows_in_the_search(client, signup, host):
    game, (a, _, _) = await under_way(client, signup, host)
    viewer = await signup(nickname="さがす人")

    async def listed(**params) -> dict[int, dict]:
        response = await client.get(
            f"{API}/games",
            params={"limit": 100} | params,
            headers=bearer(viewer["access_token"]),
        )
        assert response.status_code == 200, response.text
        return {g["id"]: g for g in response.json()}

    # Started and full: not in the search.
    assert game["id"] not in await listed()

    await leave_early(client, game, a)
    assert (await call(client, game, host)).status_code == 201
    found = await listed()
    assert found[game["id"]]["urgent_seats"] == 1
    # Calls go first, ahead of games yet to start.
    calling = [g["urgent_seats"] is not None for g in found.values()]
    assert calling == sorted(calling, reverse=True)
    assert (await listed(has_seats=True))[game["id"]]["urgent_seats"] == 1
    assert game["id"] in await listed(within_hours=3)
    tomorrow = (datetime.now(UTC) + timedelta(days=1)).date().isoformat()
    assert game["id"] not in await listed(date_from=tomorrow)
    # Games yet to start carry no call.
    now = datetime.now(UTC)
    upcoming = [g for g in found.values() if datetime.fromisoformat(g["starts_at"]) > now]
    assert all(g["urgent_seats"] is None for g in upcoming)

    # Once the seat is taken, or the host closes the call, it leaves the search.
    assert (await accept(client, game, viewer)).status_code == 204
    assert game["id"] not in await listed()
