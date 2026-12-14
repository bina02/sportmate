import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import NotificationKind
from app.domain.events import EventPublisher
from app.domain.notifications import Notification, Notifier
from app.models import User
from app.repositories.notification_repository import NotificationRepository

logger = logging.getLogger(__name__)


class LogNotifier:
    """`Notifier` that only logs. For running without Redis, and for tests."""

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

    async def send(self, notification: Notification) -> None:
        await self._events.publish([notification.user_id], live_payload(notification))


class NotificationDispatcher:
    """Delivers queued notifications. Run by the worker; safe to run from several."""

    BATCH_SIZE = 100

    def __init__(
        self, session: AsyncSession, outbox: NotificationRepository, notifier: Notifier
    ) -> None:
        self._session = session
        self._outbox = outbox
        self._notifier = notifier

    async def deliver_pending(self) -> int:
        """Send one batch and mark it sent. Returns how many were delivered.

        Rows are locked with SKIP LOCKED, so two workers never pick the same one. If
        the notifier fails, the batch stays queued and the next run tries again.
        """
        rows = await self._outbox.claim_unsent(self.BATCH_SIZE)
        try:
            for row in rows:
                await self._notifier.send(
                    Notification(
                        user_id=row.user_id,
                        kind=NotificationKind(row.kind),
                        game_id=row.game_id,
                        dedupe_key=row.dedupe_key,
                        data=row.data,
                        id=row.id,
                        created_at=row.created_at,
                    )
                )
                self._outbox.mark_sent(row, datetime.now(UTC))
        finally:
            # Keep what was delivered even if a later one failed.
            await self._session.commit()
        return sum(1 for row in rows if row.sent_at is not None)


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
