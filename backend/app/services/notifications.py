import asyncio
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import NotificationKind
from app.domain.events import EventPublisher
from app.domain.notifications import Notification, Notifier
from app.models import NotificationOutbox, User
from app.repositories.notification_repository import NotificationRepository

logger = logging.getLogger(__name__)


class LogNotifier:
    """`Notifier` that only logs. For running without Redis, and for tests."""

    async def prepare(self, notifications: Sequence[Notification]) -> None:
        pass

    async def finish(self) -> None:
        pass

    async def send(self, notification: Notification) -> None:
        logger.info(
            "notify user %s: %s game %s %s",
            notification.user_id,
            notification.kind,
            notification.game_id,
            notification.data,
        )


def live_payload(notification: Notification) -> dict[str, Any]:
    """The event a client gets over the WebSocket."""
    return {
        "type": "notification",
        "notification": {
            "id": notification.id,
            "kind": notification.kind.value,
            "game_id": notification.game_id,
            "data": notification.data,
            "created_at": notification.created_at,
        },
    }


class LiveNotifier:
    """`Notifier` that pushes to the user's open connections.

    A user who is offline finds the notification in their inbox the next time they
    open the app. Push to devices that are not connected plugs in here as another
    `Notifier`.
    """

    def __init__(self, events: EventPublisher) -> None:
        self._events = events

    async def prepare(self, notifications: Sequence[Notification]) -> None:
        pass

    async def finish(self) -> None:
        pass

    async def send(self, notification: Notification) -> None:
        await self._events.publish([notification.user_id], live_payload(notification))


def _to_notification(row: NotificationOutbox) -> Notification:
    return Notification(
        user_id=row.user_id,
        kind=NotificationKind(row.kind),
        game_id=row.game_id,
        dedupe_key=row.dedupe_key,
        data=row.data,
        id=row.id,
        created_at=row.created_at,
    )


class NotificationDispatcher:
    """Delivers queued notifications. Run by the worker; safe to run from several.

    Delivery is at most once. A batch is claimed and marked sent in one short
    transaction, then pushed with no transaction open, so a slow push service holds no
    locks. If the process dies after the claim, that batch is not pushed; it is in the
    inbox all the same, which is where the user reads it. A row that cannot be sent
    (an unknown kind, a notifier that raises) is logged and skipped, never retried, so
    it cannot hold the queue up.
    """

    BATCH_SIZE = 100
    # Notifications of one batch being pushed at the same time.
    CONCURRENCY = 10

    def __init__(
        self, session: AsyncSession, outbox: NotificationRepository, notifier: Notifier
    ) -> None:
        self._session = session
        self._outbox = outbox
        self._notifier = notifier

    async def deliver_pending(self) -> int:
        """Claim one batch and push it. Returns how many rows were taken off the queue."""
        rows = await self._outbox.claim_unsent(self.BATCH_SIZE, datetime.now(UTC))
        batch: list[Notification] = []
        for row in rows:
            try:
                batch.append(_to_notification(row))
            except ValueError:
                logger.error("skipping notification %s of unknown kind %r", row.id, row.kind)
        # Devices and game titles for the whole batch, before the claim commits. If this
        # fails the claim rolls back and the next run tries the batch again.
        try:
            await self._notifier.prepare(batch)
        except BaseException:
            await self._session.rollback()
            raise
        await self._session.commit()
        if not rows:
            return 0

        gate = asyncio.Semaphore(self.CONCURRENCY)

        async def send(notification: Notification) -> None:
            async with gate:
                try:
                    await self._notifier.send(notification)
                except Exception:
                    logger.exception(
                        "could not push notification %s; it stays in the inbox", notification.id
                    )

        await asyncio.gather(*(send(n) for n in batch))
        await self._notifier.finish()
        await self._session.commit()
        return len(rows)


class NotificationService:
    """A user's notification inbox."""

    def __init__(self, session: AsyncSession, notifications: NotificationRepository) -> None:
        self._session = session
        self._notifications = notifications

    async def inbox(self, user: User, *, before_id: int | None, limit: int):
        return await self._notifications.list_for_user(user.id, before_id=before_id, limit=limit)

    async def unread_count(self, user: User) -> int:
        return await self._notifications.unread_count(user.id)

    async def mark_read(self, user: User, notification_id: int | None = None) -> bool:
        """Mark one notification read, or all when no id is given.

        False when the id is not an unread notification of this user; marking an
        already-read one again is not an error for the caller to handle.
        """
        changed = await self._notifications.mark_read(user.id, datetime.now(UTC), notification_id)
        await self._session.commit()
        return changed > 0

    async def owns(self, user: User, notification_id: int) -> bool:
        return await self._notifications.exists_for_user(user.id, notification_id)
