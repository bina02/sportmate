from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, case, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.domain.enums import CancelReason, GameStatus
from app.models import Game, Sport, User
from app.models.game import LIVE_GAME_STATUSES


@dataclass(frozen=True)
class GameFilters:
    starts_from: datetime
    starts_before: datetime | None = None
    sport: str | None = None
    area: str | None = None
    statuses: tuple[GameStatus, ...] = LIVE_GAME_STATUSES
    only_with_seats: bool = False


def _with_relations(stmt: Select[tuple[Game]]) -> Select[tuple[Game]]:
    # One SELECT with joins for sport, venue and host; the host's sports are not needed.
    return stmt.options(
        joinedload(Game.sport),
        joinedload(Game.venue),
        joinedload(Game.host).lazyload(User.sports),
    )


class GameRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, game: Game) -> None:
        self._session.add(game)

    async def get(self, game_id: int) -> Game | None:
        stmt = _with_relations(select(Game).where(Game.id == game_id))
        return await self._session.scalar(stmt.execution_options(populate_existing=True))

    async def lock(self, game_id: int) -> None:
        """Hold the game row until the transaction ends, so changes to one game queue up.

        `FOR NO KEY UPDATE`: the lock a plain UPDATE takes. It does not conflict with
        the `FOR KEY SHARE` locks that inserting a participation takes on its game.
        """
        await self._session.execute(
            select(Game.id).where(Game.id == game_id).with_for_update(key_share=True)
        )

    async def search(self, filters: GameFilters, *, limit: int, offset: int) -> Sequence[Game]:
        stmt = select(Game).where(
            Game.starts_at >= filters.starts_from, Game.status.in_(filters.statuses)
        )
        if filters.starts_before is not None:
            stmt = stmt.where(Game.starts_at < filters.starts_before)
        if filters.sport:
            stmt = stmt.join(Game.sport).where(Sport.code == filters.sport)
        if filters.area:
            stmt = stmt.where(Game.area == filters.area)
        if filters.only_with_seats:
            stmt = stmt.where(Game.current_count < Game.capacity)
        stmt = _with_relations(stmt.order_by(Game.starts_at, Game.id).limit(limit).offset(offset))
        return (await self._session.scalars(stmt)).all()

    async def confirm_if_full(self, game_id: int) -> bool:
        """OPEN -> CONFIRMED once every seat is taken. True if this call confirmed it."""
        result = await self._session.execute(
            update(Game)
            .where(
                Game.id == game_id,
                Game.status == GameStatus.OPEN,
                Game.current_count >= Game.capacity,
            )
            .values(status=GameStatus.CONFIRMED, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )
        return result.rowcount == 1

    async def reopen_if_not_full(self, game_id: int) -> None:
        """CONFIRMED -> OPEN when a seat frees up again."""
        await self._session.execute(
            update(Game)
            .where(
                Game.id == game_id,
                Game.status == GameStatus.CONFIRMED,
                Game.current_count < Game.capacity,
            )
            .values(status=GameStatus.OPEN, version=Game.version + 1)
            .execution_options(synchronize_session=False)
        )

    async def check_minimum_players(self, now: datetime, until: datetime) -> list[int]:
        """Run the minimum-players check on games starting in (`now`, `until`].

        One UPDATE marks every due game as checked and cancels those below
        `min_players`, so each game is checked exactly once even with several workers,
        and a join racing with the check either lands before it (and counts) or sees
        the game cancelled. Returns the ids of the games cancelled by this call.
        """
        short = Game.current_count < Game.min_players
        stmt = (
            update(Game)
            .where(
                Game.min_players_checked_at.is_(None),
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at > now,
                Game.starts_at <= until,
            )
            .values(
                min_players_checked_at=now,
                status=case(
                    (short, literal(GameStatus.CANCELLED, Game.status.type)),
                    else_=Game.status,
                ),
                cancel_reason=case(
                    (short, literal(CancelReason.NOT_ENOUGH_PLAYERS, Game.cancel_reason.type)),
                    else_=Game.cancel_reason,
                ),
                version=Game.version + 1,
            )
            .returning(Game.id, Game.status)
            .execution_options(synchronize_session=False)
        )
        rows = (await self._session.execute(stmt)).all()
        return sorted(game_id for game_id, status in rows if status == GameStatus.CANCELLED)
