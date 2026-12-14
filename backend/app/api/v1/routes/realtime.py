import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.database import SessionLocal
from app.core.security import InvalidTokenError, decode_access_token
from app.realtime.hub import ConnectionHub
from app.repositories.user_repository import UserRepository

router = APIRouter(tags=["realtime"])

# Seconds a new connection has to identify itself.
AUTH_TIMEOUT = 5
# Close code for "not authenticated" (the 4000-4999 range is for applications).
UNAUTHENTICATED = 4401


@router.websocket("/ws")
async def events(socket: WebSocket) -> None:
    """Server-to-client events for one signed-in user.

    The client's first frame is `{"type": "auth", "token": "<access token>"}`; the
    token does not go in the URL, where it would end up in access logs. The server
    answers `{"type": "ready"}` and from then on only sends: new chat messages and
    notifications as JSON objects with a `type`. A text frame `ping` is answered with
    `pong`. Everything is written through the REST API.
    """
    await socket.accept()
    user_id = await _authenticate(socket)
    if user_id is None:
        await socket.close(code=UNAUTHENTICATED)
        return
    hub: ConnectionHub = socket.app.state.hub
    await hub.connect(user_id, socket)
    try:
        await socket.send_json({"type": "ready"})
        while True:
            if await socket.receive_text() == "ping":
                await socket.send_text("pong")
    except WebSocketDisconnect:
        pass
    finally:
        await hub.disconnect(user_id, socket)


async def _authenticate(socket: WebSocket) -> int | None:
    try:
        frame = await asyncio.wait_for(socket.receive_json(), AUTH_TIMEOUT)
        if not isinstance(frame, dict) or frame.get("type") != "auth":
            return None
        user_id = decode_access_token(str(frame.get("token")))
    except (TimeoutError, ValueError, InvalidTokenError, WebSocketDisconnect):
        return None
    async with SessionLocal() as session:
        return user_id if await UserRepository(session).get(user_id) else None
