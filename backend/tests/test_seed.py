from scripts.seed import DEFAULT_VENUES_CSV, SPORTS, load_venues, parse_venue_row, seed


def test_parse_strips_municipality_annotation():
    row = {
        "name": "かいぎんフィールド国頭",
        "municipality": "国頭村(名称から推定)",
        "venue_type": "サッカー場",
        "sports": "soccer",
        "lat": "",
        "lng": "",
        "source_url": "https://example.com",
        "notes": "キャンプ受入実績",
    }
    venue = parse_venue_row(row)
    assert venue["area"] == "国頭村"
    assert venue["notes"] == "市町村: 名称から推定 / キャンプ受入実績"
    assert venue["lat"] is None


def test_parse_splits_multi_sport_values():
    row = {"name": "x", "municipality": "沖縄市", "sports": "basketball|badminton|tennis"}
    assert parse_venue_row(row)["sports"] == ["basketball", "badminton", "tennis"]


def test_seed_file_has_41_unique_venues():
    venues = load_venues(DEFAULT_VENUES_CSV)
    assert len(venues) == 41
    assert len({v["name"] for v in venues}) == 41


async def test_seed_is_idempotent_and_searchable(client):
    assert await seed() == (len(SPORTS), 41)
    assert await seed() == (len(SPORTS), 41)

    response = await client.get("/api/v1/venues", params={"limit": 100})
    assert response.status_code == 200
    assert len(response.json()) == 41

    response = await client.get("/api/v1/venues", params={"sport": "basketball", "area": "那覇市"})
    names = {v["name"] for v in response.json()}
    assert "新都心公園バスケットコート" in names
    assert all("basketball" in v["sports"] for v in response.json())
