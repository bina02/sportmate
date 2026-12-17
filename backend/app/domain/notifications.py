"""Notifications.

Three steps keep a notification tied to the change it reports and sent once:

1. The service that makes the change queues a `Notification` in the same transaction
   (`notification_outbox`). Every notification names its event in `dedupe_key`, and
   queueing the same event again does nothing.
2. The row is the user's copy: the notifications API lists it from then on.
3. The worker claims a batch of queued notifications (marking them sent in a short
   transaction) and then hands them to a `Notifier`, which pushes them to the user's
   open connections and devices. Pushing is at most once: the inbox is the record.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

from app.domain.enums import NotificationKind


@dataclass(frozen=True)
class Notification:
    user_id: int
    kind: NotificationKind
    # Identifies the event. A provider can use it as an idempotency key.
    dedupe_key: str
    # The game the notification is about; None for ones between two users.
    game_id: int | None = None
    data: dict[str, Any] = field(default_factory=dict)
    # Set once stored; a notification being queued has neither yet.
    id: int | None = None
    created_at: datetime | None = None


class Notifier(Protocol):
    """Pushes a batch of notifications out.

    `prepare` and `finish` run inside short database transactions the dispatcher
    owns; `send` runs between them, outside any transaction, possibly concurrently for
    the notifications of one batch, and must not touch the database.
    """

    async def prepare(self, notifications: Sequence[Notification]) -> None:
        """Load what sending the batch needs, in one go."""
        ...

    async def send(self, notification: Notification) -> None:
        """Deliver one notification. Raising is logged; the notification is not retried."""
        ...

    async def finish(self) -> None:
        """Write back what sending found out, such as devices that are gone."""
        ...
