from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.notifications import Notification
from app.models import NotificationOutbox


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

    async def claim_unsent(self, limit: int) -> Sequence[NotificationOutbox]:
        """The oldest undelivered rows, locked. Rows another worker holds are skipped."""
        stmt = (
            select(NotificationOutbox)
            .where(NotificationOutbox.sent_at.is_(None))
            .order_by(NotificationOutbox.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return (await self._session.scalars(stmt)).all()

    @staticmethod
    def mark_sent(row: NotificationOutbox, now: datetime) -> None:
        row.sent_at = now
