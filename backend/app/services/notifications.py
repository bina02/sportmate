import logging
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import CancelReason, NotificationKind
from app.domain.notifications import Notification, Notifier
from app.repositories.notification_repository import NotificationRepository

logger = logging.getLogger(__name__)


class LogNotifier:
    """`Notifier` that only logs. Replaced once notifications are delivered to users."""

    async def send(self, notification: Notification) -> None:
        logger.info(
            "notify user %s: %s game %s %s",
            notification.user_id,
            notification.kind,
            notification.game_id,
            notification.data,
        )

    async def game_cancelled(
        self, game_id: int, reason: CancelReason, user_ids: Sequence[int]
    ) -> None:
        logger.info("game %s cancelled (%s), notify users %s", game_id, reason, list(user_ids))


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
                    )
                )
                self._outbox.mark_sent(row, datetime.now(UTC))
        finally:
            # Keep what was delivered even if a later one failed.
            await self._session.commit()
        return sum(1 for row in rows if row.sent_at is not None)
