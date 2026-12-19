"""Check-in, vouching, late cancellations and the final attendance result."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import create_check_in_token
from app.domain.attendance import PlayerRecord, allowed_radius_m, distance_m, judge
from app.domain.enums import Attendance, CheckInMethod, GameStatus, NotificationKind
from app.models import Game, NotificationOutbox, Participation
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.services.attendance_service import AttendanceService
from tests.conftest import bearer
from tests.test_min_players import move_start
from tests.test_participations import PARK, befriend, create_game, joined_ok, leave
from tests.test_participations import answer as answer_request
from tests.test_social import block, uid

API = "/api/v1"
AT_VENUE = {"lat": PARK["lat"], "lng": PARK["lng"]}
# 0.001 degrees of latitude is about 111 m.
M200_AWAY = {"lat": PARK["lat"] + 0.0018, "lng": PARK["lng"]}
M400_AWAY = {"lat": PARK["lat"] + 0.0036, "lng": PARK["lng"]}


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def check_in(client, game: dict, player: dict, **body: object):
    body = body or {"position": AT_VENUE}
    return await client.post(
        f"{API}/games/{game['id']}/check-in", headers=bearer(player["access_token"]), json=body
    )


async def code_of(client, game: dict, player: dict):
    return await client.get(
        f"{API}/games/{game['id']}/check-in/code", headers=bearer(player["access_token"])
    )


async def answer(client, game: dict, player: dict, target: dict, attended: bool = True):
    return await client.post(
        f"{API}/games/{game['id']}/attendance-confirmations",
        headers=bearer(player["access_token"]),
        json={"user_id": uid(target), "attended": attended},
    )


async def sheet(client, game: dict, player: dict) -> dict:
    response = await client.get(
        f"{API}/games/{game['id']}/attendance", headers=bearer(player["access_token"])
    )
    assert response.status_code == 200, response.text
    return response.json()


async def finalize() -> list[int]:
    async with SessionLocal() as session:
        service = AttendanceService(
            session,
            GameRepository(session),
            ParticipationRepository(session),
            FriendshipRepository(session),
            AttendanceRepository(session),
            NotificationRepository(session),
        )
        return await service.finalize_due_games()


async def result(game: dict, player: dict) -> Participation:
    async with SessionLocal() as session:
        return await session.scalar(
            select(Participation).where(
                Participation.game_id == game["id"], Participation.user_id == uid(player)
            )
        )


async def record_leave(client, game: dict, host: dict, target: dict, reason: str | None):
    return await client.post(
        f"{API}/games/{game['id']}/early-leaves",
        headers=bearer(host["access_token"]),
        json={"user_id": uid(target), "reason": reason},
    )


async def inbox(player: dict, kind: NotificationKind, game: dict) -> list[NotificationOutbox]:
    async with SessionLocal() as session:
        stmt = select(NotificationOutbox).where(
            NotificationOutbox.user_id == uid(player),
            NotificationOutbox.kind == kind,
            NotificationOutbox.game_id == game["id"],
        )
        return list((await session.scalars(stmt)).all())


async def record(client, viewer: dict, player: dict) -> dict:
    response = await client.get(
        f"{API}/users/{uid(player)}", headers=bearer(viewer["access_token"])
    )
    return response.json()["attendance"]


async def started_game(client, signup, host: dict, players: int) -> tuple[dict, list[dict]]:
    """A game that started five minutes ago, with `players` seated besides the host."""
    game = await create_game(client, host, capacity=10)
    seated = [await signup(nickname=f"プレイヤー{i}") for i in range(players)]
    for player in seated:
        await joined_ok(client, game, player)
    await move_start(game, hours_ahead=-5 / 60)
    return game, seated


async def end_review(game: dict) -> None:
    """Pretend the game ended more than 24 hours ago."""
    await move_start(game, hours_ahead=-27)


# --- Rules as plain functions --------------------------------------------------------


def test_distance_and_radius():
    assert distance_m(26.316, 127.757, 26.316, 127.757) == 0
    assert 195 < distance_m(PARK["lat"], PARK["lng"], M200_AWAY["lat"], M200_AWAY["lng"]) < 205
    assert allowed_radius_m(100, 0) == 100
    assert allowed_radius_m(100, 50) == 150
    assert allowed_radius_m(100, 5000) == 300  # accuracy widens it only so far
    assert allowed_radius_m(500, 0) == 500  # a wide park keeps its own radius
    assert allowed_radius_m(500, 100) == 500


def test_judge():
    here, absent = PlayerRecord(checked_in=True), PlayerRecord(checked_in=False)
    attended, no_show = (Attendance.ATTENDED, None), (Attendance.NO_SHOW, None)

    assert judge({1: here, 2: here, 3: absent}) == {1: attended, 2: attended, 3: no_show}
    # Fewer than two check-ins: the game is taken not to have happened.
    assert judge({1: here, 2: absent}) == {1: (Attendance.VOID, None), 2: (Attendance.VOID, None)}

    def vouched(**changes: int) -> PlayerRecord:
        return PlayerRecord(**({"checked_in": False, "vouches": 2} | changes))

    by_peers = (Attendance.ATTENDED, CheckInMethod.PEER)
    assert judge({1: here, 2: here, 3: vouched()})[3] == by_peers
    assert judge({1: here, 2: here, 3: vouched(vouches=1)})[3] == no_show
    assert judge({1: here, 2: here, 3: vouched(disputes=1)})[3] == no_show
    assert judge({1: here, 2: here, 3: vouched(reliefs_used=1)})[3] == by_peers
    assert judge({1: here, 2: here, 3: vouched(reliefs_used=2)})[3] == no_show


# --- Check-in by position ------------------------------------------------------------


async def test_check_in_by_position(client, signup, host):
    game = await create_game(client, host)
    (player,) = [await signup()]
    await joined_ok(client, game, player)
    await move_start(game, hours_ahead=0.25)

    response = await check_in(client, game, player)
    assert response.status_code == 200, response.text
    assert response.json()["method"] == "GPS"
    again = await check_in(client, game, player, position=M400_AWAY)  # already checked in
    assert again.json() == response.json()

    seen = await sheet(client, game, player)
    assert seen["me"]["checked_in"] is True
    assert [p["checked_in"] for p in seen["players"]] == [False, True]  # host, player
    row = await result(game, player)
    assert row.check_in_method == CheckInMethod.GPS and row.attendance is None


async def test_check_in_window(client, signup, host):
    game = await create_game(client, host)

    await move_start(game, hours_ahead=31 / 60)
    assert (await check_in(client, game, host)).status_code == 422
    await move_start(game, hours_ahead=-31 / 60)
    assert (await check_in(client, game, host)).status_code == 422
    await move_start(game, hours_ahead=-29 / 60)
    assert (await check_in(client, game, host)).status_code == 200


async def test_check_in_range_follows_reported_accuracy(client, signup, host):
    game = await create_game(client, host)
    await move_start(game, hours_ahead=0.1)

    far = await check_in(client, game, host, position=M200_AWAY)
    assert far.status_code == 422
    assert far.json()["detail"].startswith("Too far from the venue: 200 m away, 100 m allowed")
    # Still too far however vague the fix: the radius never grows past 300 m.
    vague = await check_in(client, game, host, position=M400_AWAY | {"accuracy_m": 2000})
    assert vague.status_code == 422
    ok = await check_in(client, game, host, position=M200_AWAY | {"accuracy_m": 120})
    assert ok.status_code == 200


async def test_only_seated_players_check_in(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting, outsider = await signup(), await signup(), await signup()
    await joined_ok(client, game, seated)
    await joined_ok(client, game, waiting)
    await move_start(game, hours_ahead=0.1)

    assert (await check_in(client, game, waiting)).status_code == 403
    assert (await check_in(client, game, outsider)).status_code == 403
    assert (await client.post(f"{API}/games/{game['id']}/check-in", json={})).status_code == 401
    both = await check_in(client, game, seated, position=AT_VENUE, code="x")
    assert both.status_code == 422  # one or the other
    sheet_for_outsider = await client.get(
        f"{API}/games/{game['id']}/attendance", headers=bearer(outsider["access_token"])
    )
    assert sheet_for_outsider.status_code == 403


# --- Check-in by code ----------------------------------------------------------------


async def test_check_in_by_scanning_a_checked_in_players_code(client, signup, host):
    game, (a, b) = await started_game(client, signup, host, 2)

    assert (await code_of(client, game, a)).status_code == 403  # not checked in yet
    await check_in(client, game, a)
    shown = (await code_of(client, game, a)).json()
    expires_in = datetime.fromisoformat(shown["expires_at"]) - datetime.now(UTC)
    assert timedelta(seconds=30) < expires_in <= timedelta(seconds=45)

    response = await check_in(client, game, b, code=shown["code"])
    assert response.status_code == 200, response.text
    assert response.json()["method"] == "QR"
    # A player who came in by code can show one too.
    assert (await code_of(client, game, b)).status_code == 200


async def test_codes_that_are_refused(client, signup, host):
    game, (a, b) = await started_game(client, signup, host, 2)
    other_game, _ = await started_game(client, signup, await signup(), 0)
    await check_in(client, game, a)
    in_a_minute = datetime.now(UTC) + timedelta(minutes=1)

    async def refused(code: str) -> int:
        return (await check_in(client, game, b, code=code)).status_code

    assert await refused("not-a-code") == 422
    assert await refused(b["access_token"]) == 422  # an access token is not a code
    expired = create_check_in_token(game["id"], uid(a), datetime.now(UTC) - timedelta(seconds=1))
    assert await refused(expired) == 422
    assert await refused(create_check_in_token(other_game["id"], uid(a), in_a_minute)) == 422
    # Forged for a player who has not checked in, and one's own.
    assert await refused(create_check_in_token(game["id"], uid(host), in_a_minute)) == 422
    assert await refused(create_check_in_token(game["id"], uid(b), in_a_minute)) == 422


async def test_friends_cannot_check_each_other_in(client, signup, host):
    game = await create_game(client, host, capacity=10)
    a, friend = await signup(), await signup()
    await befriend(a, friend)
    await joined_ok(client, game, a)
    await joined_ok(client, game, friend)
    await move_start(game, hours_ahead=-0.1)
    await check_in(client, game, a)
    code = (await code_of(client, game, a)).json()["code"]

    assert (await check_in(client, game, friend, code=code)).status_code == 403
    assert (await check_in(client, game, host, code=code)).status_code == 200


# --- Vouching ------------------------------------------------------------------------


async def test_two_unrelated_vouches_count_as_attended(client, signup, host):
    game, (a, b, forgot) = await started_game(client, signup, host, 3)
    await check_in(client, game, a)
    await check_in(client, game, b)

    assert (await answer(client, game, a, forgot)).status_code == 204
    assert (await answer(client, game, a, forgot)).status_code == 204  # saying it twice is once
    assert (await answer(client, game, b, forgot)).status_code == 204
    seen = await sheet(client, game, a)
    by_id = {p["user"]["id"]: p for p in seen["players"]}
    assert by_id[uid(forgot)]["my_answer"] is True
    assert by_id[uid(forgot)]["can_answer"] is True
    assert by_id[uid(b)]["can_answer"] is False  # checked in themselves
    assert by_id[uid(a)]["can_answer"] is False

    await end_review(game)
    assert game["id"] in await finalize()
    row = await result(game, forgot)
    assert (row.attendance, row.check_in_method) == (Attendance.ATTENDED, CheckInMethod.PEER)
    assert (await result(game, a)).attendance == Attendance.ATTENDED
    assert (await result(game, host)).attendance == Attendance.NO_SHOW  # the host too
    assert (await client.get(f"{API}/games/{game['id']}")).json()["status"] == "FINISHED"
    assert game["id"] not in await finalize()  # once only

    assert await record(client, a, forgot) == {
        "attended": 1,
        "no_show": 0,
        "late_cancel": 0,
        "left_early": 0,
        "attendance_rate": 1.0,
    }
    assert (await record(client, a, host))["no_show"] == 1
    async with SessionLocal() as session:
        told = await session.scalars(
            select(NotificationOutbox.user_id).where(
                NotificationOutbox.game_id == game["id"],
                NotificationOutbox.kind == NotificationKind.NO_SHOW_RECORDED,
            )
        )
        assert told.all() == [uid(host)]


async def test_a_dispute_cancels_the_vouching(client, signup, host):
    game, (a, b, c, absent) = await started_game(client, signup, host, 4)
    for player in (a, b, c):
        await check_in(client, game, player)
    await answer(client, game, a, absent)
    await answer(client, game, b, absent)

    assert (await answer(client, game, c, absent, attended=False)).status_code == 204
    await end_review(game)
    await finalize()
    assert (await result(game, absent)).attendance == Attendance.NO_SHOW


async def test_changing_an_answer_replaces_it(client, signup, host):
    game, (a, b, absent) = await started_game(client, signup, host, 3)
    await check_in(client, game, a)
    await check_in(client, game, b)
    await answer(client, game, a, absent, attended=False)
    await answer(client, game, a, absent, attended=True)
    await answer(client, game, b, absent)

    await end_review(game)
    await finalize()
    assert (await result(game, absent)).attendance == Attendance.ATTENDED


async def test_who_may_vouch(client, signup, host):
    game = await create_game(client, host, capacity=10)
    a, friend, absent, late = await signup(), await signup(), await signup(), await signup()
    await befriend(a, friend)
    for player in (a, friend, absent, late):
        await joined_ok(client, game, player)
    outsider = await signup()

    await move_start(game, hours_ahead=0.1)
    await check_in(client, game, a)
    assert (await answer(client, game, a, absent)).status_code == 409  # not started yet
    await move_start(game, hours_ahead=-0.1)

    assert (await answer(client, game, a, friend)).status_code == 403  # a friend
    assert (await answer(client, game, absent, late)).status_code == 403  # not checked in
    assert (await answer(client, game, outsider, absent)).status_code == 403
    assert (await answer(client, game, a, a)).status_code == 422
    assert (await answer(client, game, a, outsider)).status_code == 404
    await check_in(client, game, late)
    assert (await answer(client, game, a, late)).status_code == 409  # checked in themselves
    assert (await answer(client, game, a, absent)).status_code == 204

    await end_review(game)
    await finalize()
    assert (await answer(client, game, a, absent)).status_code == 422  # game is finished


async def test_vouching_only_counts_twice_in_ninety_days(client, signup, host):
    forgetful = await signup(nickname="わすれんぼ")
    results = []
    for _ in range(3):
        game, (a, b) = await started_game(client, signup, await signup(), 2)
        async with SessionLocal() as session:  # seat the forgetful player directly
            session.add(Participation(game_id=game["id"], user_id=uid(forgetful), status="JOINED"))
            await session.commit()
        await check_in(client, game, a)
        await check_in(client, game, b)
        await answer(client, game, a, forgetful)
        await answer(client, game, b, forgetful)
        await end_review(game)
        await finalize()
        results.append((await result(game, forgetful)).attendance)

    assert results == [Attendance.ATTENDED, Attendance.ATTENDED, Attendance.NO_SHOW]


async def test_game_with_fewer_than_two_check_ins_is_void(client, signup, host):
    game, (a, b) = await started_game(client, signup, host, 2)
    await check_in(client, game, a)

    await end_review(game)
    await finalize()
    for player in (host, a, b):
        assert (await result(game, player)).attendance == Attendance.VOID
    assert await record(client, a, b) == {
        "attended": 0,
        "no_show": 0,
        "late_cancel": 0,
        "left_early": 0,
        "attendance_rate": None,
    }


async def test_leaving_early_is_recorded_unless_the_host_excuses_it(client, signup, host):
    game, (a, b, c) = await started_game(client, signup, host, 3)
    url = f"{API}/games/{game['id']}/check-in/leave"

    early = await client.post(url, headers=bearer(a["access_token"]), json={"reason": "INJURY"})
    assert early.status_code == 403  # not checked in
    for player in (host, a, b, c):
        await check_in(client, game, player)
    for player in (a, b):
        left = await client.post(
            url, headers=bearer(player["access_token"]), json={"reason": "INJURY"}
        )
        assert left.status_code == 204
    seen = {p["user"]["id"]: p for p in (await sheet(client, game, host))["players"]}
    assert seen[uid(a)]["left_early"] is True
    assert (seen[uid(a)]["leave_reason"], seen[uid(a)]["leave_confirmed"]) == ("INJURY", False)
    assert seen[uid(a)]["can_record_leave"] is True
    assert seen[uid(host)]["can_record_leave"] is False
    # The host is told, once per player.
    assert uid(a) in [
        n.data["user_id"] for n in await inbox(host, NotificationKind.PLAYER_LEFT_EARLY, game)
    ]

    # The host confirms a's injury; b's leave stays as the player reported it.
    assert (await record_leave(client, game, host, a, "INJURY")).status_code == 204
    # The host saw c walk off without a word.
    assert (await record_leave(client, game, host, c, "PERSONAL")).status_code == 204
    # A player's own word does not replace what the host confirmed.
    await client.post(url, headers=bearer(c["access_token"]), json={"reason": "INJURY"})

    await end_review(game)
    await finalize()
    assert (await result(game, a)).attendance == Attendance.ATTENDED
    assert (await result(game, b)).attendance == Attendance.LEFT_EARLY
    row = await result(game, c)
    assert (row.attendance, row.leave_reason) == (Attendance.LEFT_EARLY, "PERSONAL")
    assert await inbox(b, NotificationKind.LEFT_EARLY_RECORDED, game)
    assert not await inbox(a, NotificationKind.LEFT_EARLY_RECORDED, game)
    # It lowers the rate like a late cancellation, and is counted on its own.
    assert await record(client, host, b) == {
        "attended": 0,
        "no_show": 0,
        "late_cancel": 0,
        "left_early": 1,
        "attendance_rate": 0.0,
    }


async def test_only_the_host_records_a_leave_and_can_take_it_back(client, signup, host):
    game, (a, b) = await started_game(client, signup, host, 2)
    await check_in(client, game, host)
    await check_in(client, game, a)

    assert (await record_leave(client, game, a, host, "PERSONAL")).status_code == 403
    assert (await record_leave(client, game, host, host, "INJURY")).status_code == 422
    assert (await record_leave(client, game, host, b, "PERSONAL")).status_code == 409  # no check-in
    stranger = await signup(nickname="部外者")
    assert (await record_leave(client, game, host, stranger, "PERSONAL")).status_code == 404

    assert (await record_leave(client, game, host, a, "PERSONAL")).status_code == 204
    assert (await result(game, a)).left_early_at is not None
    # A mistake: they were only getting water.
    assert (await record_leave(client, game, host, a, None)).status_code == 204
    row = await result(game, a)
    assert (row.left_early_at, row.leave_reason, row.leave_confirmed_by_host) == (None, None, False)

    await end_review(game)
    await finalize()
    assert (await result(game, a)).attendance == Attendance.ATTENDED
    assert (await record_leave(client, game, host, a, "PERSONAL")).status_code == 422  # finished


# --- Late cancellations --------------------------------------------------------------


async def test_leaving_within_three_hours_is_a_late_cancellation(client, signup, host):
    game = await create_game(client, host)
    early, late = await signup(), await signup()
    for player in (early, late):
        await joined_ok(client, game, player)

    await move_start(game, hours_ahead=3.1)
    await leave(client, game, early)
    assert (await result(game, early)).attendance is None

    await move_start(game, hours_ahead=2.9)
    await leave(client, game, late)
    assert (await result(game, late)).attendance == Attendance.LATE_CANCEL
    assert (await record(client, host, late))["late_cancel"] == 1
    # The rate counts it like a no-show.
    assert (await record(client, host, late))["attendance_rate"] == 0.0

    # Coming back clears it: the player is judged on whether they show up.
    await joined_ok(client, game, late)
    assert (await result(game, late)).attendance is None


async def test_waiting_again_keeps_a_late_cancellation(client, signup, host):
    game = await create_game(client, host, capacity=3)
    late, other = await signup(), await signup()
    await joined_ok(client, game, late)
    await joined_ok(client, game, other)
    await move_start(game, hours_ahead=2)
    await leave(client, game, late)
    await joined_ok(client, game, await signup())  # the seat is taken by someone else

    # Back on the waitlist only: the late cancellation stays, and leaving the
    # waitlist again does not lose it.
    (entry,) = await joined_ok(client, game, late)
    assert entry["status"] == "WAITLISTED"
    assert (await result(game, late)).attendance == Attendance.LATE_CANCEL
    await leave(client, game, late)
    assert (await result(game, late)).attendance == Attendance.LATE_CANCEL

    # Seated again from the waitlist: judged on whether they show up.
    await joined_ok(client, game, late)
    await move_start(game, hours_ahead=48)  # far enough out that the seat is given directly
    await leave(client, game, other)
    row = await result(game, late)
    assert (row.status, row.attendance) == ("JOINED", None)


async def test_a_pending_request_keeps_a_late_cancellation(client, signup, host):
    game = await create_game(client, host, capacity=4, join_policy="APPROVAL")
    late = await signup()
    (request,) = await joined_ok(client, game, late)
    assert (await answer_request(client, game, host, request["id"], "approve")).status_code == 204
    await move_start(game, hours_ahead=2)
    await leave(client, game, late)

    (request,) = await joined_ok(client, game, late)
    assert request["status"] == "PENDING"
    assert (await result(game, late)).attendance == Attendance.LATE_CANCEL
    assert (await answer_request(client, game, host, request["id"], "approve")).status_code == 204
    assert (await result(game, late)).attendance is None


async def test_leaving_after_a_blocked_user_joins_is_not_recorded(client, signup, sports):
    blocker, blocked = await signup(), await signup()
    await block(client, blocker, blocked)
    outcomes = []
    for _ in range(3):
        game = await create_game(client, await signup())
        await joined_ok(client, game, blocker)
        await joined_ok(client, game, blocked)
        await move_start(game, hours_ahead=1)
        await leave(client, game, blocker)
        row = await result(game, blocker)
        outcomes.append((row.attendance, row.late_cancel_waived))
        await leave(client, game, blocked)  # free both for the next round

    # Twice in ninety days; after that it is a late cancellation like any other.
    assert outcomes == [(None, True), (None, True), (Attendance.LATE_CANCEL, False)]
    assert (await result(game, blocked)).attendance == Attendance.LATE_CANCEL


async def test_no_waiver_when_the_blocked_user_was_there_first(client, signup, host):
    blocker, blocked = await signup(), await signup()
    await block(client, blocker, blocked)
    game = await create_game(client, host)
    await joined_ok(client, game, blocked)
    await joined_ok(client, game, blocker)  # joined knowing it

    await move_start(game, hours_ahead=1)
    await leave(client, game, blocker)
    assert (await result(game, blocker)).attendance == Attendance.LATE_CANCEL


async def test_cancelled_games_are_never_judged(client, signup, host):
    game, _ = await started_game(client, signup, host, 1)
    async with SessionLocal() as session:
        (await session.get(Game, game["id"])).status = GameStatus.CANCELLED
        await session.commit()

    await end_review(game)
    assert game["id"] not in await finalize()
    assert (await result(game, host)).attendance is None
