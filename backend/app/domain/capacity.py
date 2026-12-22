"""Seat reservation strategy.

`ParticipationService` asks a `CapacityGuard` to reserve seats and never knows which
implementation it got. The implementation is chosen by the `CAPACITY_GUARD` setting
(see `app/repositories/capacity_guard.py`), so strategies can be swapped and compared
under load without touching the participation rules.

Contract for every implementation:

- `try_reserve` takes all `seats` or none (a group joins together or not at all).
- It takes none once the game is cancelled or finished, even if the caller read it as
  open a moment earlier (the minimum-players check can cancel it in between).
- It runs inside the caller's transaction, so a rollback gives the seats back.
- `games.current_count <= games.capacity` is also a CHECK constraint, so a buggy
  strategy fails loudly instead of overbooking.
"""

from typing import Protocol


class CapacityGuard(Protocol):
    async def try_reserve(self, game_id: int, seats: int) -> bool:
        """Atomically take `seats` seats. False when fewer are left or the game is off."""
        ...

    async def release(self, game_id: int, seats: int) -> None:
        """Give `seats` seats back after a cancellation."""
        ...

    async def capacity_changed(self, game_id: int) -> None:
        """The host raised the capacity: forget any cached count of free seats."""
        ...
