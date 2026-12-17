"""The profile picture (avatar) and the photos shown with the self-introduction."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.images import AVATAR, PROFILE_PHOTO, ImageSpec
from app.models import User, UserPhoto
from app.services.media_storage import MediaStorage
from app.services.pictures import StoredPictures

# Photos one profile may show with its self-introduction.
MAX_PROFILE_PHOTOS = 6


class TooManyPhotosError(Exception):
    pass


class PhotoNotFoundError(Exception):
    pass


class ProfilePhotoService:
    def __init__(self, session: AsyncSession, storage: MediaStorage, base_url: str) -> None:
        self._session = session
        self._pictures = StoredPictures(storage, base_url)

    async def set_avatar(self, user: User, upload: bytes) -> User:
        """Replace the user's avatar. Raises InvalidImageError for a bad upload."""
        url = await self._store(user, "avatars", upload, AVATAR)
        previous = user.avatar_url
        user.avatar_url = url
        await self._commit_or_discard(url)
        await self._discard(previous)
        return user

    async def remove_avatar(self, user: User) -> User:
        previous = user.avatar_url
        user.avatar_url = None
        await self._session.commit()
        await self._discard(previous)
        return user

    async def add_photo(self, user: User, upload: bytes) -> User:
        # Checked before the work of resizing, and again under the lock below.
        if len(user.photos) >= MAX_PROFILE_PHOTOS:
            raise TooManyPhotosError
        url = await self._store(user, "photos", upload, PROFILE_PHOTO)

        # Two uploads at once must not both take the last place: lock the user row,
        # then count.
        await self._session.execute(select(User.id).where(User.id == user.id).with_for_update())
        count = await self._session.scalar(
            select(func.count()).select_from(UserPhoto).where(UserPhoto.user_id == user.id)
        )
        if count >= MAX_PROFILE_PHOTOS:
            await self._session.rollback()
            await self._discard(url)
            raise TooManyPhotosError

        self._session.add(UserPhoto(user_id=user.id, url=url))
        await self._commit_or_discard(url)
        await self._session.refresh(user, ["photos"])
        return user

    async def delete_photo(self, user: User, photo_id: int) -> User:
        photo = next((p for p in user.photos if p.id == photo_id), None)
        if photo is None:
            raise PhotoNotFoundError(photo_id)
        url = photo.url
        user.photos.remove(photo)
        await self._session.commit()
        await self._discard(url)
        await self._session.refresh(user, ["photos"])
        return user

    async def detach_all(self, user: User) -> list[str]:
        """Clear the avatar and every photo, for account deletion. Returns their URLs.

        Not committed: the caller commits with the rest of its change, then passes the
        URLs to `discard_all` so no object goes before the rows that point at it.
        """
        await self._session.refresh(user, ["photos"])
        urls = [p.url for p in user.photos]
        if user.avatar_url:
            urls.append(user.avatar_url)
        user.avatar_url = None
        user.photos.clear()  # delete-orphan removes the rows on flush
        return urls

    async def discard_all(self, urls: list[str]) -> None:
        for url in urls:
            await self._discard(url)

    async def _store(self, user: User, folder: str, upload: bytes, spec: ImageSpec) -> str:
        return await self._pictures.store(f"{folder}/{user.id}", upload, spec)

    async def _commit_or_discard(self, url: str) -> None:
        try:
            await self._session.commit()
        except BaseException:
            await self._discard(url)
            raise

    async def _discard(self, url: str | None) -> None:
        await self._pictures.discard(url)
