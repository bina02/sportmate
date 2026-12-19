"""Friend requests and blocks."""

import asyncio
from datetime import timedelta

from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.enums import NotificationKind
from app.models import NotificationOutbox
from tests.conftest import bearer
from tests.test_games import okinawa_time
from tests.test_participations import create_game, joined_ok, leave

API = "/api/v1"


def uid(account: dict) -> int:
    return account["user"]["id"]


async def request_friend(client, sender: dict, target: dict):
    return await client.post(
        f"{API}/friends/requests",
        headers=bearer(sender["access_token"]),
        json={"user_id": uid(target)},
    )


async def accept(client, user: dict, requester: dict):
    return await client.post(
        f"{API}/friends/requests/{uid(requester)}/accept", headers=bearer(user["access_token"])
    )


async def make_friends(client, a: dict, b: dict) -> None:
    assert (await request_friend(client, a, b)).status_code == 201
    assert (await accept(client, b, a)).status_code == 204


async def block(client, blocker: dict, target: dict):
    return await client.put(f"{API}/blocks/{uid(target)}", headers=bearer(blocker["access_token"]))


async def get(client, user: dict, path: str):
    return await client.get(f"{API}{path}", headers=bearer(user["access_token"]))


async def friend_ids(client, user: dict) -> list[int]:
    return [f["id"] for f in (await get(client, user, "/friends")).json()]


async def notifications(user: dict, kind: NotificationKind) -> list[NotificationOutbox]:
    async with SessionLocal() as session:
        stmt = select(NotificationOutbox).where(
            NotificationOutbox.user_id == uid(user), NotificationOutbox.kind == kind
        )
        return list((await session.scalars(stmt)).all())


# --- Friend requests ----------------------------------------------------------------


async def test_request_and_accept(client, signup):
    a, b = await signup(nickname="あや"), await signup(nickname="ぶん")

    response = await request_friend(client, a, b)
    assert response.status_code == 201
    assert response.json() == {"state": "REQUEST_SENT"}
    assert await friend_ids(client, a) == []  # not friends until accepted

    requests = (await get(client, b, "/friends/requests")).json()
    assert [u["id"] for u in requests["incoming"]] == [uid(a)]
    assert requests["outgoing"] == []
    assert [u["id"] for u in (await get(client, a, "/friends/requests")).json()["outgoing"]] == [
        uid(b)
    ]
    assert (await get(client, a, f"/users/{uid(b)}")).json()["friendship"] == "REQUEST_SENT"
    assert (await get(client, b, f"/users/{uid(a)}")).json()["friendship"] == "REQUEST_RECEIVED"

    assert (await accept(client, b, a)).status_code == 204
    assert await friend_ids(client, a) == [uid(b)]
    assert await friend_ids(client, b) == [uid(a)]
    assert (await get(client, a, f"/users/{uid(b)}")).json()["friendship"] == "FRIENDS"
    assert (await get(client, b, "/friends/requests")).json() == {"incoming": [], "outgoing": []}

    (asked,) = await notifications(b, NotificationKind.FRIEND_REQUEST)
    assert asked.data == {"user_id": uid(a), "nickname": "あや"}
    assert asked.game_id is None
    assert len(await notifications(a, NotificationKind.FRIEND_ACCEPTED)) == 1


async def test_request_rules(client, signup):
    a, b = await signup(), await signup()
    headers = bearer(a["access_token"])

    response = await client.post(f"{API}/friends/requests", headers=headers, json={"user_id": 0})
    assert response.status_code == 404
    assert (await request_friend(client, a, a)).status_code == 422
    assert (await client.post(f"{API}/friends/requests", json={"user_id": 1})).status_code == 401

    assert (await request_friend(client, a, b)).status_code == 201
    assert (await request_friend(client, a, b)).status_code == 409  # already asked
    assert (await accept(client, a, b)).status_code == 404  # only the receiver accepts
    await accept(client, b, a)
    assert (await request_friend(client, a, b)).status_code == 409  # already friends
    assert (await request_friend(client, b, a)).status_code == 409


async def test_crossing_requests_make_friends(client, signup):
    a, b = await signup(), await signup()
    await request_friend(client, a, b)

    response = await request_friend(client, b, a)
    assert response.json() == {"state": "FRIENDS"}
    assert await friend_ids(client, a) == [uid(b)]


async def test_simultaneous_crossing_requests_leave_one_friendship(client, signup):
    a, b = await signup(), await signup()

    first, second = await asyncio.gather(request_friend(client, a, b), request_friend(client, b, a))
    assert {first.status_code, second.status_code} == {201}
    assert sorted([first.json()["state"], second.json()["state"]]) == ["FRIENDS", "REQUEST_SENT"]
    assert await friend_ids(client, a) == [uid(b)]
    assert await friend_ids(client, b) == [uid(a)]


async def test_decline_withdraw_and_ask_again(client, signup):
    a, b = await signup(), await signup()
    requests_url = f"{API}/friends/requests"

    await request_friend(client, a, b)
    declined = await client.delete(f"{requests_url}/{uid(a)}", headers=bearer(b["access_token"]))
    assert declined.status_code == 204
    assert (await get(client, a, "/friends/requests")).json()["outgoing"] == []

    assert (await request_friend(client, a, b)).status_code == 201  # may ask again
    # ...but the second request the same day does not notify again
    assert len(await notifications(b, NotificationKind.FRIEND_REQUEST)) == 1
    withdrawn = await client.delete(f"{requests_url}/{uid(b)}", headers=bearer(a["access_token"]))
    assert withdrawn.status_code == 204
    assert (await get(client, b, "/friends/requests")).json()["incoming"] == []
    again = await client.delete(f"{requests_url}/{uid(b)}", headers=bearer(a["access_token"]))
    assert again.status_code == 404


async def test_unfriend(client, signup):
    a, b = await signup(), await signup()
    await make_friends(client, a, b)

    removed = await client.delete(f"{API}/friends/{uid(a)}", headers=bearer(b["access_token"]))
    assert removed.status_code == 204
    assert await friend_ids(client, a) == []
    again = await client.delete(f"{API}/friends/{uid(a)}", headers=bearer(b["access_token"]))
    assert again.status_code == 404
    # A pending request is not a friendship.
    await request_friend(client, a, b)
    pending = await client.delete(f"{API}/friends/{uid(b)}", headers=bearer(a["access_token"]))
    assert pending.status_code == 404


async def test_search_users_by_nickname(client, signup):
    me = await signup(nickname="さがすひと")
    tag = me["user"]["email"][7:19]  # unique per test run
    found = await signup(nickname=f"けんじ_{tag}")
    hidden = await signup(nickname=f"けんた_{tag}")
    await block(client, hidden, me)

    result = (await get(client, me, f"/users?nickname=_{tag}")).json()
    assert [u["id"] for u in result] == [uid(found)]
    assert (await get(client, me, "/users?nickname=%25%25")).json() == []  # % is literal
    assert (await client.get(f"{API}/users?nickname=x")).status_code == 401


async def test_search_users_by_handle_needs_the_whole_handle(client, signup):
    me, hidden = await signup(), await signup()
    tag = me["user"]["email"][7:19]
    found = await signup(nickname="けんじ", handle=f"kenji_{tag}")
    await block(client, hidden, me)

    result = (await get(client, me, f"/users?handle=@KENJI_{tag}")).json()
    assert result == [
        {"id": uid(found), "nickname": "けんじ", "avatar_url": None, "handle": f"kenji_{tag}"}
    ]
    for miss in (f"kenji_{tag[:-1]}", "kenji", "%25", "not a handle", me["user"]["handle"]):
        assert (await get(client, me, f"/users?handle={miss}")).json() == []
    # A block hides the account in both directions, as in the nickname search.
    assert (await get(client, me, f"/users?handle={hidden['user']['handle']}")).json() == []
    assert (await get(client, hidden, f"/users?handle={me['user']['handle']}")).json() == []

    assert (await get(client, me, "/users")).status_code == 422
    assert (await get(client, me, "/users?handle=a&nickname=a")).status_code == 422
    # The profile shows it too.
    assert (await get(client, me, f"/users/{uid(found)}")).json()["handle"] == f"kenji_{tag}"


# --- Blocks -------------------------------------------------------------------------


async def test_block_ends_friendship_and_hides_profiles(client, signup):
    a, b = await signup(), await signup(nickname="ブロックされる人")
    await make_friends(client, a, b)

    assert (await block(client, a, b)).status_code == 204
    assert (await block(client, a, b)).status_code == 204  # idempotent
    assert await friend_ids(client, a) == []
    assert await friend_ids(client, b) == []
    assert [u["nickname"] for u in (await get(client, a, "/blocks")).json()] == ["ブロックされる人"]
    assert (await get(client, b, "/blocks")).json() == []

    # Neither sees the other's profile, and neither can send a request.
    assert (await get(client, a, f"/users/{uid(b)}")).status_code == 404
    assert (await get(client, b, f"/users/{uid(a)}")).status_code == 404
    assert (await request_friend(client, b, a)).status_code == 404
    assert (await request_friend(client, a, b)).status_code == 404

    unblocked = await client.delete(f"{API}/blocks/{uid(b)}", headers=bearer(a["access_token"]))
    assert unblocked.status_code == 204
    assert (await get(client, b, f"/users/{uid(a)}")).json()["friendship"] == "NONE"
    assert (await request_friend(client, b, a)).status_code == 201


async def test_block_drops_pending_request(client, signup):
    a, b = await signup(), await signup()
    await request_friend(client, a, b)

    await block(client, b, a)
    assert (await get(client, a, "/friends/requests")).json()["outgoing"] == []
    assert (await accept(client, b, a)).status_code == 404


async def test_block_rules(client, signup):
    a = await signup()
    assert (await block(client, a, a)).status_code == 422
    missing = await client.put(f"{API}/blocks/0", headers=bearer(a["access_token"]))
    assert missing.status_code == 404
    assert (await client.put(f"{API}/blocks/1")).status_code == 401


async def test_blocked_hosts_games_leave_the_list(client, signup, sports):
    host, viewer = await signup(), await signup()
    # A day of its own, so the list holds this test's game however many others exist.
    start = okinawa_time(40, 9)
    game = await create_game(
        client,
        host,
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
    )

    async def listed(user: dict | None) -> bool:
        headers = bearer(user["access_token"]) if user else {}
        day = start.date().isoformat()
        response = await client.get(
            f"{API}/games?limit=100&date_from={day}&date_to={day}", headers=headers
        )
        return game["id"] in [g["id"] for g in response.json()]

    assert await listed(viewer)
    await block(client, viewer, host)
    assert not await listed(viewer)
    assert await listed(host)
    assert await listed(None)
    # The game itself stays reachable; blocking does not keep anyone out.
    assert (await get(client, viewer, f"/games/{game['id']}")).status_code == 200


async def test_game_warns_when_a_blocked_user_is_in_it(client, signup, sports):
    host, blocker, blocked = await signup(), await signup(), await signup()
    game = await create_game(client, host, capacity=5)
    await block(client, blocker, blocked)

    async def warned(user: dict) -> bool:
        return (await get(client, user, f"/games/{game['id']}")).json()["blocked_user_joined"]

    assert not await warned(blocker)
    await joined_ok(client, game, blocked)
    assert await warned(blocker)
    assert not await warned(blocked)  # the blocked player is shown nothing
    assert not (await client.get(f"{API}/games/{game['id']}")).json()["blocked_user_joined"]

    # The blocker may still join. Nobody is notified: they joined knowing it.
    await joined_ok(client, game, blocker)
    assert await notifications(blocker, NotificationKind.BLOCKED_USER_JOINED) == []


async def test_blocker_is_told_when_a_blocked_user_joins_later(client, signup, sports):
    host, blocker, blocked = await signup(), await signup(), await signup()
    game = await create_game(client, host, capacity=5)
    await block(client, blocker, blocked)
    await joined_ok(client, game, blocker)

    await joined_ok(client, game, blocked)
    (notice,) = await notifications(blocker, NotificationKind.BLOCKED_USER_JOINED)
    assert notice.game_id == game["id"]
    assert await notifications(blocked, NotificationKind.BLOCKED_USER_JOINED) == []

    # Leaving and coming back does not notify a second time.
    await leave(client, game, blocked)
    await joined_ok(client, game, blocked)
    assert len(await notifications(blocker, NotificationKind.BLOCKED_USER_JOINED)) == 1


async def test_friends_filter_lists_games_friends_host_or_joined(client, signup, sports):
    me, friend, stranger = await signup(), await signup(), await signup()
    await make_friends(client, me, friend)
    hosted_by_friend = await create_game(client, friend)
    later = okinawa_time(8, 19)
    joined_by_friend = await create_game(
        client,
        stranger,
        starts_at=later.isoformat(),
        ends_at=(later + timedelta(hours=2)).isoformat(),
    )
    await joined_ok(client, joined_by_friend, friend)
    other = await create_game(client, await signup())

    response = await get(client, me, "/games?friends=true&limit=100")
    ids = [g["id"] for g in response.json()]
    assert hosted_by_friend["id"] in ids
    assert joined_by_friend["id"] in ids
    assert other["id"] not in ids
    assert (await client.get(f"{API}/games?friends=true")).status_code == 401
