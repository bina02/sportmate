"""Rules against misuse of applying together: consent, group size, removal, blocks, limits."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.redis import redis_client
from app.domain.abuse import group_limit
from app.domain.enums import Attendance, NotificationKind, ParticipationStatus
from app.models import Participation
from app.repositories.attendance_repository import AttendanceRepository
from app.repositories.block_repository import BlockRepository
from app.repositories.capacity_guard import build_capacity_guard
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.host_transfer_repository import HostTransferRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.services.participation_service import ParticipationService
from tests.conftest import bearer
from tests.test_games import okinawa_time
from tests.test_min_players import move_start
from tests.test_participations import (
    befriend,
    create_game,
    game_state,
    join,
    joined_ok,
    leave,
    roster,
    roster_url,
)
from tests.test_waitlist import my_entry, queued, seats, uid

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


@pytest.fixture
def players(signup):
    async def _players(n: int) -> list[dict]:
        return [await signup(nickname=f"プレイヤー{i}") for i in range(n)]

    return _players


def on_day(days_ahead: int) -> dict:
    """Start and end of a game on another day, so the player's games do not overlap."""
    starts = okinawa_time(days_ahead, 19)
    return {
        "starts_at": starts.isoformat(),
        "ends_at": (starts + timedelta(hours=2)).isoformat(),
    }


async def confirm(client, game: dict, player: dict):
    return await client.post(
        f"{roster_url(game)}/me/confirm", headers=bearer(player["access_token"])
    )


async def remove(client, game: dict, actor: dict, participation_id: int):
    return await client.post(
        f"{roster_url(game)}/{participation_id}/remove", headers=bearer(actor["access_token"])
    )


async def block(client, blocker: dict, target: dict) -> None:
    response = await client.put(
        f"{API}/blocks/{uid(target)}", headers=bearer(blocker["access_token"])
    )
    assert response.status_code == 204, response.text


async def row_of(game: dict, player: dict) -> Participation:
    async with SessionLocal() as session:
        return await session.scalar(
            select(Participation).where(
                Participation.game_id == game["id"], Participation.user_id == uid(player)
            )
        )


async def expire_invitations() -> int:
    async with SessionLocal() as session:
        service = ParticipationService(
            session,
            GameRepository(session),
            ParticipationRepository(session),
            FriendshipRepository(session),
            ScheduleRepository(session),
            SeatOfferRepository(session),
            NotificationRepository(session),
            AttendanceRepository(session),
            HostTransferRepository(session),
            BlockRepository(session),
            build_capacity_guard(get_settings().capacity_guard, session, redis_client),
        )
        return await service.expire_invitations()


async def let_invitations_run_out(game: dict) -> None:
    async with SessionLocal() as session:
        await session.execute(
            update(Participation)
            .where(Participation.game_id == game["id"], Participation.confirm_by.is_not(None))
            .values(confirm_by=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()


# --- Friends say yes before they are in ----------------------------------------------


async def test_friend_brought_along_holds_a_place_until_they_say_yes(client, host, players):
    game = await create_game(client, host, capacity=6)
    leader, friend = await players(2)
    await befriend(leader, friend)

    before = datetime.now(UTC)
    mine, theirs = await joined_ok(client, game, leader, [friend])
    assert mine["confirm_by"] is None
    assert theirs["status"] == "JOINED"
    deadline = datetime.fromisoformat(theirs["confirm_by"])
    assert timedelta(minutes=29) < deadline - before <= timedelta(minutes=30, seconds=5)
    # The place is held: it counts against the seats while the friend decides.
    assert await game_state(client, game) == (3, "OPEN")

    assert (await confirm(client, game, friend)).status_code == 204
    assert (await my_entry(client, game, friend))["confirm_by"] is None
    # Only once, and only for someone who was brought along.
    assert (await confirm(client, game, friend)).status_code == 404
    assert (await confirm(client, game, leader)).status_code == 404


async def test_saying_no_is_not_a_late_cancellation(client, host, players):
    game = await create_game(client, host, capacity=6)
    leader, friend = await players(2)
    await befriend(leader, friend)
    await joined_ok(client, game, leader, [friend])
    await move_start(game, hours_ahead=1)

    assert (await leave(client, game, friend)).status_code == 204
    row = await row_of(game, friend)
    assert (row.status, row.attendance) == (ParticipationStatus.CANCELLED, None)
    assert await queued(game, NotificationKind.COMPANION_DECLINED) == [uid(leader)]
    assert await game_state(client, game) == (2, "OPEN")

    # Once they have said yes, leaving this close to the start counts as usual.
    other = (await players(1))[0]
    await befriend(leader, other)
    await joined_ok(client, game, other)  # on their own
    assert (await leave(client, game, other)).status_code == 204
    assert (await row_of(game, other)).attendance == Attendance.LATE_CANCEL


async def test_unanswered_invitation_frees_the_place_for_the_waitlist(client, host, players):
    game = await create_game(client, host, capacity=4)
    leader, friend, solo, waiting = await players(4)
    await befriend(leader, friend)
    await joined_ok(client, game, leader, [friend])
    await joined_ok(client, game, solo)
    (entry,) = await joined_ok(client, game, waiting)
    assert entry["status"] == "WAITLISTED"

    # Still inside the thirty minutes. (Counts are not checked: the database is shared
    # with other tests, whose invitations may be due too.)
    await expire_invitations()
    assert (await my_entry(client, game, friend))["status"] == "JOINED"
    await let_invitations_run_out(game)
    assert (await confirm(client, game, friend)).status_code == 409
    assert await expire_invitations() >= 1

    assert await my_entry(client, game, friend) is None
    assert (await row_of(game, friend)).attendance is None
    # More than three hours ahead, so the next in line is seated at once.
    assert (await my_entry(client, game, waiting))["status"] == "JOINED"
    assert await seats(game) == {"count": 4, "joined": 4, "held": 0, "capacity": 4}
    assert await queued(game, NotificationKind.COMPANION_DECLINED) == [uid(leader)]


async def test_friends_listed_by_the_host_also_say_yes(client, host, players):
    (friend,) = await players(1)
    await befriend(host, friend)
    game = await create_game(client, host, capacity=6, member_ids=[uid(friend)])

    assert (await my_entry(client, game, friend))["confirm_by"] is not None
    games = await client.get(f"{API}/users/me/games", headers=bearer(friend["access_token"]))
    assert games.json()[0]["confirm_by"] is not None
    assert (await confirm(client, game, friend)).status_code == 204
    assert (await my_entry(client, game, friend))["confirm_by"] is None


# --- Group size -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("capacity", "allowed", "limit"),
    [(2, True, 1), (3, True, 1), (4, True, 2), (7, True, 3), (8, True, 4), (22, True, 4)]
    + [(22, False, 1)],
)
def test_group_limit(capacity, allowed, limit):
    assert group_limit(capacity, allowed) == limit


async def test_one_group_takes_at_most_half_the_game(client, host, players):
    game = await create_game(client, host, capacity=4)
    leader, *friends = await players(3)
    await befriend(leader, *friends)
    detail = (await client.get(f"{API}/games/{game['id']}")).json()
    assert (detail["allow_companions"], detail["max_group_size"]) == (True, 2)

    response = await join(client, game, leader, friends)
    assert response.status_code == 422
    assert response.json()["detail"] == "Group too large: at most 2"
    assert await game_state(client, game) == (1, "OPEN")
    assert len(await joined_ok(client, game, leader, friends[:1])) == 2


async def test_host_can_turn_applying_together_off(client, host, players):
    game = await create_game(client, host, capacity=10, allow_companions=False)
    leader, friend = await players(2)
    await befriend(leader, friend)

    detail = (await client.get(f"{API}/games/{game['id']}")).json()
    assert (detail["allow_companions"], detail["max_group_size"]) == (False, 1)
    assert (await join(client, game, leader, [friend])).status_code == 422
    assert len(await joined_ok(client, game, leader)) == 1


# --- Host removes a player -------------------------------------------------------------


async def test_host_removes_a_player_and_the_seat_goes_to_the_next(client, host, players):
    game = await create_game(client, host, capacity=4)
    troublemaker, *others, waiting = await players(4)
    (seat,) = await joined_ok(client, game, troublemaker)
    for other in others:
        await joined_ok(client, game, other)
    await joined_ok(client, game, waiting)
    await move_start(game, hours_ahead=1)

    assert (await remove(client, game, host, seat["id"])).status_code == 204
    row = await row_of(game, troublemaker)
    assert row.status == ParticipationStatus.REJECTED
    assert row.removed_at is not None
    assert row.attendance is None  # nothing on their record
    assert await queued(game, NotificationKind.REMOVED_BY_HOST) == [uid(troublemaker)]
    # Within three hours, so the seat is held for the next in line.
    assert (await my_entry(client, game, waiting))["offer_expires_at"]

    # They cannot come back, alone or as someone's companion.
    again = await join(client, game, troublemaker)
    assert again.status_code == 403
    assert again.json()["detail"] == f"Cannot join this game: {uid(troublemaker)}"
    friend = (await players(1))[0]
    await befriend(friend, troublemaker)
    assert (await join(client, game, friend, [troublemaker])).status_code == 403


async def test_removal_rules(client, host, players):
    game = await create_game(client, host, capacity=6, join_policy="APPROVAL")
    player, applicant = await players(2)
    (pending,) = await joined_ok(client, game, applicant)
    view = await roster(client, game, host)
    host_entry = view["joined"][0]

    # Only the host, never the host themselves, and requests are answered, not removed.
    assert (await remove(client, game, player, pending["id"])).status_code == 403
    assert (await remove(client, game, host, host_entry["id"])).status_code == 409
    assert (await remove(client, game, host, pending["id"])).status_code == 409
    assert (await remove(client, game, host, 0)).status_code == 404


async def test_removing_and_leaving_at_once_frees_one_seat(client, host, players):
    game = await create_game(client, host, capacity=4)
    target, other = await players(2)
    (seat,) = await joined_ok(client, game, target)
    await joined_ok(client, game, other)

    removed, left = await asyncio.gather(
        remove(client, game, host, seat["id"]), leave(client, game, target)
    )
    # Whichever comes second finds the player already gone.
    assert sorted([removed.status_code, left.status_code]) == [204, 404]
    assert await seats(game) == {"count": 2, "joined": 2, "held": 0, "capacity": 4}


# --- Host's blocks -----------------------------------------------------------------------


async def test_players_the_host_blocked_cannot_apply(client, host, players):
    game = await create_game(client, host, capacity=8)
    blocked, leader, bystander = await players(3)
    await block(client, host, blocked)
    await befriend(leader, blocked)

    response = await join(client, game, blocked)
    assert response.status_code == 403
    # The same answer as for a removed player: the block itself is not revealed.
    assert response.json()["detail"] == f"Cannot join this game: {uid(blocked)}"
    assert (await join(client, game, leader, [blocked])).status_code == 403
    assert await game_state(client, game) == (1, "OPEN")

    # A block between two players does not keep either out of someone else's game.
    await block(client, bystander, leader)
    assert len(await joined_ok(client, game, leader)) == 1
    assert len(await joined_ok(client, game, bystander)) == 1


# --- How often one may apply -------------------------------------------------------------


async def test_applying_again_and_again_to_one_game_is_limited(client, host, players):
    game = await create_game(client, host, capacity=8)
    (player,) = await players(1)
    for _ in range(4):
        await joined_ok(client, game, player)
        assert (await leave(client, game, player)).status_code == 204

    response = await join(client, game, player)
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
    # Another game is still fine.
    other = await create_game(client, host, capacity=8, **on_day(9))
    assert len(await joined_ok(client, other, player)) == 1


async def test_failed_attempts_do_not_use_up_a_game(client, host, players):
    game = await create_game(client, host, capacity=8)
    (player,) = await players(1)
    await joined_ok(client, game, player)
    for _ in range(4):  # double taps
        assert (await join(client, game, player)).status_code == 409
    assert (await leave(client, game, player)).status_code == 204
    assert len(await joined_ok(client, game, player)) == 1


async def test_applications_per_hour_are_limited(client, host, players, monkeypatch):
    monkeypatch.setattr(get_settings(), "join_limit_per_hour", 3)
    (player,) = await players(1)
    for day in range(3):
        game = await create_game(client, host, capacity=8, **on_day(10 + day))
        await joined_ok(client, game, player)

    game = await create_game(client, host, capacity=8, **on_day(14))
    assert (await join(client, game, player)).status_code == 429


async def test_host_hears_once_a_day_about_the_same_applicant(client, host, players):
    game = await create_game(client, host, capacity=8, join_policy="APPROVAL")
    (player,) = await players(1)
    for _ in range(3):
        await joined_ok(client, game, player)
        assert (await leave(client, game, player)).status_code == 204
    assert await queued(game, NotificationKind.JOIN_REQUESTED) == [host["user"]["id"]]
