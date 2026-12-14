import logging
from collections.abc import Sequence

from app.domain.enums import CancelReason

logger = logging.getLogger(__name__)


class LogNotifier:
    """`Notifier` that only logs. Replaced once notifications are delivered to users."""

    async def game_cancelled(
        self, game_id: int, reason: CancelReason, user_ids: Sequence[int]
    ) -> None:
        logger.info("game %s cancelled (%s), notify users %s", game_id, reason, list(user_ids))
