from collections.abc import Collection
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Game, Participation, User
from app.models.game import LIVE_GAME_STATUSES
from app.models.participation import ACTIVE_STATUSES


class ScheduleRepository:
    """Who already has a game at a given time."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def lock(self, user_ids: Collection[int]) -> None:
        """Serialize schedule changes per user until the transaction ends.

        Two requests that would put the same person into overlapping games (two games
        tapped at once, or a friend adding them to a group) run one after the other,
        so the second one sees the first one's participation and is turned down.
        Rows are locked in id order so overlapping groups cannot deadlock.
        `FOR NO KEY UPDATE` leaves foreign-key checks on the users table unblocked.
        """
        await self._session.execute(
            select(User.id)
            .where(User.id.in_(user_ids))
            .order_by(User.id)
            .with_for_update(key_share=True)
        )

    async def busy_user_ids(
        self,
        user_ids: Collection[int],
        starts_at: datetime,
        ends_at: datetime,
        *,
        exclude_game_id: int | None = None,
    ) -> set[int]:
        """Users joined, waiting or pending in another live game overlapping the slot.

        Back-to-back games (one ends at 19:00, the next starts at 19:00) do not overlap.
        """
        stmt = (
            select(Participation.user_id)
            .join(Game, Game.id == Participation.game_id)
            .where(
                Participation.user_id.in_(user_ids),
                Participation.status.in_(ACTIVE_STATUSES),
                Game.status.in_(LIVE_GAME_STATUSES),
                Game.starts_at < ends_at,
                Game.ends_at > starts_at,
            )
            .distinct()
        )
        if exclude_game_id is not None:
            stmt = stmt.where(Game.id != exclude_game_id)
        return set((await self._session.scalars(stmt)).all())
