"""Oversized request bodies are refused before the app reads them (app/api/middleware.py)."""

from app.api.middleware import MAX_MULTIPART_BYTES, MAX_OTHER_BYTES
from tests.conftest import bearer

AVATAR = "/api/v1/users/me/avatar"
MULTIPART = "multipart/form-data; boundary=x"
MB = 1024 * 1024


# The start of a well-formed upload, so the multipart parser keeps reading.
FILE_PART = (
    b"--x\r\n"
    b'Content-Disposition: form-data; name="file"; filename="a.jpg"\r\n'
    b"Content-Type: image/jpeg\r\n\r\n"
)


class Body:
    """A request body that counts how much of it the server pulled."""

    def __init__(self, total: int, chunk: int = MB, start: bytes = b"") -> None:
        self.total, self.chunk, self.start, self.sent = total, chunk, start, 0

    async def __aiter__(self):
        while self.sent < self.total:
            part = min(self.chunk, self.total - self.sent)
            data = (self.start if self.sent == 0 else b"") + b"\0" * part
            self.sent += part
            yield data


async def test_large_content_length_is_refused_unread_and_before_auth(client):
    body = Body(MAX_MULTIPART_BYTES + 1)
    response = await client.post(
        AVATAR,
        content=body,
        headers={"Content-Type": MULTIPART, "Content-Length": str(body.total)},
    )
    assert response.status_code == 413  # not 401: nothing about the request was looked at
    assert response.json()["detail"] == "Image must be 10 MB or less"
    assert body.sent == 0


async def test_chunked_body_is_cut_off_once_over_the_limit(client, signup):
    headers = bearer((await signup())["access_token"])
    body = Body(MAX_MULTIPART_BYTES * 3, start=FILE_PART)
    # No Content-Length: httpx sends it chunked.
    response = await client.post(
        AVATAR, content=body, headers={"Content-Type": MULTIPART} | headers
    )
    assert response.status_code == 413
    # Reading stopped at the first chunk past the limit.
    assert body.sent <= MAX_MULTIPART_BYTES + MB


async def test_other_bodies_have_a_smaller_limit(client, signup):
    headers = bearer((await signup())["access_token"])
    too_big = b'{"bio": "' + b"a" * MAX_OTHER_BYTES + b'"}'
    response = await client.patch(
        "/api/v1/users/me",
        content=too_big,
        headers=headers | {"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["detail"] == "Request body is too large"

    # Chunked, too: a JSON endpoint does not get to read a 3 MB body either.
    body = Body(3 * MB, chunk=64 * 1024)
    response = await client.post(
        "/api/v1/auth/login", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413
    assert body.sent <= MAX_OTHER_BYTES + 64 * 1024

    # An ordinary request is untouched.
    response = await client.patch("/api/v1/users/me", headers=headers, json={"bio": "よろしく"})
    assert response.status_code == 200


async def test_upload_without_a_valid_token_is_refused_unread(client):
    for auth in ({}, {"Authorization": "Bearer not-a-token"}, {"Authorization": "Basic eDp5"}):
        body = Body(5 * MB, start=FILE_PART)
        response = await client.post(
            AVATAR,
            content=body,
            headers={"Content-Type": MULTIPART, "Content-Length": str(body.total)} | auth,
        )
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert body.sent == 0
