"""Direct messages, game chats and live delivery over the WebSocket."""

import asyncio
import json
import socket
from contextlib import asynccontextmanager

import pytest
import uvicorn
import websockets
from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.core.redis import redis_client
from app.main import app
from app.models import Conversation
from app.realtime.hub import ConnectionHub, RedisEventPublisher
from tests.conftest import bearer
from tests.test_min_players import move_start
from tests.test_participations import create_game, joined_ok, leave
from tests.test_social import block, make_friends, uid

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def open_dm(client, user: dict, other: dict):
    return await client.post(
        f"{API}/conversations/dm",
        headers=bearer(user["access_token"]),
        json={"user_id": uid(other)},
    )


async def game_chat(client, user: dict, game: dict):
    return await client.get(
        f"{API}/games/{game['id']}/conversation", headers=bearer(user["access_token"])
    )


async def send(client, user: dict, conversation_id: int, body: str = "こんにちは"):
    return await client.post(
        f"{API}/conversations/{conversation_id}/messages",
        headers=bearer(user["access_token"]),
        json={"body": body},
    )


async def messages(client, user: dict, conversation_id: int, **params: object):
    return await client.get(
        f"{API}/conversations/{conversation_id}/messages",
        headers=bearer(user["access_token"]),
        params=params,
    )


async def conversations(client, user: dict) -> list[dict]:
    response = await client.get(f"{API}/conversations", headers=bearer(user["access_token"]))
    assert response.status_code == 200, response.text
    return response.json()


async def unread(client, user: dict) -> int:
    response = await client.get(
        f"{API}/conversations/unread-count", headers=bearer(user["access_token"])
    )
    return response.json()["unread_count"]


async def friends(client, signup) -> tuple[dict, dict, int]:
    a, b = await signup(nickname="あや"), await signup(nickname="ぶん")
    await make_friends(client, a, b)
    return a, b, (await open_dm(client, a, b)).json()["id"]


# --- Direct messages -----------------------------------------------------------------


async def test_friends_exchange_direct_messages(client, signup):
    a, b, dm = await friends(client, signup)
    assert (await open_dm(client, b, a)).json()["id"] == dm  # one DM per pair

    sent = await send(client, a, dm, "  土曜あいてる？  ")
    assert sent.status_code == 201, sent.text
    assert sent.json()["body"] == "土曜あいてる？"
    assert sent.json()["sender"]["nickname"] == "あや"
    await send(client, b, dm, "あいてるよ")

    page = (await messages(client, b, dm)).json()
    assert [m["body"] for m in page] == ["土曜あいてる？", "あいてるよ"]

    (listed,) = await conversations(client, a)
    assert (listed["type"], listed["title"], listed["can_send"]) == ("DM", "ぶん", True)
    assert listed["other"]["age_group"] == "ADULT"
    assert (listed["sport"], listed["cover_url"]) == (None, None)
    assert listed["last_message"]["body"] == "あいてるよ"
    assert listed["unread_count"] == 1
    # Replying marks what came before as read.
    assert (await conversations(client, b))[0]["unread_count"] == 0


async def test_unread_counts_and_read_marker(client, signup):
    a, b, dm = await friends(client, signup)
    first = (await send(client, a, dm, "1")).json()
    await send(client, a, dm, "2")
    await send(client, a, dm, "3")
    assert await unread(client, b) == 3
    assert await unread(client, a) == 0  # your own messages are never unread

    url = f"{API}/conversations/{dm}/read"
    headers = bearer(b["access_token"])
    marked = await client.post(url, headers=headers, json={"message_id": first["id"]})
    assert marked.status_code == 204
    assert await unread(client, b) == 2
    await client.post(url, headers=headers, json={})  # everything so far
    assert await unread(client, b) == 0
    # The marker never moves back.
    await client.post(url, headers=headers, json={"message_id": first["id"]})
    assert await unread(client, b) == 0


async def list_unread(client, user: dict) -> int:
    return sum(c["unread_count"] for c in await conversations(client, user))


async def test_unread_total_matches_the_conversation_list(client, signup, host):
    """The badge's single aggregate counts exactly what the list shows."""
    a, b, dm = await friends(client, signup)
    game = await create_game(client, host, capacity=3)
    await joined_ok(client, game, a)
    waiting = await signup()
    await joined_ok(client, game, b)
    await joined_ok(client, game, waiting)  # on the waitlist: not in the chat
    cid = (await game_chat(client, host, game)).json()["id"]

    async def check() -> None:
        for user in (a, b, host, waiting):
            assert await unread(client, user) == await list_unread(client, user)

    await check()
    await send(client, a, dm, "1")
    await send(client, a, dm, "2")
    await send(client, host, cid, "集合は18:45")
    await send(client, b, cid, "了解")
    await check()
    # b's reply marked the game chat read; a has the host's and b's messages.
    assert (await unread(client, b), await unread(client, a)) == (2, 2)

    await client.post(f"{API}/conversations/{dm}/read", headers=bearer(b["access_token"]), json={})
    await check()
    await block(client, b, a)  # a block closes the DM for writing but keeps it listed
    await send(client, host, cid, "雨天決行")
    await check()

    await move_start(game, hours_ahead=-3)
    assert (await leave_chat(client, a, cid)).status_code == 204
    await check()
    await move_start(game, hours_ahead=-(7 * 24 + 3))  # out of the list
    await check()
    assert await unread(client, host) == 0


async def test_messages_page_backwards(client, signup):
    a, b, dm = await friends(client, signup)
    ids = [(await send(client, a, dm, str(i))).json()["id"] for i in range(5)]

    newest = (await messages(client, b, dm, limit=2)).json()
    assert [m["id"] for m in newest] == ids[3:]
    older = (await messages(client, b, dm, limit=2, before=newest[0]["id"])).json()
    assert [m["id"] for m in older] == ids[1:3]


async def test_dm_rules(client, signup):
    a, b, dm = await friends(client, signup)
    stranger = await signup()

    assert (await open_dm(client, a, stranger)).status_code == 403  # not friends
    assert (await open_dm(client, a, a)).status_code == 422
    assert (await client.post(f"{API}/conversations/dm", json={"user_id": 1})).status_code == 401
    assert (await send(client, stranger, dm)).status_code == 403
    assert (await messages(client, stranger, dm)).status_code == 403
    assert (await send(client, a, dm, "   ")).status_code == 422
    assert (await send(client, a, dm, "x" * 2001)).status_code == 422
    assert (await send(client, a, 0)).status_code == 404
    assert await conversations(client, stranger) == []


async def test_two_first_messages_at_once_share_one_conversation(client, signup):
    a, b = await signup(), await signup()
    await make_friends(client, a, b)

    first, second = await asyncio.gather(open_dm(client, a, b), open_dm(client, b, a))
    assert first.json()["id"] == second.json()["id"]
    async with SessionLocal() as session:
        key = f"{min(uid(a), uid(b))}:{max(uid(a), uid(b))}"
        count = select(func.count()).select_from(Conversation).where(Conversation.dm_key == key)
        assert await session.scalar(count) == 1


async def test_unfriending_or_blocking_closes_the_dm_for_writing(client, signup):
    a, b, dm = await friends(client, signup)
    await send(client, a, dm, "またね")

    await block(client, b, a)
    assert (await send(client, a, dm)).status_code == 403
    assert (await send(client, b, dm)).status_code == 403
    assert (await open_dm(client, a, b)).status_code == 404  # looks like no such user
    # What was said stays readable, and the list shows the DM as closed.
    assert [m["body"] for m in (await messages(client, a, dm)).json()] == ["またね"]
    assert (await conversations(client, a))[0]["can_send"] is False


# --- Game chat -----------------------------------------------------------------------


async def test_game_chat_is_for_seated_players(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting, outsider = await signup(), await signup(), await signup()
    await joined_ok(client, game, seated)
    await joined_ok(client, game, waiting)

    chat = await game_chat(client, host, game)
    assert chat.status_code == 200, chat.text
    assert (chat.json()["type"], chat.json()["title"]) == ("GAME", game["title"])
    cid = chat.json()["id"]
    assert (await game_chat(client, seated, game)).json()["id"] == cid

    assert (await send(client, host, cid, "ビブス持っていきます")).status_code == 201
    assert (await send(client, seated, cid, "ありがとうございます")).status_code == 201
    assert len((await messages(client, seated, cid)).json()) == 2
    [listed] = await conversations(client, seated)
    assert listed["id"] == cid
    # The list shows the game's picture: the host's photo, else the sport's preset one.
    assert listed["sport"] == game["sport"]
    assert listed["cover_url"] is None

    for other in (waiting, outsider):
        assert (await game_chat(client, other, game)).status_code == 403
        assert (await messages(client, other, cid)).status_code == 403
        assert (await send(client, other, cid)).status_code == 403
        assert await conversations(client, other) == []


async def test_chat_membership_follows_the_seat(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting = await signup(), await signup()
    await joined_ok(client, game, seated)
    await joined_ok(client, game, waiting)
    cid = (await game_chat(client, host, game)).json()["id"]
    await send(client, host, cid, "集合は18:45です")

    await leave(client, game, seated)  # the waiting player is seated in their place
    assert (await messages(client, seated, cid)).status_code == 403
    assert await conversations(client, seated) == []
    # A player who gets in sees what was said before.
    assert [m["body"] for m in (await messages(client, waiting, cid)).json()] == ["集合は18:45です"]


async def test_game_chat_is_read_only_a_week_after_the_game(client, signup, host):
    game = await create_game(client, host)
    cid = (await game_chat(client, host, game)).json()["id"]
    await send(client, host, cid, "おつかれさまでした")

    await move_start(game, hours_ahead=-(6 * 24))
    assert (await send(client, host, cid)).status_code == 201
    assert (await game_chat(client, host, game)).json()["can_send"] is True

    await move_start(game, hours_ahead=-(7 * 24 + 3))  # ended 7 days and 1 hour ago
    assert (await send(client, host, cid)).status_code == 409
    assert (await game_chat(client, host, game)).json()["can_send"] is False
    assert len((await messages(client, host, cid)).json()) == 2  # still readable
    assert await conversations(client, host) == []  # but no longer in the list


async def leave_chat(client, user: dict, conversation_id: int):
    return await client.post(
        f"{API}/conversations/{conversation_id}/leave", headers=bearer(user["access_token"])
    )


async def test_leaving_the_chat_of_a_game_that_is_over(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    cid = (await game_chat(client, host, game)).json()["id"]
    await send(client, host, cid, "明日はよろしく")
    [listed] = await conversations(client, player)
    assert listed["can_leave"] is False

    # Before the game the way out is cancelling the participation.
    assert (await leave_chat(client, player, cid)).status_code == 409

    await move_start(game, hours_ahead=-3)  # ended an hour ago
    [listed] = await conversations(client, player)
    assert listed["can_leave"] is True
    assert (await game_chat(client, player, game)).json()["can_leave"] is True
    await send(client, host, cid, "おつかれさまでした")
    assert await unread(client, player) == 2

    assert (await leave_chat(client, player, cid)).status_code == 204
    assert (await leave_chat(client, player, cid)).status_code == 204  # twice is once
    assert await conversations(client, player) == []
    assert await unread(client, player) == 0
    response = await game_chat(client, player, game)
    assert (response.status_code, response.json()["detail"]) == (403, "You left this chat")
    assert (await messages(client, player, cid)).status_code == 403
    assert (await send(client, player, cid)).status_code == 403

    # The others carry on without them.
    assert len(await conversations(client, host)) == 1
    assert (await send(client, host, cid, "また来週!")).status_code == 201


async def test_leaving_the_chat_of_a_cancelled_game(client, signup, host):
    game = await create_game(client, host)
    player, outsider = await signup(), await signup()
    await joined_ok(client, game, player)
    cid = (await game_chat(client, host, game)).json()["id"]
    response = await client.post(
        f"{API}/games/{game['id']}/cancel", headers=bearer(host["access_token"]), json={}
    )
    assert response.status_code == 204, response.text

    [listed] = await conversations(client, player)
    assert (listed["can_leave"], listed["game_status"]) == (True, "CANCELLED")
    assert (await leave_chat(client, outsider, cid)).status_code == 403
    assert (await leave_chat(client, player, cid)).status_code == 204
    assert await conversations(client, player) == []


async def test_only_game_chats_can_be_left(client, signup):
    a, _, dm = await friends(client, signup)
    assert (await leave_chat(client, a, dm)).status_code == 422
    assert (await leave_chat(client, a, 999999999)).status_code == 404


async def test_a_player_who_left_gets_no_more_messages(client, signup, host):
    game = await create_game(client, host)
    stays, goes = await signup(), await signup()
    for player in (stays, goes):
        await joined_ok(client, game, player)
    cid = (await game_chat(client, host, game)).json()["id"]
    await move_start(game, hours_ahead=-3)
    assert (await leave_chat(client, goes, cid)).status_code == 204

    async with running_server() as url:
        ws_stays, ws_goes = await connect(url, stays), await connect(url, goes)
        await send(client, host, cid, "写真を共有します")
        assert (await next_event(ws_stays))["message"]["body"] == "写真を共有します"
        assert await nothing_arrives(ws_goes)
        for ws in (ws_stays, ws_goes):
            await ws.close()


async def test_messages_from_blocked_players_are_marked(client, signup, host):
    game = await create_game(client, host)
    blocker, blocked = await signup(), await signup()
    await joined_ok(client, game, blocker)
    await joined_ok(client, game, blocked)
    await block(client, blocker, blocked)
    cid = (await game_chat(client, host, game)).json()["id"]
    await send(client, blocked, cid, "よろしくお願いします")

    assert (await messages(client, blocker, cid)).json()[0]["sender_blocked"] is True
    assert (await messages(client, host, cid)).json()[0]["sender_blocked"] is False
    assert (await messages(client, blocked, cid)).json()[0]["sender_blocked"] is False


# --- Live delivery -------------------------------------------------------------------


@asynccontextmanager
async def running_server():
    """The app on a real port, in this event loop, so a WebSocket client can connect."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.02)
    try:
        yield f"ws://127.0.0.1:{port}{API}/ws"
    finally:
        server.should_exit = True
        await task


async def connect(url: str, user: dict):
    ws = await websockets.connect(url)
    await ws.send(json.dumps({"type": "auth", "token": user["access_token"]}))
    assert json.loads(await ws.recv()) == {"type": "ready"}
    return ws


async def next_event(ws, timeout: float = 3) -> dict:
    return json.loads(await asyncio.wait_for(ws.recv(), timeout))


async def nothing_arrives(ws, within: float = 0.3) -> bool:
    try:
        await asyncio.wait_for(ws.recv(), within)
    except TimeoutError:
        return True
    return False


async def test_messages_reach_online_members_over_the_websocket(client, signup, host):
    a, b, dm = await friends(client, signup)
    game = await create_game(client, host)
    for player in (a, b):
        await joined_ok(client, game, player)
    outsider = await signup()
    cid = (await game_chat(client, host, game)).json()["id"]

    async with running_server() as url:
        ws_a, ws_b, ws_out = [await connect(url, u) for u in (a, b, outsider)]
        ws_b_second_tab = await connect(url, b)

        await send(client, a, dm, "聞こえる？")
        event = await next_event(ws_b)
        assert event["type"] == "message"
        assert event["conversation_id"] == dm
        assert event["message"]["body"] == "聞こえる？"
        assert event["message"]["sender"]["id"] == uid(a)
        assert (await next_event(ws_b_second_tab))["message"]["body"] == "聞こえる？"
        assert await nothing_arrives(ws_a)  # the sender already has it from the response
        assert await nothing_arrives(ws_out)

        await send(client, host, cid, "明日はよろしく")
        for ws in (ws_a, ws_b):
            event = await next_event(ws)
            assert (event["conversation_type"], event["game_id"]) == ("GAME", game["id"])
        assert await nothing_arrives(ws_out)

        await ws_a.send("ping")
        assert await asyncio.wait_for(ws_a.recv(), 3) == "pong"
        for ws in (ws_a, ws_b, ws_out, ws_b_second_tab):
            await ws.close()


async def test_blocked_senders_messages_arrive_marked(client, signup, host):
    game = await create_game(client, host)
    blocker, blocked = await signup(), await signup()
    for player in (blocker, blocked):
        await joined_ok(client, game, player)
    await block(client, blocker, blocked)
    cid = (await game_chat(client, host, game)).json()["id"]

    async with running_server() as url:
        ws_blocker, ws_host = await connect(url, blocker), await connect(url, host)
        await send(client, blocked, cid)
        assert (await next_event(ws_blocker))["message"]["sender_blocked"] is True
        assert (await next_event(ws_host))["message"]["sender_blocked"] is False
        await ws_blocker.close()
        await ws_host.close()


async def test_websocket_requires_a_valid_token_first(client, signup):
    async with running_server() as url:
        for first_frame in ('{"type": "auth", "token": "nope"}', '{"type": "hello"}', "not json"):
            ws = await websockets.connect(url)
            await ws.send(first_frame)
            with pytest.raises(websockets.ConnectionClosed) as closed:
                await asyncio.wait_for(ws.recv(), 3)
            assert closed.value.rcvd.code == 4401


async def test_hub_delivers_across_processes_and_survives_dead_sockets():
    """Two hubs stand in for two API processes; both hold a socket of the same user."""

    class FakeSocket:
        def __init__(self, broken: bool = False) -> None:
            self.broken, self.received = broken, []

        async def send_text(self, payload: str) -> None:
            if self.broken:
                raise RuntimeError("socket closed")
            self.received.append(json.loads(payload))

    hub_one, hub_two = ConnectionHub(redis_client), ConnectionHub(redis_client)
    await hub_one.start()
    await hub_two.start()
    await asyncio.sleep(0.1)  # both listeners are subscribed
    try:
        user_id = 987_654_321
        dead, one, two = FakeSocket(broken=True), FakeSocket(), FakeSocket()
        await hub_one.connect(user_id, dead)
        await hub_one.connect(user_id, one)
        await hub_two.connect(user_id, two)
        await asyncio.sleep(0.1)

        await RedisEventPublisher(redis_client).publish([user_id], {"type": "message", "n": 1})
        await asyncio.sleep(0.3)
        assert one.received == two.received == [{"type": "message", "n": 1}]

        await hub_two.disconnect(user_id, two)
        await asyncio.sleep(0.1)
        await RedisEventPublisher(redis_client).publish([user_id], {"type": "message", "n": 2})
        await asyncio.sleep(0.3)
        assert [e["n"] for e in one.received] == [1, 2]
        assert [e["n"] for e in two.received] == [1]
    finally:
        await hub_one.stop()
        await hub_two.stop()
