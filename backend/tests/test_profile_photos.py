import io
from pathlib import Path

from PIL import Image
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.domain.images import MAX_UPLOAD_BYTES
from app.models import UserPhoto
from app.services.profile_photo_service import MAX_PROFILE_PHOTOS
from tests.conftest import bearer


def picture(fmt: str = "JPEG", size: tuple[int, int] = (1200, 800), **save: object) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (30, 120, 200)).save(out, fmt, **save)
    return out.getvalue()


def stored(url: str) -> Image.Image:
    settings = get_settings()
    key = url.removeprefix(settings.media_base_url + "/")
    return Image.open(Path(settings.media_dir) / key)


def upload(data: bytes, name: str = "photo.jpg", content_type: str = "image/jpeg") -> dict:
    return {"file": (name, data, content_type)}


async def test_avatar_is_cropped_square_webp_and_replaced(client, signup):
    headers = bearer((await signup())["access_token"])

    response = await client.post(
        "/api/v1/users/me/avatar", headers=headers, files=upload(picture())
    )
    assert response.status_code == 200, response.text
    first = response.json()["avatar_url"]
    assert first.startswith("/media/avatars/") and first.endswith(".webp")
    image = stored(first)
    assert (image.format, image.size) == ("WEBP", (400, 400))

    # Served by the API in local mode (CloudFront + S3 on AWS).
    assert (await client.get(first)).status_code == 200

    response = await client.post(
        "/api/v1/users/me/avatar", headers=headers, files=upload(picture("PNG"), "a.png")
    )
    second = response.json()["avatar_url"]
    assert second != first
    # The replaced file is gone.
    assert (await client.get(first)).status_code == 404

    response = await client.delete("/api/v1/users/me/avatar", headers=headers)
    assert response.json()["avatar_url"] is None
    assert (await client.get(second)).status_code == 404


async def test_upload_strips_exif_and_applies_orientation(client, signup):
    headers = bearer((await signup())["access_token"])
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotate 90° clockwise to display
    exif[0x010F] = "PhoneMaker"
    data = picture(size=(1200, 800), exif=exif.tobytes())

    response = await client.post("/api/v1/users/me/photos", headers=headers, files=upload(data))
    assert response.status_code == 201, response.text
    image = stored(response.json()["photos"][0]["url"])
    assert image.size == (800, 1200)  # turned upright
    assert not image.getexif()


async def test_large_photo_is_shrunk_to_fit(client, signup):
    headers = bearer((await signup())["access_token"])
    response = await client.post(
        "/api/v1/users/me/photos", headers=headers, files=upload(picture(size=(4000, 3000)))
    )
    assert stored(response.json()["photos"][0]["url"]).size == (1600, 1200)


async def test_rejects_what_is_not_an_image(client, signup):
    headers = bearer((await signup())["access_token"])
    for data, name, content_type in [
        (
            b"<svg xmlns='http://www.w3.org/2000/svg'><script>1</script></svg>",
            "a.svg",
            "image/svg+xml",
        ),
        (b"MZ\x90\x00 not really a jpeg", "evil.jpg", "image/jpeg"),  # lies about its type
        (picture("GIF"), "a.gif", "image/gif"),
        (picture()[:2000], "cut.jpg", "image/jpeg"),  # truncated
    ]:
        response = await client.post(
            "/api/v1/users/me/avatar", headers=headers, files=upload(data, name, content_type)
        )
        assert response.status_code == 422, name
    assert (await client.get("/api/v1/users/me", headers=headers)).json()["avatar_url"] is None


async def test_rejects_decompression_bomb(client, signup):
    headers = bearer((await signup())["access_token"])
    # A few KB on the wire, 100 MP once decoded.
    bomb = picture("PNG", size=(10_000, 10_000), optimize=True)
    assert len(bomb) < 1_000_000
    response = await client.post(
        "/api/v1/users/me/avatar", headers=headers, files=upload(bomb, "bomb.png", "image/png")
    )
    assert response.status_code == 422


async def test_rejects_too_large_file(client, signup):
    headers = bearer((await signup())["access_token"])
    data = picture() + b"\0" * MAX_UPLOAD_BYTES
    response = await client.post("/api/v1/users/me/avatar", headers=headers, files=upload(data))
    assert response.status_code == 413


async def test_photos_are_limited_and_deletable(client, signup):
    account = await signup()
    headers = bearer(account["access_token"])
    small = picture(size=(300, 200))
    for _ in range(MAX_PROFILE_PHOTOS):
        response = await client.post(
            "/api/v1/users/me/photos", headers=headers, files=upload(small)
        )
        assert response.status_code == 201
    response = await client.post("/api/v1/users/me/photos", headers=headers, files=upload(small))
    assert response.status_code == 409

    photos = (await client.get("/api/v1/users/me", headers=headers)).json()["photos"]
    assert len(photos) == MAX_PROFILE_PHOTOS
    response = await client.delete(f"/api/v1/users/me/photos/{photos[0]['id']}", headers=headers)
    assert [p["id"] for p in response.json()["photos"]] == [p["id"] for p in photos[1:]]
    assert (await client.get(photos[0]["url"])).status_code == 404

    # Others see them on the profile.
    viewer = bearer((await signup())["access_token"])
    profile = (await client.get(f"/api/v1/users/{account['user']['id']}", headers=viewer)).json()
    assert len(profile["photos"]) == MAX_PROFILE_PHOTOS - 1

    # Someone else's photo can't be deleted.
    response = await client.delete(f"/api/v1/users/me/photos/{photos[1]['id']}", headers=viewer)
    assert response.status_code == 404


async def test_uploads_need_login(client):
    response = await client.post("/api/v1/users/me/avatar", files=upload(picture()))
    assert response.status_code == 401


async def test_account_deletion_removes_pictures(client, signup):
    account = await signup()
    headers = bearer(account["access_token"])
    await client.post("/api/v1/users/me/avatar", headers=headers, files=upload(picture()))
    me = (
        await client.post("/api/v1/users/me/photos", headers=headers, files=upload(picture()))
    ).json()
    urls = [me["avatar_url"], me["photos"][0]["url"]]

    response = await client.request(
        "DELETE", "/api/v1/users/me", headers=headers, json={"password": account["password"]}
    )
    assert response.status_code == 204, response.text

    # The account row stays (anonymised), so the photo rows can't go by cascade.
    async with SessionLocal() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(UserPhoto)
            .where(UserPhoto.user_id == account["user"]["id"])
        )
    assert count == 0
    for url in urls:
        assert (await client.get(url)).status_code == 404
