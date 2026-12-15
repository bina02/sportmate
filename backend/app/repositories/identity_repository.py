from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.enums import AuthProvider
from app.models import UserIdentity


class IdentityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, provider: AuthProvider, subject: str) -> UserIdentity | None:
        return await self._session.scalar(
            select(UserIdentity).where(
                UserIdentity.provider == provider, UserIdentity.subject == subject
            )
        )

    async def list_for_user(self, user_id: int) -> Sequence[UserIdentity]:
        return (
            await self._session.scalars(
                select(UserIdentity)
                .where(UserIdentity.user_id == user_id)
                .order_by(UserIdentity.provider)
            )
        ).all()

    def add(self, identity: UserIdentity) -> None:
        self._session.add(identity)

    async def delete(self, identity: UserIdentity) -> None:
        await self._session.delete(identity)
