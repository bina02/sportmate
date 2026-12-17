from collections.abc import Collection, Sequence
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PushSubscription


class PushSubscriptionRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(
        self, user_id: int, endpoint: str, p256dh: str, auth: str, now: datetime
    ) -> None:
        """Register a device for the user. A device registered before moves to this user."""
        stmt = insert(PushSubscription).values(
            user_id=user_id, endpoint=endpoint, p256dh=p256dh, auth=auth, seen_at=now
        )
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["endpoint"],
                set_={
                    "user_id": stmt.excluded.user_id,
                    "p256dh": stmt.excluded.p256dh,
                    "auth": stmt.excluded.auth,
                    "seen_at": stmt.excluded.seen_at,
                },
            )
        )

    async def remove(self, user_id: int, endpoint: str) -> None:
        await self._session.execute(
            delete(PushSubscription).where(
                PushSubscription.user_id == user_id, PushSubscription.endpoint == endpoint
            )
        )

    async def remove_endpoints(self, endpoints: Collection[str]) -> None:
        """Forget devices whose push service says the subscription is gone."""
        if endpoints:
            await self._session.execute(
                delete(PushSubscription).where(PushSubscription.endpoint.in_(endpoints))
            )

    async def of_users(self, user_ids: Collection[int]) -> Sequence[PushSubscription]:
        if not user_ids:
            return []
        stmt = (
            select(PushSubscription)
            .where(PushSubscription.user_id.in_(user_ids))
            .order_by(PushSubscription.id)
        )
        return (await self._session.scalars(stmt)).all()
