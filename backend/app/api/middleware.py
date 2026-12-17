"""Pure ASGI middleware that turns requests away before the app reads them.

`BodySizeLimitMiddleware`: request bodies over a size limit.
`OriginVerifyMiddleware`: requests that did not come through our CloudFront.
`UploadAuthMiddleware`: picture uploads without a valid access token.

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

import hmac
import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.security import InvalidTokenError, decode_access_token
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


def _is_multipart(scope: Scope) -> bool:
    for name, value in scope["headers"]:
        if name == b"content-type":
            return value.lower().startswith(b"multipart/form-data")
    return False


async def _send_json(
    send: Send, status: int, detail: str, extra: tuple[tuple[bytes, bytes], ...] = ()
) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                *extra,
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


async def _refuse(send: Send, limit: int) -> None:
    detail = (
        "Image must be 10 MB or less"
        if limit == MAX_MULTIPART_BYTES
        else "Request body is too large"
    )
    # The rest of the body is not read, so the connection cannot be reused.
    await _send_json(send, 413, detail, ((b"connection", b"close"),))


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


ORIGIN_VERIFY_HEADER = b"x-origin-verify"


class OriginVerifyMiddleware:
    """403 for a request without CloudFront's secret header (ORIGIN_VERIFY_SECRET).

    The security group admits CloudFront's origin-facing addresses, which every
    CloudFront distribution shares, so anyone could point a distribution of their own
    at the server and skip ours (and its X-Forwarded-For, which the per-IP limits
    trust). Only our distribution adds the header. `exempt` paths are left open: the
    health check, which Docker and the deploy script call on 127.0.0.1.
    """

    def __init__(self, app: ASGIApp, secret: str, exempt: frozenset[str] = frozenset()) -> None:
        self.app = app
        self.secret = secret.encode()
        self.exempt = exempt

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket") or scope["path"] in self.exempt:
            await self.app(scope, receive, send)
            return
        given = next(
            (value for name, value in scope["headers"] if name == ORIGIN_VERIFY_HEADER), b""
        )
        if hmac.compare_digest(given, self.secret):
            await self.app(scope, receive, send)
            return
        if scope["type"] == "websocket":
            # Closing before accepting makes the server answer the handshake with 403.
            await send({"type": "websocket.close", "code": 1008})
            return
        body = json.dumps({"detail": "Forbidden"}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class UploadAuthMiddleware:
    """401 for a multipart upload without a valid access token, before the body is read.

    Every multipart route (the picture uploads) needs a signed-in user, but FastAPI
    parses the form before it runs the route's auth dependency, so an anonymous client
    could still make the server receive and spool up to 10 MB per request. Checking the
    token's signature here costs no database work; the route still loads the user and
    turns away deleted accounts.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not _is_multipart(scope):
            await self.app(scope, receive, send)
            return
        auth = next((v for n, v in scope["headers"] if n == b"authorization"), b"")
        scheme, _, token = auth.decode("latin-1").partition(" ")
        try:
            if scheme.lower() != "bearer" or not token:
                raise InvalidTokenError("no bearer token")
            decode_access_token(token.strip())
        except InvalidTokenError:
            await _send_json(
                send,
                401,
                "Not authenticated",
                # The body is not read, so the connection cannot be reused.
                ((b"www-authenticate", b"Bearer"), (b"connection", b"close")),
            )
            return
        await self.app(scope, receive, send)
