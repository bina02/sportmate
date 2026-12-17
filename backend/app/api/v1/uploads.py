"""What every picture upload goes through before its service sees the bytes.

Shared by the profile pictures (users.py) and game covers (games.py), so both count
against one hourly limit per user.
"""

from fastapi import Depends, HTTPException, UploadFile, status

from app.api.deps import CurrentUserDep, RateLimiterDep
from app.core.config import get_settings
from app.domain.images import MAX_UPLOAD_BYTES

# An oversized body never gets this far: BodySizeLimitMiddleware (app/api/middleware.py)
# answers 413 before FastAPI reads it, which it does before these dependencies run.


async def _check_upload_rate(limiter: RateLimiterDep, user: CurrentUserDep) -> None:
    verdict = await limiter.hit(
        f"upload:{user.id}", limit=get_settings().upload_limit_per_hour, window=60 * 60
    )
    if not verdict.allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many uploads",
            headers={"Retry-After": str(verdict.retry_after)},
        )


async def read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Image must be 10 MB or less")
    return data


UPLOAD_GUARDS = [Depends(_check_upload_rate)]
UPLOAD_RESPONSES: dict[int | str, dict[str, object]] = {
    413: {"description": "Larger than 10 MB"},
    422: {"description": "Not a JPEG, PNG or WebP image"},
    429: {"description": "More than the hourly upload limit"},
}
