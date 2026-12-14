"""Events pushed to users who are online.

Requests publish; whichever API process holds a user's WebSocket delivers. Delivery is
best effort: an event is a hint to refresh, and everything it carries can also be read
from the REST API, so a client that was offline loses nothing.
"""

from collections.abc import Collection
from typing import Any, Protocol


class EventPublisher(Protocol):
    async def publish(self, user_ids: Collection[int], event: dict[str, Any]) -> None:
        """Send `event` to every connection of each user. Never raises."""
        ...
