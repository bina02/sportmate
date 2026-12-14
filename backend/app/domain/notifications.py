"""Notifications.

Three steps keep a notification tied to the change it reports and sent once:

1. The service that makes the change queues a `Notification` in the same transaction
   (`notification_outbox`). Every notification names its event in `dedupe_key`, and
   queueing the same event again does nothing.
2. The row is the user's copy: the notifications API lists it from then on.
3. The worker hands queued notifications to a `Notifier`, which pushes them to the
   user's devices, and marks them sent.
"""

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
    async def send(self, notification: Notification) -> None:
        """Deliver one queued notification. Raising leaves it queued for the next run."""
        ...
