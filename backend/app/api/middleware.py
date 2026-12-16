"""Pure ASGI middleware that turns requests away before the app reads them.

`BodySizeLimitMiddleware`: request bodies over a size limit.

FastAPI reads and parses the whole body (a multipart upload is spooled to disk) before
it resolves a route's dependencies, so a size check in a dependency runs too late: an
anonymous client could already have streamed gigabytes. This middleware sits in front
of the app and answers 413 itself:

- from `Content-Length`, before a byte of the body is read;
- for a body without one (chunked), by counting what arrives and stopping once the
  count passes the limit.

Multipart bodies (the picture uploads, docs/media.md) may be as large as an image
plus room for the multipart framing; every other body is far smaller (JSON).
"""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.domain.images import MAX_UPLOAD_BYTES

# Room for the multipart boundary and part headers around the file.
MULTIPART_OVERHEAD = 16 * 1024
MAX_MULTIPART_BYTES = MAX_UPLOAD_BYTES + MULTIPART_OVERHEAD
# JSON bodies: the largest real one (a game with its description) is a few KB.
MAX_OTHER_BYTES = 1024 * 1024


class _TooLarge(Exception):
    pass


def body_limit(scope: Scope) -> int:
    """The most bytes this request's body may have."""
    for name, value in scope["headers"]:
        if name == b"content-type":
            if value.lower().startswith(b"multipart/form-data"):
                return MAX_MULTIPART_BYTES
            break
    return MAX_OTHER_BYTES


async def _refuse(send: Send, limit: int) -> None:
    detail = (
        "Image must be 10 MB or less"
        if limit == MAX_MULTIPART_BYTES
        else "Request body is too large"
    )
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                # The rest of the body is not read, so the connection cannot be reused.
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = body_limit(scope)
        for name, value in scope["headers"]:
            if name == b"content-length":
                if value.isdigit() and int(value) > limit:
                    await _refuse(send, limit)
                    return
                break

        received = 0
        exceeded = False
        started = False

        async def counting_receive() -> Message:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    raise _TooLarge
            return message

        async def guarded_send(message: Message) -> None:
            nonlocal started
            if exceeded and not started:
                return  # the app's own error for the broken read; ours goes out below
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            # The app may let _TooLarge through or wrap it (a 400 for a body it could
            # not parse); either way it is ours to answer.
            if not exceeded:
                raise
        if exceeded and not started:
            await _refuse(send, limit)
