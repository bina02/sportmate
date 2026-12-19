"""Deleting one's own account (退会)."""

from sqlalchemy import func, select

from app.core.database import SessionLocal
from app.domain.enums import AuthProvider
from app.models import (
    Block,
    Friendship,
    NotificationOutbox,
    PushSubscription,
    User,
    UserIdentity,
)
from app.services.account_service import DELETED_NICKNAME
from app.services.oauth.providers import ExternalAccount
from tests.conftest import bearer
from tests.test_chat import conversations, messages, open_dm, send
from tests.test_oauth import (  # noqa: F401 (fixture)
    callback,
    fakes,
    new_handle,
    social_signup,
)
from tests.test_participations import (
    create_game,
    game_state,
    join,
    joined_ok,
    roster,
)
from tests.test_social import block, make_friends, request_friend, uid

ME = "/api/v1/users/me"


async def delete_account(client, user: dict, password: str | None = "correct-horse-battery"):
    return await client.request(
        "DELETE", ME, headers=bearer(user["access_token"]), json={"password": password}
    )


async def deleted_ok(client, user: dict, **kwargs) -> None:
    response = await delete_account(client, user, **kwargs)
    assert response.status_code == 204, response.text


async def notifications_of(user: dict, kind: str) -> list[NotificationOutbox]:
    async with SessionLocal() as session:
        rows = await session.scalars(
            select(NotificationOutbox).where(
                NotificationOutbox.user_id == uid(user), NotificationOutbox.kind == kind
            )
        )
        return list(rows)


async def test_wrong_or_missing_password_keeps_the_account(client, signup):
    user = await signup()
    assert (await delete_account(client, user, password="wrong-password")).status_code == 403
    assert (await delete_account(client, user, password=None)).status_code == 403
    me = await client.get(ME, headers=bearer(user["access_token"]))
    assert me.status_code == 200


async def test_deleted_account_cannot_sign_in_and_email_is_free_again(client, signup):
    user = await signup(nickname="やめる人")
    email = user["user"]["email"]
    await deleted_ok(client, user)

    # The token stops working at once, and the password no longer signs in.
    assert (await client.get(ME, headers=bearer(user["access_token"]))).status_code == 401
    login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "correct-horse-battery"}
    )
    assert login.status_code == 401

    # Personal data is gone; the row stays for the records that point at it.
    async with SessionLocal() as session:
        row = await session.get(User, uid(user))
        assert row is not None and row.deleted_at is not None
        assert (row.email, row.password_hash, row.birth_date, row.bio) == (None, None, None, None)
        assert row.nickname == DELETED_NICKNAME
        assert row.handle is None  # free for someone else

    # Signing up again with the same email makes a new, separate account.
    again = await signup(email=email)
    assert again["user"]["id"] != uid(user)


async def test_social_links_are_removed_so_the_same_line_account_can_sign_up_again(
    client,
    fakes,  # noqa: F811
):
    _, line = fakes
    data, subject = await social_signup(client, line, email=None)
    # No password on a LINE-only account: nothing to check.
    await deleted_ok(client, data, password=None)

    async with SessionLocal() as session:
        count = await session.scalar(
            select(func.count()).select_from(UserIdentity).where(UserIdentity.subject == subject)
        )
        assert count == 0

    line.accounts["again"] = ExternalAccount(AuthProvider.LINE, subject, None, False, "x", None)
    r = await callback(client, "line", "again")
    assert r.json()["result"] == "signup_required"


async def test_friends_blocks_and_devices_are_removed(client, signup):
    user, friend, blocked, blocker = [await signup(nickname=f"u{i}") for i in range(4)]
    await make_friends(client, user, friend)
    await block(client, user, blocked)
    await block(client, blocker, user)
    async with SessionLocal() as session:
        session.add(
            PushSubscription(
                user_id=uid(user),
                endpoint=f"https://push.example/{uid(user)}",
                p256dh="k",
                auth="a",
                seen_at=func.now(),
            )
        )
        await session.commit()

    await deleted_ok(client, user)

    async with SessionLocal() as session:
        for column in (Friendship.user_id, Friendship.friend_id, Block.blocker_id):
            count = await session.scalar(
                select(func.count()).select_from(column.table).where(column == uid(user))
            )
            assert count == 0
        # A block on the deleted account stays, for a new account of the same person.
        kept = await session.scalar(
            select(func.count()).select_from(Block).where(Block.blocked_id == uid(user))
        )
        assert kept == 1
        devices = await session.scalar(
            select(func.count())
            .select_from(PushSubscription)
            .where(PushSubscription.user_id == uid(user))
        )
        assert devices == 0

    friends = await client.get(f"{ME}/friends", headers=bearer(friend["access_token"]))
    assert friends.json() == []
    # The account no longer has a profile or turns up in search.
    profile = await client.get(f"/api/v1/users/{uid(user)}", headers=bearer(friend["access_token"]))
    assert profile.status_code == 404
    found = await client.get(
        "/api/v1/users",
        params={"nickname": DELETED_NICKNAME},
        headers=bearer(friend["access_token"]),
    )
    assert all(u["id"] != uid(user) for u in found.json())


async def test_leaving_frees_the_seat_for_the_waitlist(client, signup, sports):
    host = await signup(nickname="ホスト")
    game = await create_game(client, host, capacity=2)
    seated, waiting = await signup(nickname="座る人"), await signup(nickname="待つ人")
    await joined_ok(client, game, seated)
    (entry,) = await joined_ok(client, game, waiting)
    assert entry["status"] == "WAITLISTED"

    await deleted_ok(client, seated)

    joined = {e["user"]["id"] for e in (await roster(client, game))["joined"]}
    assert joined == {uid(host), uid(waiting)}
    assert await game_state(client, game) == (2, "CONFIRMED")
    # No late cancellation is held against an account that no longer exists.
    async with SessionLocal() as session:
        row = await session.get(User, uid(seated))
        assert row is not None and row.deleted_at is not None


async def test_hosted_upcoming_games_are_called_off_and_players_told(client, signup, sports):
    host = await signup(nickname="ホスト")
    game = await create_game(client, host, capacity=3)
    player = await signup(nickname="参加者")
    await joined_ok(client, game, player)

    await deleted_ok(client, host)

    body = (await client.get(f"/api/v1/games/{game['id']}")).json()
    assert body["status"] == "CANCELLED"
    assert body["cancel_reason"] == "HOST_WITHDREW"
    assert body["host"]["nickname"] == DELETED_NICKNAME
    (note,) = await notifications_of(player, "GAME_CANCELLED")
    assert note.data == {"reason": "HOST_WITHDREW"}
    # The game is gone from the list of games to join.
    listed = (await client.get("/api/v1/games")).json()
    assert all(g["id"] != game["id"] for g in listed)


async def test_messages_stay_under_an_anonymous_name(client, signup):
    a, b = await signup(nickname="あや"), await signup(nickname="ぶん")
    await make_friends(client, a, b)
    dm = (await open_dm(client, a, b)).json()["id"]
    assert (await send(client, a, dm, "またね")).status_code == 201

    await deleted_ok(client, a)

    page = (await messages(client, b, dm)).json()
    (message,) = page["messages"] if isinstance(page, dict) else page
    assert message["body"] == "またね"
    assert message["sender"]["nickname"] == DELETED_NICKNAME
    (conversation,) = [c for c in await conversations(client, b) if c["id"] == dm]
    assert conversation["title"] == DELETED_NICKNAME
    assert conversation["can_send"] is False


# --- Blocks and removals follow the person to a new account --------------------------


async def line_again(client, line, subject: str) -> dict:
    """Sign up again with the LINE account of a deleted account."""
    line.accounts["again"] = ExternalAccount(AuthProvider.LINE, subject, None, False, "x", None)
    r = await callback(client, "line", "again")
    assert r.json()["result"] == "signup_required"
    r = await client.post(
        "/api/v1/auth/oauth/signup",
        json={"signup_token": r.json()["signup_token"], "nickname": "新しい人"}
        | {"birth_date": "2000-04-01", "handle": new_handle()},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_a_block_holds_against_the_same_person_signing_up_again(
    client,
    signup,
    sports,
    fakes,  # noqa: F811
):
    _, line = fakes
    blocker = await signup(nickname="ブロックした人")
    old, subject = await social_signup(client, line, email=None)
    await block(client, blocker, old)
    await deleted_ok(client, old, password=None)

    new = await line_again(client, line, subject)
    assert (await request_friend(client, new, blocker)).status_code == 404
    assert (await open_dm(client, new, blocker)).status_code == 404
    profile = await client.get(f"/api/v1/users/{uid(blocker)}", headers=bearer(new["access_token"]))
    assert profile.status_code == 404
    game = await create_game(client, blocker)
    assert (await join(client, game, new)).status_code == 403
    # The blocker sees the new account in their list and can lift the block from there.
    listed = await client.get("/api/v1/blocks", headers=bearer(blocker["access_token"]))
    assert [u["id"] for u in listed.json()] == [uid(new)]
    r = await client.delete(f"/api/v1/blocks/{uid(new)}", headers=bearer(blocker["access_token"]))
    assert r.status_code == 204
    assert (await request_friend(client, new, blocker)).status_code == 201


async def test_a_host_removal_holds_against_the_same_person_signing_up_again(
    client,
    signup,
    sports,
    fakes,  # noqa: F811
):
    _, line = fakes
    host = await signup(nickname="ホスト")
    old, subject = await social_signup(client, line, email=None)
    game = await create_game(client, host)
    (seat,) = await joined_ok(client, game, old)
    r = await client.post(
        f"/api/v1/games/{game['id']}/participations/{seat['id']}/remove",
        headers=bearer(host["access_token"]),
    )
    assert r.status_code == 204
    await deleted_ok(client, old, password=None)

    new = await line_again(client, line, subject)
    again = await join(client, game, new)
    assert again.status_code == 403
    assert again.json()["detail"] == f"Cannot join this game: {uid(new)}"
    # Someone else is not affected, and the person may play in other games.
    assert (await join(client, game, await signup())).status_code == 201
    assert (await join(client, await create_game(client, await signup()), new)).status_code == 201
