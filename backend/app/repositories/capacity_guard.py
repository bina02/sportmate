"""`CapacityGuard` implementations and the factory that picks one from settings."""

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.capacity import CapacityGuard
from app.models import Game


class ConditionalUpdateGuard:
    """One `UPDATE ... WHERE current_count + n <= capacity`.

    PostgreSQL re-checks the WHERE clause against the latest row version when two
    transactions update the same game, so concurrent requests cannot both take the
    last seat, and no explicit lock is held between reading and writing.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def try_reserve(self, game_id: int, seats: int) -> bool:
        result = await self._session.execute(
            update(Game)
            .where(Game.id == game_id, Game.current_count + seats <= Game.capacity)
            .values(current_count=Game.current_count + seats, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def release(self, game_id: int, seats: int) -> None:
        await self._session.execute(
            update(Game)
            .where(Game.id == game_id, Game.current_count >= seats)
            .values(current_count=Game.current_count - seats, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )


def build_capacity_guard(strategy: str, session: AsyncSession) -> CapacityGuard:
    match strategy:
        case "conditional_update":
            return ConditionalUpdateGuard(session)
    raise ValueError(f"Unknown capacity guard: {strategy}")
