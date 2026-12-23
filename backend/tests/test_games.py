from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.database import SessionLocal
from app.domain.enums import GameStatus, ParticipationStatus
from app.domain.time import OKINAWA_TZ
from app.models import Game, Participation, Venue
from app.repositories.game_repository import GameRepository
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


async def test_host_cannot_bring_friends_or_allow_groups(client, host, signup, venue):
    """Seating friends at creation and applying together are gone: older fields are ignored."""
    friend = await signup(nickname="とも")
    response = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(venue_id=venue.id, member_ids=[friend["user"]["id"]], allow_companions=True),
    )
    assert response.status_code == 201, response.text
    game = response.json()
    assert game["current_count"] == 1
    assert game["allow_companions"] is False
    assert game["max_group_size"] == 1


async def test_create_game_at_venue(client, host, venue):
    response = await client.post(
        GAMES,
        headers=bearer(host["access_token"]),
        json=game_body(
            venue_id=venue.id,
            court_no="A",
            fee_note="1人1,000円(現地払い)",
            tagline="  初心者歓迎！終わったらご飯行きましょう ",
        ),
    )
    assert response.status_code == 201, response.text
    game = response.json()
    assert response.headers["Location"] == f"/games/{game['id']}"

    assert game["title"] == "週末フットサルしませんか"
    assert game["tagline"] == "初心者歓迎！終わったらご飯行きましょう"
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


async def test_game_open_to_every_level(client, host, venue):
    game = await create_game(client, host, venue_id=venue.id, skill_level="ANY")
    assert game["skill_level"] == "ANY"

    detail = await client.get(f"{GAMES}/{game['id']}")
    assert detail.json()["skill_level"] == "ANY"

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
        pytest.param({"tagline": "あ" * 31}, id="tagline too long"),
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


async def test_create_a_free_sport_game(client, host, venue):
    game = await create_game(client, host, venue_id=venue.id, sport="free")
    assert game["sport"] == {"code": "free", "name": "フリースポーツ"}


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
    both = await _ids(client, sports="basketball, futsal", **window)
    assert only_mine(both) == [basket_chatan["id"], futsal_naha["id"]]
    assert only_mine(await _ids(client, sports="tennis,futsal", **window)) == [futsal_naha["id"]]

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


# The seeded venue is in Naha; these spots are measured from Naha (Kencho-mae).
NAHA = {"lat": 26.2124, "lng": 127.6792}


async def _rows(client, **params: object) -> list[dict]:
    response = await client.get(GAMES, params={"limit": 100} | params)
    assert response.status_code == 200, response.text
    return response.json()


async def test_search_nearest_first_with_distance(client, host, venue):
    async with SessionLocal() as session:
        mapped_venue = await session.scalar(
            select(Venue)
            .where(Venue.area == "那覇市", Venue.lat.is_not(None))
            .order_by(Venue.id)
            .limit(1)
        )
    # Days 50-52 are used by this test only.
    window = {
        "date_from": okinawa_time(50, 0).date().isoformat(),
        "date_to": okinawa_time(52, 0).date().isoformat(),
    }
    nago = await create_game(  # about 60 km north, but the soonest
        client,
        host,
        location={"lat": 26.5917, "lng": 127.9775, "note": "名護の公園", "area": "名護市"},
        starts_at=okinawa_time(50, 10).isoformat(),
        ends_at=okinawa_time(50, 12).isoformat(),
    )
    chatan = await create_game(  # about 13 km north
        client,
        host,
        location={"lat": 26.316, "lng": 127.757, "note": "公園コート", "area": "北谷町"},
        starts_at=okinawa_time(51, 10).isoformat(),
        ends_at=okinawa_time(51, 12).isoformat(),
    )
    at_venue = await create_game(  # in Naha, measured to the venue
        client,
        host,
        venue_id=mapped_venue.id,
        starts_at=okinawa_time(52, 10).isoformat(),
        ends_at=okinawa_time(52, 12).isoformat(),
    )
    mine = {nago["id"], chatan["id"], at_venue["id"]}

    def only_mine(rows: list[dict]) -> list[dict]:
        return [r for r in rows if r["id"] in mine]

    # Soonest first by default, with no distances.
    soon = only_mine(await _rows(client, **window))
    assert [r["id"] for r in soon] == [nago["id"], chatan["id"], at_venue["id"]]
    assert all(r["distance_m"] is None for r in soon)

    # With a position: nearest first, each with its distance.
    near = only_mine(await _rows(client, sort="near", **NAHA, **window))
    assert [r["id"] for r in near] == [at_venue["id"], chatan["id"], nago["id"]]
    by_id = {r["id"]: r["distance_m"] for r in near}
    assert by_id[at_venue["id"]] < 10_000
    assert 11_000 < by_id[chatan["id"]] < 16_000
    assert 45_000 < by_id[nago["id"]] < 65_000

    # A position without sort=near keeps the order but still shows distances.
    soon_with_distance = only_mine(await _rows(client, **NAHA, **window))
    assert [r["id"] for r in soon_with_distance] == [nago["id"], chatan["id"], at_venue["id"]]
    assert all(r["distance_m"] is not None for r in soon_with_distance)

    # A venue with no coordinates has no distance: last when nearest first, out of a radius.
    async with SessionLocal() as session:
        # The seed data has one venue whose location is not known (石川屋内運動場).
        unplaced_id = await session.scalar(
            select(Venue.id).where(Venue.lat.is_(None)).order_by(Venue.id).limit(1)
        )
    assert unplaced_id is not None
    unmapped = await create_game(
        client,
        host,
        venue_id=unplaced_id,
        starts_at=okinawa_time(50, 8).isoformat(),
        ends_at=okinawa_time(50, 9).isoformat(),
    )
    mine.add(unmapped["id"])
    near = only_mine(await _rows(client, sort="near", **NAHA, **window))
    assert near[-1] == {**near[-1], "id": unmapped["id"], "distance_m": None}

    # Radius filter.
    within_20 = only_mine(await _rows(client, sort="near", radius_km=20, **NAHA, **window))
    assert [r["id"] for r in within_20] == [at_venue["id"], chatan["id"]]


async def test_moving_a_venue_moves_its_games_for_distance_search(client, host, venue):
    game = await create_game(client, host, venue_id=venue.id)
    async with SessionLocal() as session:
        stored = await session.get(Game, game["id"])
        assert (stored.point_lat, stored.point_lng) == (venue.lat, venue.lng)

        # What the seed does after a venue's coordinates change; rolled back, as the
        # venues are shared with the other tests.
        await session.execute(update(Venue).where(Venue.id == venue.id).values(lat=26.5917))
        await GameRepository(session).refresh_venue_points()
        point = await session.scalar(select(Game.point_lat).where(Game.id == game["id"]))
        assert float(point) == 26.5917
        await session.rollback()


async def test_search_within_hours(client, host, venue):
    soon = datetime.now(OKINAWA_TZ).replace(microsecond=0) + timedelta(hours=2)
    later = soon + timedelta(hours=3)
    in_two = await create_game(
        client,
        host,
        venue_id=venue.id,
        starts_at=soon.isoformat(),
        ends_at=(soon + timedelta(hours=1)).isoformat(),
    )
    in_five = await create_game(
        client,
        host,
        location={"lat": 26.316, "lng": 127.757, "note": "公園コート", "area": "北谷町"},
        starts_at=later.isoformat(),
        ends_at=(later + timedelta(hours=1)).isoformat(),
    )
    ids = await _ids(client, within_hours=3)
    assert in_two["id"] in ids
    assert in_five["id"] not in ids
    assert in_five["id"] in await _ids(client, within_hours=6)


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "near"},
        {"radius_km": 5},
        {"lat": 26.2},
        {"sort": "near", "lat": 26.2, "lng": 127.6, "radius_km": 0},
        {"within_hours": 0},
        {"sort": "far"},
    ],
)
async def test_search_rejects_bad_location_params(client, params):
    response = await client.get(GAMES, params=params)
    assert response.status_code == 422
