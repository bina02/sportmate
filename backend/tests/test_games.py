from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.enums import GameStatus, ParticipationStatus
from app.domain.time import OKINAWA_TZ
from app.models import Game, Participation, Venue
from scripts.seed import seed
from tests.conftest import bearer

GAMES = "/api/v1/games"


def okinawa_time(days_ahead: int, hour: int, minute: int = 0) -> datetime:
    day = datetime.now(OKINAWA_TZ).date() + timedelta(days=days_ahead)
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=OKINAWA_TZ)


@pytest.fixture(scope="session")
async def venue() -> Venue:
    """A seeded venue in Naha. Seeding is idempotent, so this is safe next to test_seed."""
    await seed()
    async with SessionLocal() as session:
        return await session.scalar(
            select(Venue).where(Venue.area == "那覇市").order_by(Venue.id).limit(1)
        )


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


def game_body(**overrides: object) -> dict:
    starts = okinawa_time(7, 19)
    return {
        "title": "週末フットサルしませんか",
        "sport": "futsal",
        "starts_at": starts.isoformat(),
        "ends_at": (starts + timedelta(hours=2)).isoformat(),
        "capacity": 10,
        "skill_level": "BEGINNER",
        "booking_status": "BOOKED",
    } | overrides


async def create_game(client, host: dict, **overrides: object) -> dict:
    response = await client.post(
        GAMES, headers=bearer(host["access_token"]), json=game_body(**overrides)
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_create_game_at_venue(client, host, venue):
    response = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(venue_id=venue.id, court_no="A", fee_note="1人1,000円(現地払い)"),
    )
    assert response.status_code == 201, response.text
    game = response.json()
    assert response.headers["Location"] == f"/games/{game['id']}"

    assert game["title"] == "週末フットサルしませんか"
    assert game["sport"] == {"code": "futsal", "name": "フットサル"}
    assert game["host"] == {"id": host["user"]["id"], "nickname": "ホスト"}
    assert game["venue"]["id"] == venue.id
    assert game["place_name"] == venue.name
    assert game["area"] == "那覇市"  # copied from the venue
    assert game["location"] is None
    # The host holds the first seat.
    assert (game["capacity"], game["current_count"], game["remaining"]) == (10, 1, 9)
    assert game["min_players"] == 8  # futsal default
    assert game["status"] == "OPEN"
    assert game["join_policy"] == "FREE"
    assert game["court_no"] == "A"
    assert game["fee_note"] == "1人1,000円(現地払い)"

    async with SessionLocal() as session:
        rows = (
            await session.scalars(select(Participation).where(Participation.game_id == game["id"]))
        ).all()
    assert [(p.user_id, p.status) for p in rows] == [
        (host["user"]["id"], ParticipationStatus.JOINED)
    ]

    detail = await client.get(f"{GAMES}/{game['id']}")
    assert detail.status_code == 200
    assert detail.json() == game


async def test_create_game_at_pinned_location(client, host):
    game = await create_game(
        client,
        host,
        sport="basketball",
        capacity=6,
        booking_status="NOT_NEEDED",
        join_policy="APPROVAL",
        location={
            "lat": "26.316",
            "lng": "127.757",
            "note": "北谷公園 北側コート",
            "area": "北谷町",
        },
    )
    assert game["venue"] is None
    assert game["location"] == {
        "lat": "26.316000",
        "lng": "127.757000",
        "note": "北谷公園 北側コート",
    }
    assert game["place_name"] == "北谷公園 北側コート"
    assert game["area"] == "北谷町"
    assert game["join_policy"] == "APPROVAL"
    assert game["min_players"] == 6  # basketball default fits within capacity


async def test_default_min_players_never_exceeds_capacity(client, host, venue):
    game = await create_game(client, host, venue_id=venue.id, capacity=4)
    assert game["min_players"] == 4  # futsal's default is 8, capped at the roster size


async def test_create_game_requires_sign_in(client, venue):
    response = await client.post(GAMES, json=game_body(venue_id=venue.id))
    assert response.status_code == 401


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param(
            {"venue_id": 1, "location": {"lat": 26.2, "lng": 127.7, "note": "x", "area": "那覇市"}},
            id="venue and pin",
        ),
        pytest.param(
            {"location": {"lat": 35.68, "lng": 139.76, "note": "東京", "area": "那覇市"}},
            id="pin outside Okinawa",
        ),
        pytest.param(
            {"location": {"lat": 26.2, "lng": 127.7, "note": "x", "area": "大阪市"}},
            id="unknown area",
        ),
        pytest.param({"location": {"lat": 26.2, "lng": 127.7, "note": "x"}}, id="pin without area"),
        pytest.param({"title": "   "}, id="blank title"),
        pytest.param({"capacity": 1}, id="capacity too small"),
        pytest.param({"min_players": 11}, id="min above capacity"),
        pytest.param({"starts_at": "2030-01-01T10:00:00"}, id="naive datetime"),
    ],
)
async def test_create_game_rejects_invalid_input(client, host, venue, overrides):
    # Every case is a venue game unless it sets its own place.
    place = {} if {"venue_id", "location"} & overrides.keys() else {"venue_id": venue.id}
    body = game_body(**place, **overrides)
    response = await client.post(GAMES, headers=bearer(host["access_token"]), json=body)
    assert response.status_code == 422, response.text


@pytest.mark.parametrize(
    ("starts", "duration"),
    [
        pytest.param(timedelta(hours=-1), timedelta(hours=2), id="in the past"),
        pytest.param(timedelta(days=91), timedelta(hours=2), id="too far ahead"),
        pytest.param(timedelta(days=1), timedelta(0), id="ends at start"),
        pytest.param(timedelta(days=1), timedelta(hours=-1), id="ends before start"),
        pytest.param(timedelta(days=1), timedelta(hours=13), id="longer than 12h"),
    ],
)
async def test_create_game_rejects_bad_times(client, host, venue, starts, duration):
    starts_at = datetime.now(OKINAWA_TZ) + starts
    body = game_body(
        venue_id=venue.id,
        starts_at=starts_at.isoformat(),
        ends_at=(starts_at + duration).isoformat(),
    )
    response = await client.post(GAMES, headers=bearer(host["access_token"]), json=body)
    assert response.status_code == 422, response.text


async def test_create_game_with_a_sport_named_by_the_host(client, host, venue):
    game = await create_game(
        client, host, venue_id=venue.id, sport="other", sport_name=" ピックルボール "
    )
    assert game["sport"] == {"code": "other", "name": "ピックルボール"}
    assert game["min_players"] == 2

    listed = (await client.get(GAMES, params={"sport": "other", "limit": 100})).json()
    row = next(g for g in listed if g["id"] == game["id"])
    assert row["sport"]["name"] == "ピックルボール"


@pytest.mark.parametrize(
    "overrides",
    [
        {"sport": "other"},  # the name is required
        {"sport": "other", "sport_name": "  "},
        {"sport": "other", "sport_name": "あ" * 31},
        {"sport": "futsal", "sport_name": "フットサル"},  # only "other" takes a name
    ],
)
async def test_sport_name_goes_with_other_only(client, host, venue, overrides):
    response = await client.post(
        GAMES, headers=bearer(host["access_token"]), json=game_body(venue_id=venue.id, **overrides)
    )
    assert response.status_code == 422


async def test_create_game_needs_a_place(client, host):
    response = await client.post(GAMES, headers=bearer(host["access_token"]), json=game_body())
    assert response.status_code == 422


async def test_create_game_rejects_unknown_sport_or_venue(client, host, venue):
    headers = bearer(host["access_token"])
    sport = await client.post(
        GAMES, headers=headers, json=game_body(venue_id=venue.id, sport="curling")
    )
    assert sport.status_code == 422
    assert "curling" in sport.json()["detail"]

    missing = await client.post(GAMES, headers=headers, json=game_body(venue_id=999_999_999))
    assert missing.status_code == 422
    assert "999999999" in missing.json()["detail"]


async def test_get_missing_game(client):
    assert (await client.get(f"{GAMES}/999999999")).status_code == 404


async def _ids(client, **params: object) -> list[int]:
    response = await client.get(GAMES, params={"limit": 100} | params)
    assert response.status_code == 200, response.text
    return [g["id"] for g in response.json()]


async def test_search_filters(client, host, venue):
    # Day 30 onwards is used by this test only, so other tests' games stay out of the way.
    futsal_naha = await create_game(
        client,
        host,
        venue_id=venue.id,
        starts_at=okinawa_time(31, 19).isoformat(),
        ends_at=okinawa_time(31, 21).isoformat(),
    )
    basket_chatan = await create_game(
        client,
        host,
        sport="basketball",
        location={"lat": 26.316, "lng": 127.757, "note": "公園コート", "area": "北谷町"},
        starts_at=okinawa_time(30, 10).isoformat(),
        ends_at=okinawa_time(30, 12).isoformat(),
    )
    mine = {futsal_naha["id"], basket_chatan["id"]}

    def only_mine(ids: list[int]) -> list[int]:
        return [i for i in ids if i in mine]

    window = {
        "date_from": okinawa_time(30, 0).date().isoformat(),
        "date_to": okinawa_time(32, 0).date().isoformat(),
    }
    # Soonest first.
    assert only_mine(await _ids(client, **window)) == [basket_chatan["id"], futsal_naha["id"]]
    assert only_mine(await _ids(client, sport="futsal", **window)) == [futsal_naha["id"]]
    assert only_mine(await _ids(client, area="北谷町", **window)) == [basket_chatan["id"]]
    assert only_mine(await _ids(client, area="那覇市", sport="basketball", **window)) == []

    day31 = okinawa_time(31, 0).date().isoformat()
    assert only_mine(await _ids(client, date_from=day31, date_to=day31)) == [futsal_naha["id"]]

    # A full game is listed by default and hidden with has_seats.
    async with SessionLocal() as session:
        await session.execute(
            update(Game).where(Game.id == futsal_naha["id"]).values(current_count=Game.capacity)
        )
        await session.commit()
    listed = await client.get(GAMES, params={"sport": "futsal", "limit": 100} | window)
    row = next(g for g in listed.json() if g["id"] == futsal_naha["id"])
    assert row["remaining"] == 0
    assert futsal_naha["id"] not in await _ids(client, has_seats="true")

    # Cancelled games drop out of the list but keep their detail page.
    async with SessionLocal() as session:
        await session.execute(
            update(Game).where(Game.id == basket_chatan["id"]).values(status=GameStatus.CANCELLED)
        )
        await session.commit()
    assert basket_chatan["id"] not in await _ids(client)
    detail = await client.get(f"{GAMES}/{basket_chatan['id']}")
    assert detail.json()["status"] == "CANCELLED"


async def test_search_uses_okinawa_dates(client, host, venue):
    # 00:30 in Okinawa is still the previous day in UTC; it must count as the Okinawa date.
    starts = okinawa_time(40, 0, 30)
    game = await create_game(
        client,
        host,
        venue_id=venue.id,
        starts_at=starts.isoformat(),
        ends_at=(starts + timedelta(hours=2)).isoformat(),
    )
    day = starts.date()
    assert game["id"] in await _ids(client, date_from=day.isoformat(), date_to=day.isoformat())
    previous = (day - timedelta(days=1)).isoformat()
    assert game["id"] not in await _ids(client, date_from=previous, date_to=previous)


async def test_search_hides_started_games(client, host, venue):
    game = await create_game(client, host, venue_id=venue.id)
    async with SessionLocal() as session:
        await session.execute(
            update(Game)
            .where(Game.id == game["id"])
            .values(starts_at=datetime.now(OKINAWA_TZ) - timedelta(hours=1))
        )
        await session.commit()
    assert game["id"] not in await _ids(client)


async def test_search_rejects_reversed_dates(client):
    response = await client.get(GAMES, params={"date_from": "2027-01-10", "date_to": "2027-01-09"})
    assert response.status_code == 422


# --- Friends already coming with the host -------------------------------------------

PARK = {"lat": 26.316, "lng": 127.757, "note": "北谷公園 北側コート", "area": "北谷町"}


async def befriend(a: dict, *others: dict) -> None:
    from tests.test_participations import befriend as _befriend

    await _befriend(a, *others)


async def test_friends_brought_by_the_host_are_seated_at_once(client, host, signup):
    yui, kento = await signup(nickname="ユイ"), await signup(nickname="ケント")
    await befriend(host, yui, kento)
    game = await create_game(
        client,
        host,
        location=PARK,
        capacity=10,
        member_ids=[yui["user"]["id"], kento["user"]["id"]],
    )
    assert game["current_count"] == 3
    assert game["remaining"] == 7

    roster = (await client.get(f"{GAMES}/{game['id']}/participations")).json()
    assert {p["user"]["nickname"] for p in roster["joined"]} == {"ホスト", "ユイ", "ケント"}

    inbox = await client.get("/api/v1/notifications", headers=bearer(yui["access_token"]))
    added = [n for n in inbox.json() if n["game_id"] == game["id"]]
    assert [(n["kind"], n["data"]["by_host"]) for n in added] == [("ADDED_BY_FRIEND", True)]


async def test_only_friends_can_be_brought(client, host, signup):
    stranger = await signup(nickname="知らない人")
    response = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(location=PARK, member_ids=[stranger["user"]["id"]]),
    )
    assert response.status_code == 422
    assert response.json()["detail"] == f"Not your friends: {stranger['user']['id']}"


async def test_brought_friends_must_be_free_and_leave_a_seat_open(client, host, signup):
    yui = await signup(nickname="ユイ")
    await befriend(host, yui)
    other_host = await signup(nickname="別のホスト")
    await befriend(other_host, yui)
    await create_game(client, other_host, location=PARK, member_ids=[yui["user"]["id"]])

    clash = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(location=PARK, member_ids=[yui["user"]["id"]]),
    )
    assert clash.status_code == 409
    assert clash.json()["detail"] == f"Schedule conflict: {yui['user']['id']}"

    no_seat_left = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(
            location=PARK,
            capacity=2,
            starts_at=okinawa_time(8, 19).isoformat(),
            ends_at=okinawa_time(8, 21).isoformat(),
            member_ids=[yui["user"]["id"]],
        ),
    )
    assert no_seat_left.status_code == 422
    assert "at least one seat open" in no_seat_left.text
