"""The host changes a game after posting it, only in ways that cannot hurt the players.

Everyone in the game said yes to what the page showed. So the host may fix the words
(title, ひとこと, court number, 持ち物・ルール) and loosen the roster: more seats, a lower
minimum. Raising the minimum, removing seats, moving the time or the place, or making
the game harder to join would change what the players signed up for, so those are
refused; the host calls the game off and posts a new one instead.

More seats are seat state: the seat lock is taken exclusively, as when a seat is freed,
and the new seats go to the waitlist first (`SeatHandover.pass_on`).
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.capacity import CapacityGuard
from app.domain.errors import GameClosedError, GameNotFoundError, NotHostError
from app.models import User
from app.models.game import LIVE_GAME_STATUSES
from app.repositories.game_repository import GameRepository
from app.services.waitlist_service import SeatHandover

UNSET = object()


class GameEditRefusedError(Exception):
    """The change would make the game worse for the players who are in it."""


@dataclass(frozen=True)
class GameChanges:
    """Fields left as UNSET are not changed. None clears an optional text."""

    title: object = UNSET
    tagline: object = UNSET
    court_no: object = UNSET
    notes: object = UNSET
    capacity: object = UNSET
    min_players: object = UNSET


class GameEditService:
    def __init__(
        self,
        session: AsyncSession,
        games: GameRepository,
        handover: SeatHandover,
        guard: CapacityGuard,
    ) -> None:
        self._session = session
        self._games = games
        self._handover = handover
        self._guard = guard

    async def edit(
        self, game_id: int, host: User, changes: GameChanges, now: datetime | None = None
    ) -> None:
        now = now or datetime.now(UTC)
        seats_change = changes.capacity is not UNSET
        if seats_change:
            # Like a freed seat: no application is half-way through while seats are added.
            await self._games.lock_seats(game_id, exclusive=True)
        game = await self._games.edit_state(game_id, lock=True)
        if game is None:
            raise GameNotFoundError(game_id)
        if game.host_id != host.id:
            raise NotHostError(game_id)
        if game.status not in LIVE_GAME_STATUSES or game.starts_at <= now:
            raise GameClosedError(game_id)

        capacity = game.capacity
        if seats_change:
            if changes.capacity < game.capacity:
                raise GameEditRefusedError("The capacity can only be raised")
            capacity = changes.capacity
        if changes.min_players is not UNSET:
            if game.min_players is not None and changes.min_players > game.min_players:
                raise GameEditRefusedError("The minimum can only be lowered")
            if changes.min_players > capacity:
                raise GameEditRefusedError("The minimum cannot be above the capacity")

        values = {
            name: getattr(changes, name)
            for name in ("title", "tagline", "court_no", "notes", "min_players")
            if getattr(changes, name) is not UNSET
        }
        if seats_change and capacity != game.capacity:
            values["capacity"] = capacity
        if not values:
            return
        await self._games.apply_host_edit(game_id, values, seats=seats_change)

        added = capacity - game.capacity
        if added:
            # A full game has room again; the new seats go to the waitlist first.
            await self._games.reopen_if_not_full(game_id)
            # A cached count of free seats (redis_counter) still has the old capacity:
            # drop it before seating the waitlist, and again once committed in case a
            # request reloaded it from the old row in between.
            await self._guard.capacity_changed(game_id)
            await self._handover.pass_on(game_id, 0, now)
        await self._session.commit()
        if added:
            await self._guard.capacity_changed(game_id)
