"""The notification inbox and live delivery."""

import pytest

from app.core.database import SessionLocal
from app.domain.enums import NotificationKind
from app.domain.notifications import Notification
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.services.attendance_service import AttendanceService
from app.worker import deliver_notifications
from tests.conftest import bearer
from tests.test_attendance import check_in
from tests.test_chat import connect, next_event, running_server
from tests.test_min_players import move_start
from tests.test_participations import answer, befriend, create_game, joined_ok
from tests.test_social import request_friend, uid

API = "/api/v1/notifications"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def inbox(client, user: dict, **params: object) -> list[dict]:
    response = await client.get(API, headers=bearer(user["access_token"]), params=params)
    assert response.status_code == 200, response.text
    return response.json()


async def kinds(client, user: dict) -> list[str]:
    return [n["kind"] for n in await inbox(client, user)]


async def unread(client, user: dict) -> int:
    response = await client.get(f"{API}/unread-count", headers=bearer(user["access_token"]))
    return response.json()["unread_count"]


async def test_inbox_lists_newest_first_and_tracks_unread(client, signup, host):
    a, b, c = await signup(nickname="あや"), await signup(), await signup()
    game = await create_game(client, host, capacity=2)
    await request_friend(client, a, host)
    await request_friend(client, b, host)
    await joined_ok(client, game, c)  # fills the game

    listed = await inbox(client, host)
    assert [n["kind"] for n in listed] == ["GAME_CONFIRMED", "FRIEND_REQUEST", "FRIEND_REQUEST"]
    assert listed[0]["game_title"] == game["title"]
    assert listed[2]["data"] == {"user_id": uid(a), "nickname": "あや"}
    assert listed[2]["game_id"] is None and listed[2]["game_title"] is None
    assert all(n["read_at"] is None for n in listed)
    assert await unread(client, host) == 3

    older = await inbox(client, host, limit=1, before=listed[0]["id"])
    assert [n["id"] for n in older] == [listed[1]["id"]]

    headers = bearer(host["access_token"])
    assert (await client.post(f"{API}/{listed[0]['id']}/read", headers=headers)).status_code == 204
    assert (await client.post(f"{API}/{listed[0]['id']}/read", headers=headers)).status_code == 204
    assert await unread(client, host) == 2
    assert (await inbox(client, host))[0]["read_at"] is not None
    assert (await client.post(f"{API}/read-all", headers=headers)).status_code == 204
    assert await unread(client, host) == 0


async def test_notifications_are_private(client, signup, host):
    other = await signup()
    await request_friend(client, other, host)
    (mine,) = await inbox(client, host)

    stranger = bearer(other["access_token"])
    assert (await client.post(f"{API}/{mine['id']}/read", headers=stranger)).status_code == 404
    assert await unread(client, host) == 1
    assert await inbox(client, other) == []
    assert (await client.get(API)).status_code == 401


async def test_approval_game_tells_host_and_applicants(client, signup, host):
    game = await create_game(client, host, capacity=4, join_policy="APPROVAL")
    a, friend, b, c, d = [
        await signup(nickname=n) for n in ("あや", "とも", "ぶん", "ちか", "でん")
    ]
    await befriend(a, friend)

    (request_a, _) = await joined_ok(client, game, a, [friend])
    (request_b,) = await joined_ok(client, game, b)
    (request_c,) = await joined_ok(client, game, c)
    (request_d,) = await joined_ok(client, game, d)
    asked = [n for n in await inbox(client, host) if n["kind"] == "JOIN_REQUESTED"]
    assert [n["data"] for n in reversed(asked)] == [
        {"user_id": uid(a), "nickname": "あや", "people": 2},
        {"user_id": uid(b), "nickname": "ぶん", "people": 1},
        {"user_id": uid(c), "nickname": "ちか", "people": 1},
        {"user_id": uid(d), "nickname": "でん", "people": 1},
    ]
    (added,) = await inbox(client, friend)
    assert added["kind"] == "ADDED_BY_FRIEND"
    confirm_by = added["data"].pop("confirm_by")
    assert confirm_by is not None  # the friend has to say yes
    assert added["data"] == {"user_id": uid(a), "nickname": "あや", "status": "PENDING"}

    await answer(client, game, host, request_b["id"], "reject")
    assert await kinds(client, b) == ["REQUEST_REJECTED"]
    await answer(client, game, host, request_d["id"], "approve")
    # Approving the pair fills the game: the request still waiting is turned down.
    await answer(client, game, host, request_a["id"], "approve")
    assert await kinds(client, a) == ["GAME_CONFIRMED", "REQUEST_APPROVED"]
    assert await kinds(client, friend) == ["GAME_CONFIRMED", "REQUEST_APPROVED", "ADDED_BY_FRIEND"]
    (turned_down,) = await inbox(client, c)
    assert (turned_down["kind"], turned_down["data"]) == (
        "REQUEST_REJECTED",
        {"reason": "GAME_FULL"},
    )
    assert request_c["status"] == "PENDING"


async def test_free_game_tells_friends_who_were_brought_along(client, signup, host):
    game = await create_game(client, host)
    a, friend = await signup(nickname="あや"), await signup()
    await befriend(a, friend)

    await joined_ok(client, game, a, [friend])
    (added,) = await inbox(client, friend)
    assert added["data"]["status"] == "JOINED"
    assert await inbox(client, a) == []
    assert "JOIN_REQUESTED" not in await kinds(client, host)  # nothing to answer


async def test_check_in_reminder_is_sent_once(client, signup, host):
    game = await create_game(client, host)
    early, player = await signup(), await signup()
    await joined_ok(client, game, early)
    await joined_ok(client, game, player)

    async def remind() -> None:
        async with SessionLocal() as session:
            await _attendance(session).remind_check_in()

    await move_start(game, hours_ahead=1)
    await remind()
    assert "CHECK_IN_OPEN" not in await kinds(client, player)  # not open yet

    await move_start(game, hours_ahead=0.4)
    await check_in(client, game, early)  # already there: needs no reminder
    await remind()
    await remind()
    assert (await kinds(client, player)).count("CHECK_IN_OPEN") == 1
    assert (await kinds(client, host)).count("CHECK_IN_OPEN") == 1
    assert "CHECK_IN_OPEN" not in await kinds(client, early)


def _attendance(session) -> AttendanceService:
    return AttendanceService(
        session,
        GameRepository(session),
        ParticipationRepository(session),
        FriendshipRepository(session),
        AttendanceRepository(session),
        NotificationRepository(session),
    )


async def test_worker_pushes_queued_notifications_to_open_connections(client, signup):
    user, other = await signup(), await signup()
    await deliver_notifications()  # start from an empty queue

    async with running_server() as url:
        ws, ws_other = await connect(url, user), await connect(url, other)
        async with SessionLocal() as session:
            await NotificationRepository(session).enqueue(
                [
                    Notification(
                        user_id=uid(user),
                        kind=NotificationKind.SEAT_OFFERED,
                        game_id=None,
                        dedupe_key=f"test-live:{uid(user)}",
                        data={"expires_at": "2026-12-20T10:00:00+00:00"},
                    )
                ]
            )
            await session.commit()
        (queued,) = await inbox(client, user)  # in the inbox before it is pushed

        await deliver_notifications()
        event = await next_event(ws)
        assert event["type"] == "notification"
        assert event["notification"]["id"] == queued["id"]
        assert event["notification"]["kind"] == "SEAT_OFFERED"
        assert event["notification"]["data"] == {"expires_at": "2026-12-20T10:00:00+00:00"}

        # Delivered once: a second run has nothing to push.
        await deliver_notifications()
        await request_friend(client, other, user)
        await deliver_notifications()
        assert (await next_event(ws))["notification"]["kind"] == "FRIEND_REQUEST"
        await ws.close()
        await ws_other.close()
