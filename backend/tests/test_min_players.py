"""Games short of `min_players` 24 hours before the start are cancelled by the worker."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.enums import CancelReason, NotificationKind, ParticipationStatus
from app.models import Game, NotificationOutbox, Participation
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.services.game_lifecycle_service import GameLifecycleService
from tests.conftest import bearer
from tests.test_games import GAMES, game_body
from tests.test_participations import create_game, join, joined_ok, leave


async def run_check() -> list[int]:
    async with SessionLocal() as session:
        service = GameLifecycleService(
            session,
            GameRepository(session),
            ParticipationRepository(session),
            NotificationRepository(session),
        )
        return await service.cancel_underfilled_games()


async def told_of_cancellation(game: dict) -> list[tuple[int, dict]]:
    """(user id, data) of the cancellation notices queued for the game."""
    async with SessionLocal() as session:
        stmt = (
            select(NotificationOutbox.user_id, NotificationOutbox.data)
            .where(
                NotificationOutbox.game_id == game["id"],
                NotificationOutbox.kind == NotificationKind.GAME_CANCELLED,
            )
            .order_by(NotificationOutbox.id)
        )
        return [(user_id, data) for user_id, data in await session.execute(stmt)]


async def move_start(game: dict, *, hours_ahead: float) -> None:
    """Pretend time has passed: the game now starts `hours_ahead` from now."""
    starts = datetime.now(UTC) + timedelta(hours=hours_ahead)
    async with SessionLocal() as session:
        await session.execute(
            update(Game)
            .where(Game.id == game["id"])
            .values(starts_at=starts, ends_at=starts + timedelta(hours=2))
        )
        await session.commit()


async def fetch(client, game: dict) -> dict:
    return (await client.get(f"{GAMES}/{game['id']}")).json()


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


@pytest.fixture
def players(signup):
    async def _players(n: int) -> list[dict]:
        return [await signup(nickname=f"プレイヤー{i}") for i in range(n)]

    return _players


async def test_underfilled_game_is_cancelled_at_24_hours(client, host, players):
    game = await create_game(client, host, capacity=3, min_players=3, join_policy="FREE")
    joined, waiting_elsewhere = await players(2)
    await joined_ok(client, game, joined)
    await move_start(game, hours_ahead=23.5)

    assert game["id"] in await run_check()

    body = await fetch(client, game)
    assert body["status"] == "CANCELLED"
    assert body["cancel_reason"] == "NOT_ENOUGH_PLAYERS"
    reason = {"reason": CancelReason.NOT_ENOUGH_PLAYERS}
    assert await told_of_cancellation(game) == [
        (host["user"]["id"], reason),
        (joined["user"]["id"], reason),
    ]

    # Nobody is penalised: rows stay as they were, with no attendance verdict.
    async with SessionLocal() as session:
        rows = (
            await session.scalars(select(Participation).where(Participation.game_id == game["id"]))
        ).all()
    assert {r.status for r in rows} == {ParticipationStatus.JOINED}
    assert all(r.attendance is None for r in rows)

    # The game is closed, and it is gone from the list.
    assert (await join(client, game, waiting_elsewhere)).status_code == 409
    assert (await leave(client, game, joined)).status_code == 409
    listed = (await client.get(GAMES, params={"limit": 100})).json()
    assert game["id"] not in [g["id"] for g in listed]


async def test_pending_and_waiting_players_are_told_too(client, host, players):
    game = await create_game(client, host, capacity=4, min_players=3, join_policy="APPROVAL")
    (applicant,) = await players(1)
    await joined_ok(client, game, applicant)  # PENDING: no seat, does not count
    await move_start(game, hours_ahead=23)

    assert game["id"] in await run_check()
    told = [user_id for user_id, _ in await told_of_cancellation(game)]
    assert told == [host["user"]["id"], applicant["user"]["id"]]


async def test_game_with_enough_players_goes_ahead(client, host, players):
    game = await create_game(client, host, capacity=4, min_players=2)
    (player,) = await players(1)
    await joined_ok(client, game, player)
    await move_start(game, hours_ahead=23)

    assert game["id"] not in await run_check()
    body = await fetch(client, game)
    assert (body["status"], body["cancel_reason"]) == ("OPEN", None)

    # Checked once: a later drop below the minimum does not cancel it any more.
    assert (await leave(client, game, player)).status_code == 204
    assert game["id"] not in await run_check()
    assert (await fetch(client, game))["status"] == "OPEN"


async def test_not_checked_before_24_hours(client, host):
    game = await create_game(client, host, capacity=4, min_players=4)
    await move_start(game, hours_ahead=25)

    assert game["id"] not in await run_check()
    assert (await fetch(client, game))["status"] == "OPEN"


async def test_game_posted_inside_24_hours_is_not_checked(client, host):
    starts = datetime.now(UTC) + timedelta(hours=3)
    response = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(
            starts_at=starts.isoformat(),
            ends_at=(starts + timedelta(hours=2)).isoformat(),
            capacity=10,
            min_players=6,
            location={"lat": 26.316, "lng": 127.757, "note": "北谷公園", "area": "北谷町"},
        ),
    )
    assert response.status_code == 201, response.text
    game = response.json()

    assert game["id"] not in await run_check()
    assert (await fetch(client, game))["status"] == "OPEN"


async def test_cancelled_game_frees_its_players_time(client, host, players):
    game = await create_game(client, host, capacity=4, min_players=4)
    (player,) = await players(1)
    await joined_ok(client, game, player)
    await move_start(game, hours_ahead=23)
    assert game["id"] in await run_check()

    # Same slot as the cancelled game.
    current = await fetch(client, game)
    (other_host,) = await players(1)
    other = await create_game(
        client, other_host, starts_at=current["starts_at"], ends_at=current["ends_at"]
    )
    await joined_ok(client, other, player)


async def test_parallel_workers_cancel_once(client, host):
    game = await create_game(client, host, capacity=4, min_players=4)
    await move_start(game, hours_ahead=23)

    results = await asyncio.gather(*(run_check() for _ in range(4)))
    assert sum(game["id"] in r for r in results) == 1
    assert [user_id for user_id, _ in await told_of_cancellation(game)] == [host["user"]["id"]]


async def test_join_racing_with_the_check_never_seats_into_a_cancelled_game(client, host, players):
    for _ in range(5):
        game = await create_game(client, host, capacity=4, min_players=2)
        (player,) = await players(1)
        await move_start(game, hours_ahead=23)

        response, cancelled = await asyncio.gather(join(client, game, player), run_check())
        body = await fetch(client, game)
        if game["id"] in cancelled:
            # The check ran first: the join was refused and took no seat.
            assert response.status_code == 409
            assert (body["status"], body["current_count"]) == ("CANCELLED", 1)
        else:
            # The join landed first and counted towards the minimum.
            assert response.status_code == 201
            assert (body["status"], body["current_count"]) == ("OPEN", 2)
        # Free the host's slot for the next round.
        async with SessionLocal() as session:
            await session.execute(
                update(Participation)
                .where(Participation.game_id == game["id"])
                .values(status=ParticipationStatus.CANCELLED)
            )
            await session.commit()
