from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import lazyload

from app.models import Block, User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: int) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self._session.scalar(select(User).where(User.email == email))

    def add(self, user: User) -> None:
        self._session.add(user)

    async def search_by_nickname(self, text: str, viewer_id: int, limit: int) -> Sequence[User]:
        """Other users whose nickname contains `text`, minus blocks in either direction."""
        blocked = select(Block.blocked_id).where(Block.blocker_id == viewer_id)
        blocked_by = select(Block.blocker_id).where(Block.blocked_id == viewer_id)
        stmt = (
            select(User)
            .where(
                User.nickname.icontains(text, autoescape=True),
                User.id != viewer_id,
                User.id.not_in(blocked),
                User.id.not_in(blocked_by),
            )
            .options(lazyload(User.sports))
            .order_by(User.nickname, User.id)
            .limit(limit)
        )
        return (await self._session.scalars(stmt)).all()
