import pytest
from sqlalchemy import update

from app.core.database import SessionLocal
from app.models import User
from tests.conftest import bearer


async def test_update_profile_changes_only_sent_fields(client, signup):
    account = await signup(home_area="那覇市")
    headers = bearer(account["access_token"])

    response = await client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"bio": "週末フットサル派"},
    )
    assert response.status_code == 200
    me = response.json()
    assert me["bio"] == "週末フットサル派"
    assert me["home_area"] == "那覇市"  # untouched
    assert me["nickname"] == account["user"]["nickname"]

    # null clears an optional field but is ignored for a required one
    response = await client.patch(
        "/api/v1/users/me", headers=headers, json={"home_area": None, "nickname": None}
    )
    assert response.json()["home_area"] is None
    assert response.json()["nickname"] == account["user"]["nickname"]


async def test_update_profile_validates_area_and_ignores_avatar_url(client, signup):
    headers = bearer((await signup())["access_token"])
    response = await client.patch("/api/v1/users/me", headers=headers, json={"home_area": "大阪市"})
    assert response.status_code == 422

    # The avatar is uploaded (test_profile_photos.py), never set to an arbitrary URL.
    response = await client.patch(
        "/api/v1/users/me", headers=headers, json={"avatar_url": "javascript:alert(1)"}
    )
    assert response.status_code == 200
    assert response.json()["avatar_url"] is None


async def test_replace_sports(client, signup, sports):
    headers = bearer((await signup())["access_token"])

    response = await client.put(
        "/api/v1/users/me/sports",
        headers=headers,
        json={
            "sports": [
                {"sport": "futsal", "skill_level": "INTERMEDIATE"},
                {"sport": "soccer", "skill_level": "BEGINNER"},
            ]
        },
    )
    assert response.status_code == 200, response.text
    assert {s["sport"]: s["skill_level"] for s in response.json()["sports"]} == {
        "futsal": "INTERMEDIATE",
        "soccer": "BEGINNER",
    }

    # Replacing drops soccer, keeps futsal with a new level, adds tennis.
    response = await client.put(
        "/api/v1/users/me/sports",
        headers=headers,
        json={
            "sports": [
                {"sport": "futsal", "skill_level": "ADVANCED"},
                {"sport": "tennis", "skill_level": "BEGINNER"},
            ]
        },
    )
    assert {s["sport"]: s["skill_level"] for s in response.json()["sports"]} == {
        "futsal": "ADVANCED",
        "tennis": "BEGINNER",
    }

    me = await client.get("/api/v1/users/me", headers=headers)
    assert len(me.json()["sports"]) == 2

    response = await client.put("/api/v1/users/me/sports", headers=headers, json={"sports": []})
    assert response.json()["sports"] == []


async def test_own_level_cannot_be_any(client, signup, sports):
    """ANY (レベル不問) describes a game, not a player."""
    response = await client.put(
        "/api/v1/users/me/sports",
        headers=bearer((await signup())["access_token"]),
        json={"sports": [{"sport": "futsal", "skill_level": "ANY"}]},
    )
    assert response.status_code == 422


async def test_replace_sports_rejects_unknown_or_repeated_codes(client, signup, sports):
    headers = bearer((await signup())["access_token"])
    unknown = await client.put(
        "/api/v1/users/me/sports",
        headers=headers,
        json={"sports": [{"sport": "curling", "skill_level": "BEGINNER"}]},
    )
    assert unknown.status_code == 422
    assert "curling" in unknown.json()["detail"]

    repeated = await client.put(
        "/api/v1/users/me/sports",
        headers=headers,
        json={
            "sports": [
                {"sport": "futsal", "skill_level": "BEGINNER"},
                {"sport": "futsal", "skill_level": "ADVANCED"},
            ]
        },
    )
    assert repeated.status_code == 422


@pytest.mark.parametrize("code", ["other", "free"])
async def test_game_only_sports_are_not_profile_sports(client, signup, sports, code):
    user = await signup()
    response = await client.put(
        "/api/v1/users/me/sports",
        headers=bearer(user["access_token"]),
        json={"sports": [{"sport": code, "skill_level": "BEGINNER"}]},
    )
    assert response.status_code == 422


async def test_public_profile_hides_private_fields(client, signup, sports):
    viewer = await signup()
    target = await signup(home_area="沖縄市")
    await client.put(
        "/api/v1/users/me/sports",
        headers=bearer(target["access_token"]),
        json={"sports": [{"sport": "basketball", "skill_level": "ADVANCED"}]},
    )

    path = f"/api/v1/users/{target['user']['id']}"
    assert (await client.get(path)).status_code == 401

    response = await client.get(path, headers=bearer(viewer["access_token"]))
    assert response.status_code == 200
    profile = response.json()
    assert profile["home_area"] == "沖縄市"
    assert profile["sports"] == [{"sport": "basketball", "skill_level": "ADVANCED"}]
    assert "email" not in profile and "birth_date" not in profile

    missing = await client.get("/api/v1/users/999999999", headers=bearer(viewer["access_token"]))
    assert missing.status_code == 404


async def test_reference_lists(client, sports):
    sports_list = (await client.get("/api/v1/sports")).json()
    assert {s["code"] for s in sports_list} >= {"soccer", "futsal", "tennis", "pickleball"}
    # Featured sports (the game form's buttons) come first.
    flags = [s["featured"] for s in sports_list]
    assert flags == sorted(flags, reverse=True) and True in flags and False in flags
    areas = (await client.get("/api/v1/areas")).json()
    assert len(areas) == 41 and "那覇市" in areas


async def test_change_handle(client, signup):
    a, b = await signup(), await signup()
    headers = bearer(a["access_token"])
    # Every account has one from the start.
    assert a["user"]["handle"] and a["user"]["handle"] != b["user"]["handle"]
    wanted = f"new_{a['user']['handle'][-10:]}"

    r = await client.patch("/api/v1/users/me", headers=headers, json={"handle": f"@{wanted}"})
    assert r.status_code == 200, r.text
    assert r.json()["handle"] == wanted
    # null and one's own current handle change nothing.
    for same in (None, wanted):
        r = await client.patch("/api/v1/users/me", headers=headers, json={"handle": same})
        assert (r.status_code, r.json()["handle"]) == (200, wanted)

    r = await client.patch(
        "/api/v1/users/me", headers=headers, json={"handle": b["user"]["handle"], "bio": "x"}
    )
    assert (r.status_code, r.json()["detail"]) == (409, "handle_taken")
    me = (await client.get("/api/v1/users/me", headers=headers)).json()
    assert (me["handle"], me["bio"]) == (wanted, None)  # nothing of the request was saved

    r = await client.patch("/api/v1/users/me", headers=headers, json={"handle": "No Good!"})
    assert r.status_code == 422


async def test_reserved_handles(client, signup):
    a, b = await signup(), await signup()
    r = await client.patch(
        "/api/v1/users/me", headers=bearer(a["access_token"]), json={"handle": "Admin"}
    )
    assert (r.status_code, r.json()["detail"]) == (422, "this handle is reserved")

    # An account given a reserved handle by hand (the admin's) keeps saving its profile:
    # the app sends the unchanged handle with every save.
    async with SessionLocal() as session:
        await session.execute(
            update(User).where(User.id == b["user"]["id"]).values(handle="administrator")
        )
        await session.commit()
    r = await client.patch(
        "/api/v1/users/me",
        headers=bearer(b["access_token"]),
        json={"handle": "administrator", "bio": "運営です"},
    )
    assert (r.status_code, r.json()["handle"], r.json()["bio"]) == (
        200,
        "administrator",
        "運営です",
    )
