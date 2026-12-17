from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.notifications import Notification
from app.models import Game, NotificationOutbox


class NotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def enqueue(self, notifications: Iterable[Notification]) -> None:
        """Queue notifications in the caller's transaction. Known events are skipped."""
        rows = [
            {
                "user_id": n.user_id,
                "game_id": n.game_id,
                "kind": n.kind,
                "dedupe_key": n.dedupe_key,
                "data": n.data,
            }
            for n in notifications
        ]
        if rows:
            await self._session.execute(
                insert(NotificationOutbox).on_conflict_do_nothing(index_elements=["dedupe_key"]),
                rows,
            )

    async def claim_unsent(self, limit: int, now: datetime) -> Sequence[NotificationOutbox]:
        """Take the oldest undelivered rows off the queue by setting `sent_at`.

        One statement: rows another worker is claiming are skipped. Once the caller
        commits, no other run picks them again, whatever happens to the delivery.
        """
        oldest = (
            select(NotificationOutbox.id)
            .where(NotificationOutbox.sent_at.is_(None))
            .order_by(NotificationOutbox.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        stmt = (
            update(NotificationOutbox)
            .where(NotificationOutbox.id.in_(oldest.scalar_subquery()))
            .values(sent_at=now)
            .returning(NotificationOutbox)
            .execution_options(synchronize_session=False)
        )
        rows = (await self._session.scalars(stmt)).all()
        return sorted(rows, key=lambda row: row.id)

    async def list_for_user(
        self, user_id: int, *, before_id: int | None, limit: int
    ) -> Sequence[tuple[NotificationOutbox, str | None]]:
        """The user's notifications, newest first, each with the title of its game."""
        stmt = (
            select(NotificationOutbox, Game.title)
            .outerjoin(Game, Game.id == NotificationOutbox.game_id)
            .where(NotificationOutbox.user_id == user_id)
            .order_by(NotificationOutbox.id.desc())
            .limit(limit)
        )
        if before_id is not None:
            stmt = stmt.where(NotificationOutbox.id < before_id)
        return [(row, title) for row, title in await self._session.execute(stmt)]

    async def unread_count(self, user_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(NotificationOutbox)
            .where(NotificationOutbox.user_id == user_id, NotificationOutbox.read_at.is_(None))
        )
        return await self._session.scalar(stmt)

    async def mark_read(self, user_id: int, now: datetime, notification_id: int | None) -> int:
        """Mark one notification, or all of them, as read. Returns how many changed."""
        stmt = (
            update(NotificationOutbox)
            .where(NotificationOutbox.user_id == user_id, NotificationOutbox.read_at.is_(None))
            .values(read_at=now)
            .execution_options(synchronize_session=False)
        )
        if notification_id is not None:
            stmt = stmt.where(NotificationOutbox.id == notification_id)
        return (await self._session.execute(stmt)).rowcount

    async def exists_for_user(self, user_id: int, notification_id: int) -> bool:
        stmt = select(NotificationOutbox.id).where(
            NotificationOutbox.id == notification_id, NotificationOutbox.user_id == user_id
        )
        return (await self._session.execute(stmt)).first() is not None
