"""The photo at the top of a game, chosen by its host.

A game without one shows its sport's preset picture; that fallback lives in the
web app (frontend/src/sportCover.ts), so the API only stores what was uploaded.
"""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.images import GAME_COVER
from app.models import Game, User
from app.models.game import LIVE_GAME_STATUSES
from app.services.game_service import GameNotFoundError
from app.services.media_storage import MediaStorage
from app.services.participation_service import GameClosedError, NotHostError
from app.services.pictures import StoredPictures


class GameCoverService:
    def __init__(self, session: AsyncSession, storage: MediaStorage, base_url: str) -> None:
        self._session = session
        self._pictures = StoredPictures(storage, base_url)

    async def set_cover(self, game_id: int, host: User, upload: bytes) -> None:
        """Replace the cover. Raises InvalidImageError for a bad upload."""
        # Refuse before the work of resizing; checked again under the lock below.
        await self._check(game_id, host, lock=False)
        url = await self._pictures.store(f"covers/{game_id}", upload, GAME_COVER)
        try:
            previous = await self._replace(game_id, host, url)
        except BaseException:
            await self._session.rollback()
            await self._pictures.discard(url)
            raise
        await self._pictures.discard(previous)

    async def remove_cover(self, game_id: int, host: User) -> None:
        """Back to the sport's preset picture."""
        previous = await self._replace(game_id, host, None)
        await self._pictures.discard(previous)

    async def _replace(self, game_id: int, host: User, url: str | None) -> str | None:
        previous = await self._check(game_id, host, lock=True)
        # A plain UPDATE, not the ORM: the cover is not seat state, so it must not bump
        # the optimistic-lock version and fail a player's application made meanwhile.
        await self._session.execute(update(Game).where(Game.id == game_id).values(cover_url=url))
        await self._session.commit()
        return previous

    async def _check(self, game_id: int, host: User, *, lock: bool) -> str | None:
        """The current cover URL, if `host` may change this game's cover."""
        query = select(Game.host_id, Game.status, Game.cover_url).where(Game.id == game_id)
        if lock:
            # Two changes at once: the second sees the first's URL and deletes it.
            query = query.with_for_update()
        row = (await self._session.execute(query)).one_or_none()
        if row is None:
            raise GameNotFoundError(game_id)
        if row.host_id != host.id:
            raise NotHostError(game_id)
        # Cancelled and finished games keep the cover they had.
        if row.status not in LIVE_GAME_STATUSES:
            raise GameClosedError(game_id)
        return row.cover_url
