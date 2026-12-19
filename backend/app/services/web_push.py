"""Web Push: notifications on devices that have no open connection.

A browser or installed app subscribes at its push service (FCM, Mozilla, Apple, ...)
and gives the endpoint and keys to `PUT /push/subscriptions`. For each notification
the worker encrypts a small JSON payload for every device of the user and posts it to
the endpoint, signed with the server's VAPID key. The service worker turns the payload
into the text shown on the lock screen.
"""

import json
import logging
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Protocol

from pywebpush import WebPushException, webpush_async
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import NotificationKind
from app.domain.notifications import Notification, Notifier
from app.models import PushSubscription, User
from app.repositories.game_repository import GameRepository
from app.repositories.push_subscription_repository import PushSubscriptionRepository

logger = logging.getLogger(__name__)

# How long a push service keeps trying a device that is off. Most notifications are
# still worth seeing the same day; the inbox has them either way.
DEFAULT_TTL_SECONDS = 12 * 60 * 60

# Shown at once even on a phone that is saving battery.
_URGENT = {
    NotificationKind.SEAT_OFFERED,
    NotificationKind.CHECK_IN_OPEN,
    NotificationKind.GAME_CANCELLED,
    NotificationKind.URGENT_CALL,
}

# Pointless once `data.expires_at` has passed: a held seat, a call for substitutes.
_EXPIRING = {NotificationKind.SEAT_OFFERED, NotificationKind.URGENT_CALL}


class SubscriptionGoneError(Exception):
    """The push service no longer knows the subscription (404 or 410)."""


class PushSender(Protocol):
    async def send(
        self, subscription: PushSubscription, payload: str, *, ttl: int, urgency: str
    ) -> None:
        """Deliver one encrypted payload. Raises `SubscriptionGoneError` for a dead device."""
        ...


class VapidPushSender:
    def __init__(self, private_key: str, subject: str) -> None:
        self._private_key = private_key
        self._subject = subject

    async def send(
        self, subscription: PushSubscription, payload: str, *, ttl: int, urgency: str
    ) -> None:
        try:
            await webpush_async(
                {
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=payload,
                vapid_private_key=self._private_key,
                # pywebpush fills in `aud` and `exp` on the dict it is given.
                vapid_claims={"sub": self._subject},
                ttl=ttl,
                headers={"Urgency": urgency},
                timeout=10,
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status", None) or getattr(
                exc.response, "status_code", None
            )
            if status in (404, 410):
                raise SubscriptionGoneError(subscription.endpoint) from exc
            raise


def push_payload(notification: Notification, game_title: str | None) -> dict[str, Any]:
    """The same shape as an inbox entry, so the app and the service worker share the text."""
    return {
        "id": notification.id,
        "kind": notification.kind.value,
        "game_id": notification.game_id,
        "game_title": game_title,
        "data": notification.data,
        "created_at": notification.created_at.isoformat() if notification.created_at else None,
        "read_at": None,
    }


def time_to_live(notification: Notification, now: datetime) -> int:
    """An offer or a call is pointless once it has expired; the rest keep the default."""
    expires_at = notification.data.get("expires_at")
    if notification.kind in _EXPIRING and isinstance(expires_at, str):
        left = (datetime.fromisoformat(expires_at) - now).total_seconds()
        return max(0, min(DEFAULT_TTL_SECONDS, int(left)))
    return DEFAULT_TTL_SECONDS


class WebPushNotifier:
    """`Notifier` that sends a notification to every device the user registered.

    Best effort: a failing push service does not hold the notification back, it is in
    the inbox and on open connections already. Devices and game titles of a whole batch
    are loaded in `prepare`; devices the push service reports gone are deleted in
    `finish`, both inside the dispatcher's short transactions.
    """

    def __init__(
        self,
        subscriptions: PushSubscriptionRepository,
        games: GameRepository,
        sender: PushSender,
    ) -> None:
        self._subscriptions = subscriptions
        self._games = games
        self._sender = sender
        self._devices: dict[int, list[PushSubscription]] = {}
        self._titles: dict[int, str] = {}
        self._gone: set[str] = set()

    async def prepare(self, notifications: Sequence[Notification]) -> None:
        devices: dict[int, list[PushSubscription]] = defaultdict(list)
        for device in await self._subscriptions.of_users({n.user_id for n in notifications}):
            devices[device.user_id].append(device)
        self._devices = dict(devices)
        self._titles = await self._games.titles(
            {n.game_id for n in notifications if n.game_id and n.user_id in self._devices}
        )
        self._gone = set()

    async def send(self, notification: Notification) -> None:
        devices = self._devices.get(notification.user_id)
        if not devices:
            return
        title = self._titles.get(notification.game_id) if notification.game_id else None
        payload = json.dumps(
            push_payload(notification, title),
            default=str,
            ensure_ascii=False,
        )
        ttl = time_to_live(notification, datetime.now(UTC))
        urgency = "high" if notification.kind in _URGENT else "normal"
        for device in devices:
            if device.endpoint in self._gone:
                continue
            try:
                await self._sender.send(device, payload, ttl=ttl, urgency=urgency)
            except SubscriptionGoneError:
                self._gone.add(device.endpoint)
            except Exception:
                logger.warning("web push to user %s failed", notification.user_id, exc_info=True)

    async def finish(self) -> None:
        await self._subscriptions.remove_endpoints(self._gone)
        self._devices, self._titles, self._gone = {}, {}, set()


class FanOutNotifier:
    """Hands each notification to several notifiers in turn."""

    def __init__(self, *notifiers: Notifier) -> None:
        self._notifiers = notifiers

    async def prepare(self, notifications: Sequence[Notification]) -> None:
        for notifier in self._notifiers:
            await notifier.prepare(notifications)

    async def send(self, notification: Notification) -> None:
        # Each channel gets its turn even when an earlier one fails: delivery is at most
        # once, so a Redis hiccup must not also cost the device push. The first error is
        # raised afterwards for the dispatcher to log.
        error: Exception | None = None
        for notifier in self._notifiers:
            try:
                await notifier.send(notification)
            except Exception as exc:
                error = error or exc
        if error is not None:
            raise error

    async def finish(self) -> None:
        for notifier in self._notifiers:
            await notifier.finish()


class PushSubscriptionService:
    """Devices registering for and leaving Web Push."""

    def __init__(self, session: AsyncSession, subscriptions: PushSubscriptionRepository) -> None:
        self._session = session
        self._subscriptions = subscriptions

    async def register(self, user: User, endpoint: str, p256dh: str, auth: str) -> None:
        await self._subscriptions.save(user.id, endpoint, p256dh, auth, datetime.now(UTC))
        await self._session.commit()

    async def unregister(self, user: User, endpoint: str) -> None:
        await self._subscriptions.remove(user.id, endpoint)
        await self._session.commit()
