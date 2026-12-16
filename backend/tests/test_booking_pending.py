"""人数が集まり次第予約: the host books the venue once the game fills up."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.core.database import SessionLocal
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.participation_repository import ParticipationRepository
from app.services.game_lifecycle_service import GameLifecycleService
from tests.conftest import bearer
from tests.test_account_deletion import notifications_of
from tests.test_attendance import result
from tests.test_games import GAMES, game_body
from tests.test_min_players import move_start
from tests.test_participations import create_game, join, joined_ok


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def run_deadline() -> list[int]:
    async with SessionLocal() as session:
        service = GameLifecycleService(
            session,
            GameRepository(session),
            ParticipationRepository(session),
            NotificationRepository(session),
        )
        return await service.cancel_unbooked_games()


async def mark_booked(client, game: dict, user: dict, body: dict | None = None):
    return await client.post(
        f"{GAMES}/{game['id']}/booked", headers=bearer(user["access_token"]), json=body
    )


async def fetch(client, game: dict) -> dict:
    return (await client.get(f"{GAMES}/{game['id']}")).json()


async def test_pending_booking_shows_on_lists_and_detail(client, host):
    game = await create_game(client, host, booking_status="PENDING")
    assert game["booking_status"] == "PENDING"
    # Lists show it too, so a card can say the venue is not booked yet.
    offset, rows = 0, []
    while not rows:
        page = (await client.get(GAMES, params={"limit": 100, "offset": offset})).json()
        assert page, "the game is missing from the list"
        rows = [g for g in page if g["id"] == game["id"]]
        offset += 100
    assert rows[0]["booking_status"] == "PENDING"


async def test_pending_needs_a_start_more_than_a_day_away(client, host):
    starts = datetime.now(UTC) + timedelta(hours=20)
    response = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(
            starts_at=starts.isoformat(),
            ends_at=(starts + timedelta(hours=2)).isoformat(),
            booking_status="PENDING",
            location={"lat": 26.316, "lng": 127.757, "note": "北谷公園", "area": "北谷町"},
        ),
    )
    assert response.status_code == 422


async def test_host_is_asked_to_book_once_the_game_fills(client, signup, host):
    game = await create_game(client, host, capacity=3, min_players=2, booking_status="PENDING")
    first, second = await signup(), await signup()
    await joined_ok(client, game, first)
    assert await notifications_of(host, "BOOKING_NEEDED") == []

    await joined_ok(client, game, second)

    (note,) = await notifications_of(host, "BOOKING_NEEDED")
    deadline = datetime.fromisoformat(note.data["deadline"])
    starts = datetime.fromisoformat((await fetch(client, game))["starts_at"])
    assert starts - deadline == timedelta(hours=24)
    # Only the host is asked.
    assert await notifications_of(first, "BOOKING_NEEDED") == []


async def test_booked_game_is_not_asked_to_book(client, signup, host):
    game = await create_game(client, host, capacity=2)
    await joined_ok(client, game, await signup())
    assert await notifications_of(host, "BOOKING_NEEDED") == []


async def test_host_marks_it_booked_and_the_game_goes_ahead(client, signup, host):
    game = await create_game(client, host, capacity=4, booking_status="PENDING")
    player = await signup()
    await joined_ok(client, game, player)

    response = await mark_booked(client, game, host, {"court_no": " B "})
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["booking_status"], body["court_no"]) == ("BOOKED", "B")
    # Marking it again is harmless, and keeps the court number.
    assert (await mark_booked(client, game, host)).json()["court_no"] == "B"

    await move_start(game, hours_ahead=23)
    assert game["id"] not in await run_deadline()
    assert (await fetch(client, game))["status"] == "OPEN"


async def test_only_the_host_of_a_live_game_marks_it_booked(client, signup, host):
    game = await create_game(client, host, booking_status="PENDING")
    player = await signup()
    await joined_ok(client, game, player)
    assert (await mark_booked(client, game, player)).status_code == 403
    assert (await client.post(f"{GAMES}/{game['id']}/booked")).status_code == 401
    missing = {"id": 999999999}
    assert (await mark_booked(client, missing, host)).status_code == 404

    await move_start(game, hours_ahead=23)
    assert game["id"] in await run_deadline()
    assert (await mark_booked(client, game, host)).status_code == 409


async def test_unbooked_game_is_cancelled_a_day_ahead_without_a_record(client, signup, host):
    game = await create_game(client, host, capacity=2, min_players=2, booking_status="PENDING")
    player = await signup()
    await joined_ok(client, game, player)
    await move_start(game, hours_ahead=25)
    assert game["id"] not in await run_deadline()

    await move_start(game, hours_ahead=23.5)
    assert game["id"] in await run_deadline()

    body = await fetch(client, game)
    assert (body["status"], body["cancel_reason"]) == ("CANCELLED", "BOOKING_NOT_MADE")
    # Everyone is told, the host too, and nobody is charged for it.
    for user in (host, player):
        (note,) = await notifications_of(user, "GAME_CANCELLED")
        assert note.data == {"reason": "BOOKING_NOT_MADE"}
        assert (await result(game, user)).attendance is None
    assert (await join(client, game, await signup())).status_code == 409


async def test_parallel_workers_cancel_once(client, host):
    game = await create_game(client, host, booking_status="PENDING")
    await move_start(game, hours_ahead=23)

    results = await asyncio.gather(*(run_deadline() for _ in range(4)))
    assert sum(game["id"] in r for r in results) == 1
    assert len(await notifications_of(host, "GAME_CANCELLED")) == 1


async def test_booking_racing_with_the_deadline_has_one_outcome(client, host):
    for _ in range(5):
        game = await create_game(client, host, booking_status="PENDING")
        await move_start(game, hours_ahead=23)

        response, cancelled = await asyncio.gather(mark_booked(client, game, host), run_deadline())
        body = await fetch(client, game)
        if game["id"] in cancelled:
            assert response.status_code == 409
            assert (body["status"], body["booking_status"]) == ("CANCELLED", "PENDING")
        else:
            assert response.status_code == 200
            assert (body["status"], body["booking_status"]) == ("OPEN", "BOOKED")
