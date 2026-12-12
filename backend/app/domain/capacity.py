"""Seat reservation strategy.

`ParticipationService` asks a `CapacityGuard` to reserve seats and never knows which
implementation it got. Implementations (row lock, conditional UPDATE, Redis counter)
are added alongside the participation feature and selected through settings.
"""

from typing import Protocol


class CapacityGuard(Protocol):
    async def try_reserve(self, game_id: int, seats: int) -> bool:
        """Atomically take `seats` seats. Returns False when the game is full."""
        ...

    async def release(self, game_id: int, seats: int) -> None:
        """Give `seats` seats back after a cancellation."""
        ...
