"""Where processed pictures are kept: a local folder, or S3 behind CloudFront.

Objects are written once under a random name and never changed, so CloudFront and
browsers may cache them for a year. Replacing a picture writes a new object and
deletes the old one.
"""

import asyncio
from pathlib import Path
from typing import Protocol

from app.core.config import Settings

CONTENT_TYPE = "image/webp"
CACHE_CONTROL = "public, max-age=31536000, immutable"


class MediaStorage(Protocol):
    async def put(self, key: str, data: bytes) -> None: ...

    async def delete(self, key: str) -> None:
        """Remove the object. Missing objects are not an error."""
        ...


class LocalMediaStorage:
    """Files under one folder; the API serves it at /media (app/main.py)."""

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError(f"key escapes the media folder: {key}")
        return path

    async def put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        await asyncio.to_thread(_write, path, data)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


class S3MediaStorage:
    """The media bucket. Credentials come from the instance role (docs/media.md).

    Keys get a `media/` prefix because CloudFront passes the viewer's path through:
    /media/avatars/1/x.webp is read from the object media/avatars/1/x.webp.
    """

    PREFIX = "media/"

    def __init__(self, bucket: str, region: str | None = None) -> None:
        import boto3  # imported here so local runs and tests don't need AWS set up

        self._bucket = bucket
        self._s3 = boto3.client("s3", region_name=region)

    async def put(self, key: str, data: bytes) -> None:
        await asyncio.to_thread(
            self._s3.put_object,
            Bucket=self._bucket,
            Key=self.PREFIX + key,
            Body=data,
            ContentType=CONTENT_TYPE,
            CacheControl=CACHE_CONTROL,
        )

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._s3.delete_object, Bucket=self._bucket, Key=self.PREFIX + key)


def build_media_storage(settings: Settings) -> MediaStorage:
    if settings.media_storage == "s3":
        assert settings.media_bucket  # checked by Settings
        return S3MediaStorage(settings.media_bucket, settings.aws_region)
    return LocalMediaStorage(settings.media_dir)
