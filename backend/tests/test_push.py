import base64
import json
import os
from collections import Counter
from datetime import UTC, datetime, timedelta

import pytest
from aiohttp import web
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from multidict import CIMultiDict
from sqlalchemy import event, select

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.domain.enums import NotificationKind
from app.domain.notifications import Notification
from app.models import PushSubscription
from app.repositories.game_repository import GameRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.push_subscription_repository import PushSubscriptionRepository
from app.services.notifications import LogNotifier, NotificationDispatcher
from app.services.web_push import (
    DEFAULT_TTL_SECONDS,
    FanOutNotifier,
    SubscriptionGoneError,
    VapidPushSender,
    WebPushNotifier,
    time_to_live,
)
from scripts.vapid_keys import generate
from tests.conftest import bearer
from tests.test_participations import create_game
from tests.test_social import uid

API = "/api/v1/push"


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def device_keys() -> dict[str, str]:
    """Keys a browser would hand over with its subscription."""
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return {"p256dh": b64url(public), "auth": b64url(os.urandom(16))}


def fcm_endpoint() -> str:
    return f"https://fcm.googleapis.com/fcm/send/{b64url(os.urandom(12))}"


async def register(client, user: dict, endpoint: str):
    return await client.put(
        f"{API}/subscriptions",
        headers=bearer(user["access_token"]),
        json={"endpoint": endpoint, "expirationTime": None, "keys": device_keys()},
    )


async def owner_of(endpoint: str) -> int | None:
    async with SessionLocal() as session:
        return await session.scalar(
            select(PushSubscription.user_id).where(PushSubscription.endpoint == endpoint)
        )


async def test_config_has_no_key_until_push_is_set_up(client, monkeypatch):
    assert (await client.get(f"{API}/config")).json() == {"public_key": None}

    public, private = generate()
    settings = get_settings()
    monkeypatch.setattr(settings, "vapid_public_key", public)
    monkeypatch.setattr(settings, "vapid_private_key", private)
    monkeypatch.setattr(settings, "vapid_subject", "mailto:ops@example.com")
    assert (await client.get(f"{API}/config")).json() == {"public_key": public}


async def test_device_registers_moves_between_accounts_and_leaves(client, signup):
    a, b = await signup(), await signup()
    endpoint = fcm_endpoint()

    assert (await register(client, a, endpoint)).status_code == 204
    assert (await register(client, a, endpoint)).status_code == 204
    assert await owner_of(endpoint) == uid(a)

    # Someone else signs in on the same phone: the device is theirs now.
    assert (await register(client, b, endpoint)).status_code == 204
    assert await owner_of(endpoint) == uid(b)

    # The earlier account cannot take it off.
    params = {"endpoint": endpoint}
    await client.delete(f"{API}/subscriptions", headers=bearer(a["access_token"]), params=params)
    assert await owner_of(endpoint) == uid(b)

    response = await client.delete(
        f"{API}/subscriptions", headers=bearer(b["access_token"]), params=params
    )
    assert response.status_code == 204
    assert await owner_of(endpoint) is None


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://example.com/push",
        "https://fcm.googleapis.com.example.com/x",
        "https://169.254.169.254/latest",
    ],
)
async def test_only_push_service_endpoints_are_accepted(client, signup, endpoint):
    user = await signup()
    assert (await register(client, user, endpoint)).status_code == 422


async def test_registering_needs_a_signed_in_user(client):
    response = await client.put(
        f"{API}/subscriptions", json={"endpoint": fcm_endpoint(), "keys": device_keys()}
    )
    assert response.status_code == 401


class FakeSender:
    def __init__(self, gone: set[str] = frozenset(), broken: set[str] = frozenset()) -> None:
        self.sent: list[tuple[str, dict, int, str]] = []
        self._gone, self._broken = gone, broken

    async def send(self, subscription, payload: str, *, ttl: int, urgency: str) -> None:
        if subscription.endpoint in self._gone:
            raise SubscriptionGoneError(subscription.endpoint)
        if subscription.endpoint in self._broken:
            raise RuntimeError("push service unavailable")
        self.sent.append((subscription.endpoint, json.loads(payload), ttl, urgency))


async def test_notifier_sends_to_every_device_and_forgets_gone_ones(client, signup, sports):
    host, player = await signup(nickname="ホスト"), await signup()
    game = await create_game(client, host, title="朝のフットサル")
    alive, gone, broken = fcm_endpoint(), fcm_endpoint(), fcm_endpoint()
    for endpoint in (alive, gone, broken):
        await register(client, player, endpoint)

    expires_at = datetime.now(UTC) + timedelta(minutes=20)
    notification = Notification(
        user_id=uid(player),
        kind=NotificationKind.SEAT_OFFERED,
        dedupe_key="test",
        game_id=game["id"],
        data={"expires_at": expires_at.isoformat()},
        id=1,
        created_at=datetime.now(UTC),
    )
    sender = FakeSender(gone={gone}, broken={broken})
    async with SessionLocal() as session:
        notifier = WebPushNotifier(
            PushSubscriptionRepository(session), GameRepository(session), sender
        )
        await notifier.prepare([notification])
        await notifier.send(notification)
        await notifier.send(notification)  # the gone device is not tried again
        await notifier.finish()
        await session.commit()

    assert [s[0] for s in sender.sent] == [alive, alive]
    _, payload, ttl, urgency = sender.sent[0]
    assert payload["kind"] == "SEAT_OFFERED"
    assert payload["game_title"] == "朝のフットサル"
    assert payload["created_at"] == notification.created_at.isoformat()
    assert payload["data"]["expires_at"] == expires_at.isoformat()
    assert 0 < ttl <= 20 * 60
    assert urgency == "high"
    # A dead device is dropped; one whose service failed once is kept.
    assert await owner_of(gone) is None
    assert await owner_of(broken) == uid(player)


async def test_user_without_devices_is_skipped(signup):
    user = await signup()
    sender = FakeSender()
    async with SessionLocal() as session:
        notifier = WebPushNotifier(
            PushSubscriptionRepository(session), GameRepository(session), sender
        )
        notification = Notification(
            user_id=uid(user), kind=NotificationKind.FRIEND_REQUEST, dedupe_key="x"
        )
        await notifier.prepare([notification])
        await notifier.send(notification)
        await notifier.finish()
    assert sender.sent == []


async def test_dispatcher_pushes_a_batch_with_a_fixed_number_of_queries(client, signup, sports):
    """Devices and titles are loaded once per batch, and no query runs while pushing."""
    host = await signup()
    players = [await signup() for _ in range(3)]
    game = await create_game(client, host, title="夜のバスケ")
    devices = {}
    for player in players:
        devices[uid(player)] = [fcm_endpoint(), fcm_endpoint()]
        for endpoint in devices[uid(player)]:
            await register(client, player, endpoint)

    async with SessionLocal() as session:
        await drain(session, LogNotifier())
        await NotificationRepository(session).enqueue(
            Notification(
                user_id=uid(player),
                kind=kind,
                game_id=game["id"],
                dedupe_key=f"batch-test:{kind}:{uid(player)}",
            )
            for player in players
            for kind in (NotificationKind.GAME_CONFIRMED, NotificationKind.CHECK_IN_OPEN)
        )
        await session.commit()

    statements: list[str] = []

    def record(conn, cursor, statement, *args) -> None:
        statements.append(statement.split()[0].upper())

    sender = FakeSender(gone={devices[uid(players[0])][1]})
    event.listen(engine.sync_engine, "before_cursor_execute", record)
    try:
        async with SessionLocal() as session:
            notifier = WebPushNotifier(
                PushSubscriptionRepository(session), GameRepository(session), sender
            )
            dispatcher = NotificationDispatcher(session, NotificationRepository(session), notifier)
            assert await dispatcher.deliver_pending() == 6
    finally:
        event.remove(engine.sync_engine, "before_cursor_execute", record)

    # Claim, devices, titles, removing the gone device; nothing per notification.
    assert statements == ["UPDATE", "SELECT", "SELECT", "DELETE"]
    pushed = Counter(endpoint for endpoint, *_ in sender.sent)
    for player in players:
        for endpoint in devices[uid(player)]:
            expected = 0 if endpoint == devices[uid(players[0])][1] else 2
            assert pushed[endpoint] == expected
    assert {payload["game_title"] for _, payload, *_ in sender.sent} == {"夜のバスケ"}
    assert await owner_of(devices[uid(players[0])][1]) is None


async def drain(session, notifier) -> int:
    dispatcher = NotificationDispatcher(session, NotificationRepository(session), notifier)
    total = 0
    while delivered := await dispatcher.deliver_pending():
        total += delivered
    return total


def test_time_to_live():
    now = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    offer = Notification(
        user_id=1,
        kind=NotificationKind.SEAT_OFFERED,
        dedupe_key="o",
        data={"expires_at": (now + timedelta(minutes=5)).isoformat()},
    )
    assert time_to_live(offer, now) == 300
    assert time_to_live(offer, now + timedelta(minutes=10)) == 0
    other = Notification(user_id=1, kind=NotificationKind.GAME_CONFIRMED, dedupe_key="c")
    assert time_to_live(other, now) == DEFAULT_TTL_SECONDS


class PushService:
    """A stand-in push service on localhost that records what it receives."""

    def __init__(self, status: int) -> None:
        self.status = status
        self.requests: list[tuple[CIMultiDict[str], bytes]] = []

    async def handle(self, request: web.Request) -> web.Response:
        self.requests.append((CIMultiDict(request.headers), await request.read()))
        return web.Response(status=self.status)


@pytest.fixture
async def push_service():
    services: list[tuple[web.AppRunner, PushService]] = []

    async def start(status: int) -> tuple[PushService, str]:
        service = PushService(status)
        app = web.Application()
        app.router.add_post("/push/{token}", service.handle)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = runner.addresses[0][1]
        services.append((runner, service))
        return service, f"http://127.0.0.1:{port}/push/device"

    yield start
    for runner, _ in services:
        await runner.cleanup()


def subscription(endpoint: str) -> PushSubscription:
    keys = device_keys()
    return PushSubscription(endpoint=endpoint, p256dh=keys["p256dh"], auth=keys["auth"])


async def test_vapid_sender_encrypts_and_signs(push_service):
    service, endpoint = await push_service(201)
    _, private = generate()
    sender = VapidPushSender(private, "mailto:ops@example.com")

    await sender.send(subscription(endpoint), '{"kind":"GAME_CONFIRMED"}', ttl=60, urgency="high")

    [(headers, body)] = service.requests
    assert headers["Content-Encoding"] == "aes128gcm"
    assert headers["TTL"] == "60"
    assert headers["Urgency"] == "high"
    assert headers["Authorization"].startswith("vapid t=")
    assert b"GAME_CONFIRMED" not in body


async def test_vapid_sender_reports_a_gone_subscription(push_service):
    _, endpoint = await push_service(410)
    _, private = generate()
    sender = VapidPushSender(private, "mailto:ops@example.com")
    with pytest.raises(SubscriptionGoneError):
        await sender.send(subscription(endpoint), "{}", ttl=60, urgency="normal")


class _Recorder:
    def __init__(self, fail: bool = False) -> None:
        self.fail, self.sent = fail, []

    async def prepare(self, notifications) -> None: ...

    async def send(self, notification) -> None:
        self.sent.append(notification)
        if self.fail:
            raise RuntimeError("redis is down")

    async def finish(self) -> None: ...


async def test_fan_out_still_pushes_when_an_earlier_channel_fails():
    live, push = _Recorder(fail=True), _Recorder()
    note = object()
    with pytest.raises(RuntimeError):
        await FanOutNotifier(live, push).send(note)
    assert push.sent == [note]
