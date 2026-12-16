"""Storing uploaded pictures and deleting the ones that are no longer used.

Shared by profile pictures and game covers: both go through the same checks
(app/domain/images.py) and land in the same media storage.
"""

import asyncio
import logging
from uuid import uuid4

from app.domain.images import ImageSpec, process_image
from app.services.media_storage import MediaStorage

log = logging.getLogger(__name__)


class StoredPictures:
    def __init__(self, storage: MediaStorage, base_url: str) -> None:
        self._storage = storage
        self._base_url = base_url.rstrip("/")

    async def store(self, folder: str, upload: bytes, spec: ImageSpec) -> str:
        """Check, resize and store an upload. Returns its URL.

        Raises InvalidImageError for a bad upload, before anything is stored.
        """
        # Pillow work takes tens of milliseconds per photo: keep it off the event loop.
        data = await asyncio.to_thread(process_image, upload, spec)
        # A new random name each time, so cached copies never go stale.
        key = f"{folder}/{uuid4().hex}.webp"
        await self._storage.put(key, data)
        return f"{self._base_url}/{key}"

    async def discard(self, url: str | None) -> None:
        """Delete a stored picture. URLs that aren't ours (a Google picture) are left alone.

        Best effort: the database is already right, and an orphaned object only costs
        a little storage.
        """
        prefix = f"{self._base_url}/"
        if not url or not url.startswith(prefix):
            return
        try:
            await self._storage.delete(url.removeprefix(prefix))
        except Exception:
            log.warning("could not delete %s", url, exc_info=True)
