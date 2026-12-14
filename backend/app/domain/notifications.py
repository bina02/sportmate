"""Outgoing notifications.

Services report what happened through a `Notifier` after their transaction commits,
and do not know how the message reaches people. Until push and in-app notifications
exist, `LogNotifier` (app/services/notifications.py) only writes a log line.
"""

from collections.abc import Sequence
from typing import Protocol

from app.domain.enums import CancelReason


class Notifier(Protocol):
    async def game_cancelled(
        self, game_id: int, reason: CancelReason, user_ids: Sequence[int]
    ) -> None:
        """Tell everyone who was in the game (joined, waiting or pending) it is off."""
        ...
