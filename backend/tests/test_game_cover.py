"""The host's own cover photo for a game, and the preset picture without one."""

import pytest

from tests.conftest import bearer
from tests.test_host_cancel import call_off, fetch
from tests.test_participations import create_game
from tests.test_profile_photos import picture, stored, upload

API = "/api/v1"


@pytest.fixture
async def host(signup, sports) -> dict:
    return await signup(nickname="ホスト")


async def put_cover(client, game: dict, user: dict, data: bytes, **kw):
    return await client.put(
        f"{API}/games/{game['id']}/cover",
        headers=bearer(user["access_token"]),
        files=upload(data, **kw),
    )


async def test_no_upload_means_the_preset_picture(client, host):
    game = await create_game(client, host)
    assert game["cover_url"] is None
    assert (await fetch(client, game))["cover_url"] is None


async def test_host_sets_replaces_and_removes_the_cover(client, host):
    game = await create_game(client, host)

    response = await put_cover(client, game, host, picture(size=(4000, 3000)))
    assert response.status_code == 200, response.text
    first = response.json()["cover_url"]
    assert first.startswith(f"/media/covers/{game['id']}/") and first.endswith(".webp")
    image = stored(first)
    assert (image.format, image.size) == ("WEBP", (1280, 960))

    # Shown in the list and on the game page.
    assert (await fetch(client, game))["cover_url"] == first
    # The host's own list: the public one holds every test's games, and this one may
    # be past its first page.
    listed = (
        await client.get(f"{API}/users/me/games", headers=bearer(host["access_token"]))
    ).json()
    assert next(g for g in listed if g["game"]["id"] == game["id"])["game"]["cover_url"] == first

    second = (await put_cover(client, game, host, picture("PNG"), name="b.png")).json()
    assert second["cover_url"] != first
    assert (await client.get(first)).status_code == 404  # the replaced file is gone

    response = await client.delete(
        f"{API}/games/{game['id']}/cover", headers=bearer(host["access_token"])
    )
    assert response.status_code == 200, response.text
    assert response.json()["cover_url"] is None
    assert (await client.get(second["cover_url"])).status_code == 404


async def test_only_the_host_changes_the_cover(client, signup, host):
    game = await create_game(client, host)
    other = await signup()
    assert (await put_cover(client, game, other, picture())).status_code == 403
    response = await client.delete(
        f"{API}/games/{game['id']}/cover", headers=bearer(other["access_token"])
    )
    assert response.status_code == 403
    assert (await put_cover(client, {"id": 999_999_999}, host, picture())).status_code == 404


async def test_not_an_image_is_refused(client, host):
    game = await create_game(client, host)
    response = await put_cover(client, game, host, b"<svg onload=alert(1)>", name="x.jpg")
    assert response.status_code == 422
    assert (await fetch(client, game))["cover_url"] is None


async def test_a_cancelled_game_keeps_its_cover(client, host):
    game = await create_game(client, host)
    url = (await put_cover(client, game, host, picture())).json()["cover_url"]
    assert (await call_off(client, game, host)).status_code == 204

    assert (await put_cover(client, game, host, picture())).status_code == 409
    assert (await fetch(client, game))["cover_url"] == url
