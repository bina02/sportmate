"""Handing a game over to another seated player."""

import asyncio

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.domain.enums import HostTransferStatus, NotificationKind
from app.models import HostTransfer, NotificationOutbox
from tests.conftest import bearer
from tests.test_min_players import move_start
from tests.test_participations import answer, create_game, join, joined_ok, leave, roster
from tests.test_social import uid

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


def url(game: dict, action: str = "") -> str:
    return f"{API}/games/{game['id']}/host-transfer{action}"


async def ask(client, game: dict, host: dict, target: dict):
    return await client.post(
        url(game), headers=bearer(host["access_token"]), json={"user_id": uid(target)}
    )


async def act(client, game: dict, user: dict, action: str):
    return await client.post(url(game, f"/{action}"), headers=bearer(user["access_token"]))


async def pending(client, game: dict, viewer: dict) -> dict | None:
    response = await client.get(url(game), headers=bearer(viewer["access_token"]))
    assert response.status_code == 200, response.text
    return response.json()


async def host_id(client, game: dict) -> int:
    return (await client.get(f"{API}/games/{game['id']}")).json()["host"]["id"]


async def statuses(game: dict) -> list[HostTransferStatus]:
    async with SessionLocal() as session:
        stmt = select(HostTransfer.status).where(HostTransfer.game_id == game["id"])
        return list((await session.scalars(stmt.order_by(HostTransfer.id))).all())


async def kinds(user: dict, game: dict) -> list[str]:
    async with SessionLocal() as session:
        stmt = select(NotificationOutbox.kind).where(
            NotificationOutbox.user_id == uid(user),
            NotificationOutbox.game_id == game["id"],
            NotificationOutbox.kind.like("HOST_TRANSFER%"),
        )
        return list((await session.scalars(stmt.order_by(NotificationOutbox.id))).all())


async def test_host_changes_only_when_the_player_accepts(client, signup, host):
    game = await create_game(client, host)
    player, other = await signup(nickname="つぎのホスト"), await signup()
    await joined_ok(client, game, player)
    await joined_ok(client, game, other)

    response = await ask(client, game, host, player)
    assert response.status_code == 201, response.text
    assert response.json()["to_user"]["nickname"] == "つぎのホスト"
    assert await host_id(client, game) == uid(host)  # nothing has changed yet
    assert (await pending(client, game, host))["to_user"]["id"] == uid(player)
    assert (await pending(client, game, player))["from_user_id"] == uid(host)
    assert await pending(client, game, other) is None  # not their business

    assert (await act(client, game, player, "accept")).status_code == 204
    assert await host_id(client, game) == uid(player)
    assert await pending(client, game, player) is None
    assert await kinds(player, game) == [NotificationKind.HOST_TRANSFER_REQUESTED]
    assert await kinds(host, game) == [NotificationKind.HOST_TRANSFER_ACCEPTED]

    # The former host is an ordinary player: still seated, listed after the new host.
    seen = await roster(client, game, player)
    assert [p["user"]["id"] for p in seen["joined"]][0] == uid(player)
    assert uid(host) in [p["user"]["id"] for p in seen["joined"]]
    assert (await client.get(f"{API}/games/{game['id']}")).json()["current_count"] == 3


async def test_roles_follow_the_new_host(client, signup, host):
    game = await create_game(client, host, join_policy="APPROVAL")
    player, applicant = await signup(), await signup()
    (request,) = await joined_ok(client, game, player)
    await answer(client, game, host, request["id"], "approve")
    await ask(client, game, host, player)
    await act(client, game, player, "accept")
    (request,) = await joined_ok(client, game, applicant)

    # Requests are now answered by the new host, and the old one may leave.
    assert (await answer(client, game, host, request["id"], "approve")).status_code == 403
    assert (await answer(client, game, player, request["id"], "approve")).status_code == 204
    assert (await leave(client, game, player)).status_code == 409  # the host cannot leave
    assert (await leave(client, game, host)).status_code == 204
    assert (await ask(client, game, host, applicant)).status_code == 403


async def test_decline_and_withdraw(client, signup, host):
    game = await create_game(client, host)
    a, b = await signup(), await signup()
    await joined_ok(client, game, a)
    await joined_ok(client, game, b)

    await ask(client, game, host, a)
    assert (await ask(client, game, host, b)).status_code == 409  # one request at a time
    assert (await act(client, game, b, "accept")).status_code == 403
    assert (await act(client, game, a, "decline")).status_code == 204
    assert await kinds(host, game) == [NotificationKind.HOST_TRANSFER_DECLINED]

    await ask(client, game, host, b)
    withdrawn = await client.delete(url(game), headers=bearer(host["access_token"]))
    assert withdrawn.status_code == 204
    assert (await act(client, game, b, "accept")).status_code == 404
    assert await host_id(client, game) == uid(host)
    assert await statuses(game) == [HostTransferStatus.DECLINED, HostTransferStatus.CANCELLED]


async def test_who_can_be_asked(client, signup, host):
    game = await create_game(client, host, capacity=2)
    seated, waiting, outsider = await signup(), await signup(), await signup()
    await joined_ok(client, game, seated)
    await joined_ok(client, game, waiting)

    assert (await ask(client, game, host, waiting)).status_code == 422  # not seated
    assert (await ask(client, game, host, outsider)).status_code == 422
    assert (await ask(client, game, host, host)).status_code == 422
    assert (await ask(client, game, seated, waiting)).status_code == 403  # not the host
    assert (await client.post(url(game), json={"user_id": 1})).status_code == 401
    missing = await client.post(
        f"{API}/games/0/host-transfer", headers=bearer(host["access_token"]), json={"user_id": 1}
    )
    assert missing.status_code == 404


async def test_request_lapses_when_the_player_leaves(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    await ask(client, game, host, player)

    await leave(client, game, player)
    assert await pending(client, game, host) is None
    assert await statuses(game) == [HostTransferStatus.CANCELLED]
    await join(client, game, player)
    assert (await act(client, game, player, "accept")).status_code == 404


async def test_no_change_of_host_once_the_game_has_started(client, signup, host):
    game = await create_game(client, host)
    player = await signup()
    await joined_ok(client, game, player)
    await ask(client, game, host, player)

    await move_start(game, hours_ahead=-0.1)
    assert (await act(client, game, player, "accept")).status_code == 409
    assert (await ask(client, game, host, player)).status_code == 409
    assert await host_id(client, game) == uid(host)


async def test_accepting_and_leaving_at_once_never_leaves_a_host_outside_the_game(
    client, signup, host
):
    for _ in range(5):
        game = await create_game(client, host)
        player = await signup()
        await joined_ok(client, game, player)
        await ask(client, game, host, player)

        accepted, left = await asyncio.gather(
            act(client, game, player, "accept"), leave(client, game, player)
        )
        seated = [p["user"]["id"] for p in (await roster(client, game))["joined"]]
        if accepted.status_code == 204:
            # They became the host first, and a host cannot leave.
            assert left.status_code == 409
            assert await host_id(client, game) == uid(player)
        else:
            assert (accepted.status_code, left.status_code) in {(404, 204), (422, 204)}
            assert await host_id(client, game) == uid(host)
        assert await host_id(client, game) in seated
        await leave(client, game, host)  # frees the host's time for the next round
