"""Freed seats go to the waitlist: directly, or as an offer close to the start."""

import asyncio
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.redis import redis_client
from app.domain.enums import NotificationKind, ParticipationStatus, SeatOfferStatus
from app.domain.waitlist import offer_deadline
from app.models import Game, NotificationOutbox, Participation, SeatOffer
from app.repositories.capacity_guard import RedisCounterGuard, build_capacity_guard
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.repositories.seat_offer_repository import SeatOfferRepository
from app.services.notifications import NotificationDispatcher
from app.services.waitlist_service import SeatHandover, WaitlistService
from tests.conftest import bearer
from tests.test_capacity_guards import SAFE_STRATEGIES
from tests.test_min_players import move_start
from tests.test_participations import (
    answer,
    befriend,
    create_game,
    game_state,
    join,
    joined_ok,
    leave,
    roster,
    roster_url,
)


@pytest.fixture(params=SAFE_STRATEGIES)
def safe_guard(request, monkeypatch) -> str:
    monkeypatch.setattr(get_settings(), "capacity_guard", request.param)
    return request.param


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


@pytest.fixture
def crowd(signup):
    async def _crowd(n: int) -> list[dict]:
        return list(await asyncio.gather(*(signup(nickname=f"プレイヤー{i}") for i in range(n))))

    return _crowd


async def full_game(client, host, crowd, *, capacity: int, **overrides) -> tuple[dict, list[dict]]:
    """A game with every seat taken, and the players (not the host) who hold them."""
    game = await create_game(client, host, capacity=capacity, **overrides)
    seated = await crowd(capacity - 1)
    for player in seated:
        (entry,) = await joined_ok(client, game, player)
        assert entry["status"] == "JOINED"
    return game, seated


async def waitlist_service(session) -> WaitlistService:
    games, participations = GameRepository(session), ParticipationRepository(session)
    offers, outbox = SeatOfferRepository(session), NotificationRepository(session)
    guard = build_capacity_guard(get_settings().capacity_guard, session, redis_client)
    handover = SeatHandover(games, participations, offers, outbox, guard)
    return WaitlistService(session, games, participations, offers, outbox, handover)


async def expire_offers() -> int:
    async with SessionLocal() as session:
        return await (await waitlist_service(session)).expire_offers()


async def fill_free_seats() -> int:
    async with SessionLocal() as session:
        return await (await waitlist_service(session)).fill_free_seats()


async def accept(client, game: dict, player: dict):
    return await client.post(
        f"{roster_url(game)}/me/offer/accept", headers=bearer(player["access_token"])
    )


async def my_entry(client, game: dict, player: dict) -> dict | None:
    return (await roster(client, game, player))["me"]


async def seats(game: dict) -> dict:
    """What the database holds: the counter, joined rows, open offers and capacity."""
    async with SessionLocal() as session:
        count, capacity = (
            await session.execute(
                select(Game.current_count, Game.capacity).where(Game.id == game["id"])
            )
        ).one()
        joined = await session.scalar(
            select(func.count())
            .select_from(Participation)
            .where(
                Participation.game_id == game["id"],
                Participation.status == ParticipationStatus.JOINED,
            )
        )
        held = await session.scalar(
            select(func.count())
            .select_from(SeatOffer)
            .join(Participation, Participation.id == SeatOffer.participation_id)
            .where(Participation.game_id == game["id"], SeatOffer.status == SeatOfferStatus.OFFERED)
        )
    return {"count": count, "joined": joined, "held": held, "capacity": capacity}


async def let_offers_run_out(game: dict) -> None:
    async with SessionLocal() as session:
        await session.execute(
            update(SeatOffer)
            .where(
                SeatOffer.participation_id.in_(
                    select(Participation.id).where(Participation.game_id == game["id"])
                ),
                SeatOffer.status == SeatOfferStatus.OFFERED,
            )
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()


async def queued(game: dict, kind: NotificationKind) -> list[int]:
    """User ids with a queued notification of this kind for the game, one per row."""
    async with SessionLocal() as session:
        stmt = (
            select(NotificationOutbox.user_id)
            .where(NotificationOutbox.game_id == game["id"], NotificationOutbox.kind == kind)
            .order_by(NotificationOutbox.id)
        )
        return list((await session.scalars(stmt)).all())


def uid(player: dict) -> int:
    return player["user"]["id"]


# --- Deadlines ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("minutes_left", "minutes_to_accept"),
    [
        (181, None),  # more than three hours: seated without asking
        (180, 15),
        (121, 15),
        (120, 10),
        (61, 10),
        (60, 5),
        (6, 5),
        (3, 3),  # never past the start
    ],
)
def test_offer_deadline(minutes_left, minutes_to_accept):
    now = datetime(2027, 1, 10, 9, 0, tzinfo=UTC)
    deadline = offer_deadline(now, now + timedelta(minutes=minutes_left))
    expected = None if minutes_to_accept is None else now + timedelta(minutes=minutes_to_accept)
    assert deadline == expected


# --- More than three hours before the start: seated directly ---------------------------


async def test_freed_seat_goes_to_the_first_in_line(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=3)
    first, second = await crowd(2)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)

    assert (await leave(client, game, seated[0])).status_code == 204

    assert (await my_entry(client, game, first))["status"] == "JOINED"
    waiting = await my_entry(client, game, second)
    assert (waiting["status"], waiting["waitlist_position"]) == ("WAITLISTED", 1)
    # The seat changed hands without ever being free.
    assert await game_state(client, game) == (3, "CONFIRMED")
    assert await seats(game) == {"count": 3, "joined": 3, "held": 0, "capacity": 3}
    assert await queued(game, NotificationKind.SEAT_CONFIRMED) == [uid(first)]


async def test_seat_nobody_waits_for_is_released(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=3)
    (late,) = await crowd(1)

    assert (await leave(client, game, seated[0])).status_code == 204
    assert await game_state(client, game) == (2, "OPEN")

    (entry,) = await joined_ok(client, game, late)
    assert entry["status"] == "JOINED"
    assert await game_state(client, game) == (3, "CONFIRMED")


async def test_group_that_does_not_fit_keeps_its_place(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=4)
    leader, friend, solo = await crowd(3)
    await befriend(leader, friend)
    await joined_ok(client, game, leader, [friend])  # first in line, needs two seats
    await joined_ok(client, game, solo)  # second in line

    # One seat frees up: the pair does not fit, so it goes to the next who does.
    assert (await leave(client, game, seated[0])).status_code == 204
    assert (await my_entry(client, game, solo))["status"] == "JOINED"
    pair = await my_entry(client, game, leader)
    assert (pair["status"], pair["waitlist_position"]) == ("WAITLISTED", 1)

    # One more is not enough either, and nobody else is waiting: it becomes free.
    assert (await leave(client, game, seated[1])).status_code == 204
    assert await game_state(client, game) == (3, "OPEN")

    # The second free seat makes room for both.
    assert (await leave(client, game, seated[2])).status_code == 204
    assert (await my_entry(client, game, leader))["status"] == "JOINED"
    assert (await my_entry(client, game, friend))["status"] == "JOINED"
    assert await game_state(client, game) == (4, "CONFIRMED")
    assert await seats(game) == {"count": 4, "joined": 4, "held": 0, "capacity": 4}


async def test_leaving_the_waitlist_frees_no_seat(client, host, crowd):
    game, _ = await full_game(client, host, crowd, capacity=2)
    first, second = await crowd(2)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)

    assert (await leave(client, game, first)).status_code == 204

    assert (await my_entry(client, game, second))["waitlist_position"] == 1
    assert await seats(game) == {"count": 2, "joined": 2, "held": 0, "capacity": 2}


# --- Within three hours of the start: the seat is offered -----------------------------


async def test_close_to_the_start_the_seat_is_held_and_offered(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=3)
    first, second, newcomer = await crowd(3)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)
    await move_start(game, hours_ahead=2.5)

    before = datetime.now(UTC)
    assert (await leave(client, game, seated[0])).status_code == 204

    offered = await my_entry(client, game, first)
    assert offered["status"] == "WAITLISTED"
    expires = datetime.fromisoformat(offered["offer_expires_at"])
    assert timedelta(minutes=14) < expires - before <= timedelta(minutes=15, seconds=5)
    assert (await my_entry(client, game, second))["offer_expires_at"] is None
    assert await queued(game, NotificationKind.SEAT_OFFERED) == [uid(first)]

    # The held seat is not free: the game stays full and a new application waits.
    assert await seats(game) == {"count": 3, "joined": 2, "held": 1, "capacity": 3}
    assert await game_state(client, game) == (3, "CONFIRMED")
    (entry,) = await joined_ok(client, game, newcomer)
    assert entry["status"] == "WAITLISTED"

    # Only the player it is held for can take it.
    assert (await accept(client, game, second)).status_code == 404
    assert (await accept(client, game, first)).status_code == 204
    assert (await my_entry(client, game, first))["status"] == "JOINED"
    assert (await accept(client, game, first)).status_code == 404  # second tap
    assert await seats(game) == {"count": 3, "joined": 3, "held": 0, "capacity": 3}


async def test_declined_offer_moves_to_the_next_with_a_new_deadline(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=2)
    first, second = await crowd(2)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)
    await move_start(game, hours_ahead=2.5)
    assert (await leave(client, game, seated[0])).status_code == 204
    assert (await my_entry(client, game, first))["offer_expires_at"]

    # Closer to the start by the time the first player says no: ten minutes, not fifteen.
    await move_start(game, hours_ahead=1.5)
    before = datetime.now(UTC)
    assert (await leave(client, game, first)).status_code == 204

    assert await my_entry(client, game, first) is None
    expires = datetime.fromisoformat((await my_entry(client, game, second))["offer_expires_at"])
    assert timedelta(minutes=9) < expires - before <= timedelta(minutes=10, seconds=5)
    assert await seats(game) == {"count": 2, "joined": 1, "held": 1, "capacity": 2}


async def test_expired_offer_moves_on_and_the_player_leaves_the_line(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=2)
    first, second = await crowd(2)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)
    await move_start(game, hours_ahead=0.5)
    assert (await leave(client, game, seated[0])).status_code == 204

    assert await expire_offers() == 0  # still inside the five minutes
    await let_offers_run_out(game)
    assert (await accept(client, game, first)).status_code == 409
    assert await expire_offers() == 1

    assert await my_entry(client, game, first) is None
    assert (await my_entry(client, game, second))["offer_expires_at"]
    assert await queued(game, NotificationKind.SEAT_OFFER_EXPIRED) == [uid(first)]
    assert await queued(game, NotificationKind.SEAT_OFFERED) == [uid(first), uid(second)]

    # Nobody left to ask after the second one runs out: the seat is free again.
    await let_offers_run_out(game)
    assert await expire_offers() == 1
    assert await seats(game) == {"count": 1, "joined": 1, "held": 0, "capacity": 2}
    assert await game_state(client, game) == (1, "OPEN")
    # The player who missed the offer can still take the free seat.
    (entry,) = await joined_ok(client, game, first)
    assert entry["status"] == "JOINED"


async def test_offers_are_not_passed_on_once_the_game_has_started(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=2)
    first, second = await crowd(2)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)
    await move_start(game, hours_ahead=0.05)  # three minutes
    assert (await leave(client, game, seated[0])).status_code == 204
    expires = datetime.fromisoformat((await my_entry(client, game, first))["offer_expires_at"])

    async with SessionLocal() as session:
        starts_at = await session.scalar(select(Game.starts_at).where(Game.id == game["id"]))
        assert expires == starts_at
        # The game starts.
        past = datetime.now(UTC) - timedelta(seconds=1)
        await session.execute(update(Game).where(Game.id == game["id"]).values(starts_at=past))
        await session.commit()
    await let_offers_run_out(game)

    assert await expire_offers() == 1
    assert await seats(game) == {"count": 1, "joined": 1, "held": 0, "capacity": 2}
    assert await queued(game, NotificationKind.SEAT_OFFERED) == [uid(first)]


async def test_group_members_accept_for_themselves(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=4)
    leader, friend, solo = await crowd(3)
    await befriend(leader, friend)
    await joined_ok(client, game, leader, [friend])
    await joined_ok(client, game, solo)
    await move_start(game, hours_ahead=2.5)
    for player in seated[:2]:
        assert (await leave(client, game, player)).status_code == 204

    # Two seats freed one at a time: the first went to the solo player (the pair did
    # not fit), then the pair could not fit in one seat either, so it became free.
    assert (await my_entry(client, game, solo))["offer_expires_at"]
    assert await seats(game) == {"count": 3, "joined": 2, "held": 1, "capacity": 4}

    # The solo player declines: now two seats are available and the pair is offered both.
    assert (await leave(client, game, solo)).status_code == 204
    assert await seats(game) == {"count": 4, "joined": 2, "held": 2, "capacity": 4}
    assert (await accept(client, game, leader)).status_code == 204
    await let_offers_run_out(game)
    assert await expire_offers() == 1

    # The leader plays; the friend who did not answer is out and their seat is free.
    assert (await my_entry(client, game, leader))["status"] == "JOINED"
    assert await my_entry(client, game, friend) is None
    assert await seats(game) == {"count": 3, "joined": 3, "held": 0, "capacity": 4}


# --- Races --------------------------------------------------------------------------


async def test_new_applications_cannot_take_a_seat_from_the_waitlist(
    client, host, crowd, safe_guard
):
    game, seated = await full_game(client, host, crowd, capacity=3)
    (waiting,) = await crowd(1)
    await joined_ok(client, game, waiting)
    newcomers = await crowd(15)

    # A seat frees up at the very moment fifteen new players apply.
    responses = await asyncio.gather(
        *(join(client, game, p) for p in newcomers[:8]),
        leave(client, game, seated[0]),
        *(join(client, game, p) for p in newcomers[8:]),
    )

    assert Counter(r.status_code for r in responses) == {201: 15, 204: 1}
    assert (await my_entry(client, game, waiting))["status"] == "JOINED", safe_guard
    new_statuses = {r.json()[0]["status"] for r in responses if r.status_code == 201}
    assert new_statuses == {"WAITLISTED"}
    assert await seats(game) == {"count": 3, "joined": 3, "held": 0, "capacity": 3}


async def test_many_seats_freed_at_once_all_reach_the_waitlist(client, host, crowd, safe_guard):
    game, seated = await full_game(client, host, crowd, capacity=6)
    waiting = await crowd(7)
    for player in waiting:
        await joined_ok(client, game, player)

    responses = await asyncio.gather(*(leave(client, game, p) for p in seated))

    assert [r.status_code for r in responses] == [204] * 5
    entries = [await my_entry(client, game, p) for p in waiting]
    # The five who arrived first are in, in order; the other two moved up.
    assert [e["status"] for e in entries] == ["JOINED"] * 5 + ["WAITLISTED"] * 2
    assert [e["waitlist_position"] for e in entries[5:]] == [1, 2]
    assert await seats(game) == {"count": 6, "joined": 6, "held": 0, "capacity": 6}
    assert sorted(await queued(game, NotificationKind.SEAT_CONFIRMED)) == sorted(
        uid(p) for p in waiting[:5]
    )


async def test_accepting_while_the_offer_expires_has_one_outcome(client, host, crowd, safe_guard):
    game, seated = await full_game(client, host, crowd, capacity=2)
    first, second = await crowd(2)
    await joined_ok(client, game, first)
    await joined_ok(client, game, second)
    await move_start(game, hours_ahead=0.5)
    assert (await leave(client, game, seated[0])).status_code == 204

    async def run_out_and_expire() -> None:
        await let_offers_run_out(game)
        await expire_offers()

    response, _ = await asyncio.gather(accept(client, game, first), run_out_and_expire())

    state = await seats(game)
    assert state["count"] == state["joined"] + state["held"] == 2
    mine = await my_entry(client, game, first)
    if response.status_code == 204:
        assert mine["status"] == "JOINED"
        assert (await my_entry(client, game, second))["offer_expires_at"] is None
    else:
        assert response.status_code in (404, 409)
        assert mine is None
        assert (await my_entry(client, game, second))["offer_expires_at"]


async def test_two_workers_expire_an_offer_once(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=2)
    first, second, third = await crowd(3)
    for player in (first, second, third):
        await joined_ok(client, game, player)
    await move_start(game, hours_ahead=0.5)
    assert (await leave(client, game, seated[0])).status_code == 204
    await let_offers_run_out(game)

    counts = await asyncio.gather(expire_offers(), expire_offers(), expire_offers())

    # One worker closed it; the seat moved one place down the line, not three.
    assert sum(counts) == 1
    assert await my_entry(client, game, first) is None
    assert (await my_entry(client, game, second))["offer_expires_at"]
    assert (await my_entry(client, game, third))["offer_expires_at"] is None
    assert await seats(game) == {"count": 2, "joined": 1, "held": 1, "capacity": 2}


# --- Safety net ---------------------------------------------------------------------


async def test_worker_fills_a_free_seat_that_was_not_handed_over(client, host, crowd, monkeypatch):
    monkeypatch.setattr(get_settings(), "capacity_guard", "redis_counter")
    game = await create_game(client, host, capacity=2)
    (player,) = await crowd(1)
    key = RedisCounterGuard.key(game["id"])
    # The Redis counter is too low, so the player is waitlisted although a seat is free.
    await redis_client.set(key, 0, ex=RedisCounterGuard.COUNTER_TTL_SECONDS)
    (entry,) = await joined_ok(client, game, player)
    assert entry["status"] == "WAITLISTED"

    await fill_free_seats()
    assert (await my_entry(client, game, player))["status"] == "WAITLISTED"  # still too low

    await redis_client.delete(key)  # the counter expires and is reloaded
    await fill_free_seats()
    assert (await my_entry(client, game, player))["status"] == "JOINED"
    assert await game_state(client, game) == (2, "CONFIRMED")


# --- Approval games -----------------------------------------------------------------


async def test_host_picks_from_the_waitlist_of_an_approval_game(client, host, crowd):
    game = await create_game(client, host, capacity=2, join_policy="APPROVAL")
    seated, first, second = await crowd(3)
    (request,) = await joined_ok(client, game, seated)
    assert (await answer(client, game, host, request["id"], "approve")).status_code == 204
    (first_entry,) = await joined_ok(client, game, first)
    (second_entry,) = await joined_ok(client, game, second)
    assert first_entry["status"] == second_entry["status"] == "WAITLISTED"

    assert (await leave(client, game, seated)).status_code == 204

    # Nobody moves up by themselves; the host is told and chooses.
    assert (await my_entry(client, game, first))["status"] == "WAITLISTED"
    assert await game_state(client, game) == (1, "OPEN")
    assert await queued(game, NotificationKind.WAITLIST_SEAT_FREE) == [uid(host)]
    assert (await answer(client, game, host, second_entry["id"], "approve")).status_code == 204
    assert (await my_entry(client, game, second))["status"] == "JOINED"
    assert (await my_entry(client, game, first))["status"] == "WAITLISTED"
    assert await game_state(client, game) == (2, "CONFIRMED")


async def test_host_answers_while_players_leave(client, host, crowd, safe_guard):
    game = await create_game(client, host, capacity=4, join_policy="APPROVAL")
    seated = await crowd(3)
    for player in seated:
        (request,) = await joined_ok(client, game, player)
        assert (await answer(client, game, host, request["id"], "approve")).status_code == 204
    waiting = await crowd(4)
    entries = [(await joined_ok(client, game, p))[0] for p in waiting]

    responses = await asyncio.gather(
        *(leave(client, game, p) for p in seated),
        *(answer(client, game, host, e["id"], "approve") for e in entries),
    )

    # Whatever the interleaving, nothing fails and the count matches the roster.
    assert {r.status_code for r in responses} <= {204, 409}
    state = await seats(game)
    assert state["count"] == state["joined"] <= 4 and state["held"] == 0


# --- Notifications ------------------------------------------------------------------


class RecordingNotifier:
    def __init__(self, fail_on: int | None = None) -> None:
        self.sent: list[str] = []
        self._fail_on = fail_on

    async def send(self, notification) -> None:
        if self._fail_on is not None and len(self.sent) == self._fail_on:
            self._fail_on = None
            raise RuntimeError("push provider unavailable")
        self.sent.append(notification.dedupe_key)


async def deliver(notifier: RecordingNotifier) -> int:
    async with SessionLocal() as session:
        dispatcher = NotificationDispatcher(session, NotificationRepository(session), notifier)
        return await dispatcher.deliver_pending()


async def test_game_confirmed_is_queued_once_per_player(client, host, crowd):
    game, seated = await full_game(client, host, crowd, capacity=3)
    everyone = sorted([uid(host), *(uid(p) for p in seated)])
    assert sorted(await queued(game, NotificationKind.GAME_CONFIRMED)) == everyone

    # A seat frees up and is taken again: the game is confirmed a second time.
    (late,) = await crowd(1)
    assert (await leave(client, game, seated[0])).status_code == 204
    await joined_ok(client, game, late)
    assert await game_state(client, game) == (3, "CONFIRMED")

    # Only the new player is told; nobody hears it twice.
    assert sorted(await queued(game, NotificationKind.GAME_CONFIRMED)) == sorted(
        [*everyone, uid(late)]
    )


async def test_queued_notifications_are_delivered_once(client, host, crowd):
    game, _ = await full_game(client, host, crowd, capacity=4)
    async with SessionLocal() as session:
        mine = set(
            (
                await session.scalars(
                    select(NotificationOutbox.dedupe_key).where(
                        NotificationOutbox.game_id == game["id"]
                    )
                )
            ).all()
        )
    assert len(mine) == 4

    # Three workers drain the queue at the same time.
    notifier = RecordingNotifier()
    while sum(await asyncio.gather(*(deliver(notifier) for _ in range(3)))):
        pass

    assert Counter(key for key in notifier.sent if key in mine) == dict.fromkeys(mine, 1)
    assert await deliver(notifier) == 0


async def test_failed_delivery_stays_queued(client, host, crowd):
    notifier = RecordingNotifier()
    while await deliver(notifier):  # start from an empty queue
        pass
    game, _ = await full_game(client, host, crowd, capacity=3)

    flaky = RecordingNotifier(fail_on=1)
    with pytest.raises(RuntimeError):
        await deliver(flaky)
    assert len(flaky.sent) == 1  # the first one went out and is not sent again

    retry = RecordingNotifier()
    while await deliver(retry):
        pass
    game_keys = {
        f"game-confirmed:{game['id']}:{user_id}"
        for user_id in await queued(game, NotificationKind.GAME_CONFIRMED)
    }
    assert set(flaky.sent).isdisjoint(retry.sent)
    assert game_keys <= set(flaky.sent) | set(retry.sent)
