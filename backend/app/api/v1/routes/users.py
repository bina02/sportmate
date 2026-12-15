from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile, status

from app.api.deps import (
    AccountServiceDep,
    CurrentUserDep,
    PhoneVerificationServiceDep,
    ProfilePhotoServiceDep,
    RateLimiterDep,
    UserServiceDep,
)
from app.core.config import get_settings
from app.domain.account_keys import UnsupportedPhoneError
from app.domain.images import MAX_UPLOAD_BYTES, InvalidImageError
from app.schemas.participation import Member
from app.schemas.user import (
    AccountDeletion,
    MyProfile,
    PhoneVerification,
    ProfileUpdate,
    UserProfile,
    UserSportsUpdate,
)
from app.services.account_service import PasswordMismatchError
from app.services.phone_verification import (
    InvalidPhoneTokenError,
    PhoneAlreadyVerifiedError,
    PhoneInUseError,
)
from app.services.profile_photo_service import (
    MAX_PROFILE_PHOTOS,
    PhotoNotFoundError,
    TooManyPhotosError,
)
from app.services.user_service import UnknownSportError, UserNotFoundError

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[Member])
async def search_users(
    user: CurrentUserDep,
    service: UserServiceDep,
    nickname: Annotated[str, Query(min_length=1, max_length=50, description="Part of a nickname")],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[Member]:
    """Find players by nickname, for example to send a friend request."""
    return [Member.from_user(found) for found in await service.search(user, nickname, limit)]


@router.get("/me", response_model=MyProfile)
async def read_me(user: CurrentUserDep) -> MyProfile:
    return MyProfile.from_user(user)


@router.patch("/me", response_model=MyProfile)
async def update_me(
    body: ProfileUpdate, user: CurrentUserDep, service: UserServiceDep
) -> MyProfile:
    return MyProfile.from_user(await service.update_profile(user, body))


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    body: AccountDeletion, user: CurrentUserDep, service: AccountServiceDep
) -> Response:
    """Delete the account (退会). Cannot be undone.

    Leaves every upcoming game (seats go to the waitlist), calls off upcoming games the
    user hosts and tells their players, and wipes personal data. Past games and chat
    messages stay, shown as 退会したユーザー. The token stops working at once.
    403 when the password is wrong.
    """
    try:
        await service.delete(user, body.password)
    except PasswordMismatchError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Incorrect password") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/phone", response_model=MyProfile)
async def verify_phone(
    body: PhoneVerification,
    user: CurrentUserDep,
    service: PhoneVerificationServiceDep,
    limiter: RateLimiterDep,
) -> MyProfile:
    """Tie a phone number, verified by SMS through Firebase, to the account.

    The app sends the Firebase ID token it got after the user typed the code. Only a
    keyed hash of the number is kept. If a deleted account had the same number, its
    attendance record now counts for this account too (docs/phone-verification.md).

    401 the token did not check out (or is older than 10 minutes), 422 not a Japanese
    mobile or US number, 409 `Phone number in use` by another account, 409 `Another phone
    number is already verified`, 404 when phone verification is not set up.
    """
    verdict = await limiter.hit(f"phone-verify:{user.id}", limit=5, window=60 * 60)
    if not verdict.allowed:
        raise HTTPException(
            429, "Too many attempts", headers={"Retry-After": str(verdict.retry_after)}
        )
    try:
        await service.verify(user, body.id_token)
    except InvalidPhoneTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from None
    except UnsupportedPhoneError:
        raise HTTPException(422, "Only Japanese mobile or US numbers can be used") from None
    except PhoneInUseError:
        raise HTTPException(409, "Phone number in use") from None
    except PhoneAlreadyVerifiedError:
        raise HTTPException(409, "Another phone number is already verified") from None
    return MyProfile.from_user(user)


@router.put("/me/sports", response_model=MyProfile)
async def replace_my_sports(
    body: UserSportsUpdate, user: CurrentUserDep, service: UserServiceDep
) -> MyProfile:
    """Replace the sports the user plays and their skill level in each."""
    try:
        user = await service.replace_sports(user, body.sports)
    except UnknownSportError as exc:
        raise HTTPException(422, f"Unknown sport code(s): {', '.join(exc.codes)}") from None
    return MyProfile.from_user(user)


# --- Pictures ------------------------------------------------------------------

# Room for the multipart boundary and headers around the file.
_MULTIPART_OVERHEAD = 16 * 1024


def _refuse_large_body(request: Request) -> None:
    """Turn away an oversized upload from its Content-Length, before reading it."""
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > MAX_UPLOAD_BYTES + _MULTIPART_OVERHEAD:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Image must be 10 MB or less")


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


async def _read_upload(file: UploadFile) -> bytes:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Image must be 10 MB or less")
    return data


_upload_guards = [Depends(_refuse_large_body), Depends(_check_upload_rate)]
_upload_responses: dict[int | str, dict[str, object]] = {
    413: {"description": "Larger than 10 MB"},
    422: {"description": "Not a JPEG, PNG or WebP image"},
    429: {"description": "More than the hourly upload limit"},
}


@router.post(
    "/me/avatar",
    response_model=MyProfile,
    dependencies=_upload_guards,
    responses=_upload_responses,
)
async def upload_avatar(
    file: UploadFile, user: CurrentUserDep, service: ProfilePhotoServiceDep
) -> MyProfile:
    """Set the profile picture. JPEG, PNG or WebP up to 10 MB.

    The image is cropped to a 400px square and stored as WebP without its metadata.
    """
    try:
        user = await service.set_avatar(user, await _read_upload(file))
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return MyProfile.from_user(user)


@router.delete("/me/avatar", response_model=MyProfile)
async def delete_avatar(user: CurrentUserDep, service: ProfilePhotoServiceDep) -> MyProfile:
    """Go back to the initial-letter avatar."""
    return MyProfile.from_user(await service.remove_avatar(user))


@router.post(
    "/me/photos",
    response_model=MyProfile,
    status_code=status.HTTP_201_CREATED,
    dependencies=_upload_guards,
    responses=_upload_responses | {409: {"description": "Already has the most photos"}},
)
async def add_photo(
    file: UploadFile, user: CurrentUserDep, service: ProfilePhotoServiceDep
) -> MyProfile:
    """Add a photo to the self-introduction, up to 6 (409 beyond that).

    Resized to fit 1600px and stored as WebP without its metadata (no GPS position).
    """
    try:
        user = await service.add_photo(user, await _read_upload(file))
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except TooManyPhotosError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Up to {MAX_PROFILE_PHOTOS} photos"
        ) from None
    return MyProfile.from_user(user)


@router.delete("/me/photos/{photo_id}", response_model=MyProfile)
async def delete_photo(
    photo_id: int, user: CurrentUserDep, service: ProfilePhotoServiceDep
) -> MyProfile:
    try:
        user = await service.delete_photo(user, photo_id)
    except PhotoNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Photo not found") from None
    return MyProfile.from_user(user)


@router.get("/me/friends", response_model=list[Member])
async def list_my_friends(user: CurrentUserDep, service: UserServiceDep) -> list[Member]:
    """Accepted friends, who can be brought along when applying for a game."""
    return [Member.from_user(friend) for friend in await service.list_friends(user)]


@router.get("/{user_id}", response_model=UserProfile)
async def read_user(user_id: int, viewer: CurrentUserDep, service: UserServiceDep) -> UserProfile:
    """A player's profile with their attendance record. Signed-in users only.

    404 when either of the two has blocked the other.
    """
    try:
        profile = await service.profile_for(viewer, user_id)
    except UserNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found") from None
    return UserProfile.build(profile.user, profile.friendship, profile.attendance)
