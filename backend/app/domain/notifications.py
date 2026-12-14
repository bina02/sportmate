"""Outgoing notifications.

Two steps keep a notification tied to the change it reports and sent once:

1. The service that makes the change queues a `Notification` in the same transaction
   (`notification_outbox`). Every notification names its event in `dedupe_key`, and
   queueing the same event again does nothing.
2. The worker hands queued notifications to a `Notifier` and marks them sent.

Until push and in-app notifications exist, `LogNotifier` (app/services/notifications.py)
only writes a log line.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from app.domain.enums import CancelReason, NotificationKind


@dataclass(frozen=True)
class Notification:
    user_id: int
    kind: NotificationKind
    # Identifies the event. A provider can use it as an idempotency key.
    dedupe_key: str
    # The game the notification is about; None for ones between two users.
    game_id: int | None = None
    data: dict[str, Any] = field(default_factory=dict)


class Notifier(Protocol):
    async def send(self, notification: Notification) -> None:
        """Deliver one queued notification. Raising leaves it queued for the next run."""
        ...

    async def game_cancelled(
        self, game_id: int, reason: CancelReason, user_ids: Sequence[int]
    ) -> None:
        """Tell everyone who was in the game (joined, waiting or pending) it is off."""
        ...
