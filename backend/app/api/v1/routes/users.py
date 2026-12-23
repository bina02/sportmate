from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile, status

from app.api.deps import (
    AccountServiceDep,
    CurrentProfileUserDep,
    CurrentUserDep,
    PhoneVerificationServiceDep,
    ProfilePhotoServiceDep,
    RateLimiterDep,
    SessionDep,
    UserServiceDep,
)
from app.api.v1.uploads import UPLOAD_GUARDS, UPLOAD_RESPONSES, read_upload
from app.domain.account_keys import UnsupportedPhoneError
from app.domain.images import InvalidImageError
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenResponse
from app.schemas.participation import FoundUser, Member
from app.schemas.user import (
    AccountDeletion,
    MyProfile,
    PhoneVerification,
    ProfileUpdate,
    UserProfile,
    UserSportsUpdate,
)
from app.services.account_service import PasswordMismatchError
from app.services.auth_service import AuthService
from app.services.phone_verification import (
    InvalidPhoneTokenError,
    PhoneAlreadyVerifiedError,
    PhoneInUseError,
    PhoneOnAnotherAccountError,
)
from app.services.profile_photo_service import (
    MAX_PROFILE_PHOTOS,
    PhotoNotFoundError,
    TooManyPhotosError,
)
from app.services.user_service import (
    HandleTakenError,
    ReservedHandleError,
    UnknownSportError,
    UserNotFoundError,
)

router = APIRouter(prefix="/users", tags=["users"])


# Fixed `detail` the web app matches on to show its own message.
HANDLE_TAKEN = "handle_taken"


@router.get("", response_model=list[FoundUser])
async def search_users(
    user: CurrentUserDep,
    service: UserServiceDep,
    nickname: Annotated[
        str | None, Query(min_length=1, max_length=50, description="Part of a nickname")
    ] = None,
    handle: Annotated[
        str | None,
        Query(min_length=1, max_length=40, description="A whole ID, with or without @"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[FoundUser]:
    """Find players to send a friend request: by part of a nickname, or by their exact ID.

    Send one of `nickname` and `handle` (422 for neither or both). An ID finds at most
    one player and nothing for part of an ID.
    """
    if (nickname is None) == (handle is None):
        raise HTTPException(422, "Send either nickname or handle")
    if handle is not None:
        found = await service.find_by_handle(user, handle)
    else:
        found = await service.search(user, nickname, limit)
    return [FoundUser.from_user(player) for player in found]


@router.get("/me", response_model=MyProfile)
async def read_me(user: CurrentProfileUserDep) -> MyProfile:
    return MyProfile.from_user(user)


@router.patch("/me", response_model=MyProfile)
async def update_me(
    body: ProfileUpdate, user: CurrentProfileUserDep, service: UserServiceDep
) -> MyProfile:
    """Change profile fields. 409 `handle_taken` when another account has the new ID."""
    try:
        return MyProfile.from_user(await service.update_profile(user, body))
    except HandleTakenError:
        raise HTTPException(status.HTTP_409_CONFLICT, HANDLE_TAKEN) from None
    except ReservedHandleError:
        raise HTTPException(422, "this handle is reserved") from None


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
    user: CurrentProfileUserDep,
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
    except PhoneOnAnotherAccountError as exc:
        # The person proved the number, so they may see whose account it is.
        raise HTTPException(
            409,
            {
                "code": "PHONE_ON_ANOTHER_ACCOUNT",
                "message": "Phone number in use",
                "account": Member.from_user(exc.holder).model_dump(),
            },
        ) from None
    except PhoneInUseError:
        raise HTTPException(409, "Phone number in use") from None
    except PhoneAlreadyVerifiedError:
        raise HTTPException(409, "Another phone number is already verified") from None
    return MyProfile.from_user(user)


@router.post("/me/phone/merge", response_model=TokenResponse)
async def merge_into_phone_account(
    body: PhoneVerification,
    user: CurrentUserDep,
    service: PhoneVerificationServiceDep,
    accounts: AccountServiceDep,
    limiter: RateLimiterDep,
    session: SessionDep,
) -> TokenResponse:
    """Move this new account's LINE/Google login to the account that has the phone.

    For a `409 PHONE_ON_ANOTHER_ACCOUNT` from `POST /me/phone`: the same Firebase token
    again. The new account is retired (it has no games, friends or messages) and the
    answer signs the person in as the existing account, which is told a login was
    added. 409 `Phone number in use` when that is no longer possible.
    """
    verdict = await limiter.hit(f"phone-verify:{user.id}", limit=5, window=60 * 60)
    if not verdict.allowed:
        raise HTTPException(
            429, "Too many attempts", headers={"Retry-After": str(verdict.retry_after)}
        )
    try:
        holder = await service.merge(user, body.id_token)
    except InvalidPhoneTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from None
    except UnsupportedPhoneError:
        raise HTTPException(422, "Only Japanese mobile or US numbers can be used") from None
    except PhoneInUseError:
        raise HTTPException(409, "Phone number in use") from None
    except PhoneAlreadyVerifiedError:
        raise HTTPException(409, "Another phone number is already verified") from None
    await accounts.retire(user)
    holder = await UserRepository(session).load_profile(holder)
    token, expires_in = AuthService.issue_token(holder)
    return TokenResponse(
        access_token=token, expires_in=expires_in, user=MyProfile.from_user(holder)
    )


@router.put("/me/sports", response_model=MyProfile)
async def replace_my_sports(
    body: UserSportsUpdate, user: CurrentProfileUserDep, service: UserServiceDep
) -> MyProfile:
    """Replace the sports the user plays and their skill level in each."""
    try:
        user = await service.replace_sports(user, body.sports)
    except UnknownSportError as exc:
        raise HTTPException(422, f"Unknown sport code(s): {', '.join(exc.codes)}") from None
    return MyProfile.from_user(user)


# --- Pictures ------------------------------------------------------------------


@router.post(
    "/me/avatar",
    response_model=MyProfile,
    dependencies=UPLOAD_GUARDS,
    responses=UPLOAD_RESPONSES,
)
async def upload_avatar(
    file: UploadFile, user: CurrentProfileUserDep, service: ProfilePhotoServiceDep
) -> MyProfile:
    """Set the profile picture. JPEG, PNG or WebP up to 10 MB.

    The image is cropped to a 400px square and stored as WebP without its metadata.
    """
    try:
        user = await service.set_avatar(user, await read_upload(file))
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return MyProfile.from_user(user)


@router.delete("/me/avatar", response_model=MyProfile)
async def delete_avatar(user: CurrentProfileUserDep, service: ProfilePhotoServiceDep) -> MyProfile:
    """Go back to the initial-letter avatar."""
    return MyProfile.from_user(await service.remove_avatar(user))


@router.post(
    "/me/photos",
    response_model=MyProfile,
    status_code=status.HTTP_201_CREATED,
    dependencies=UPLOAD_GUARDS,
    responses=UPLOAD_RESPONSES | {409: {"description": "Already has the most photos"}},
)
async def add_photo(
    file: UploadFile, user: CurrentProfileUserDep, service: ProfilePhotoServiceDep
) -> MyProfile:
    """Add a photo to the self-introduction, up to 6 (409 beyond that).

    Resized to fit 1600px and stored as WebP without its metadata (no GPS position).
    """
    try:
        user = await service.add_photo(user, await read_upload(file))
    except InvalidImageError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except TooManyPhotosError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Up to {MAX_PROFILE_PHOTOS} photos"
        ) from None
    return MyProfile.from_user(user)


@router.delete("/me/photos/{photo_id}", response_model=MyProfile)
async def delete_photo(
    photo_id: int, user: CurrentProfileUserDep, service: ProfilePhotoServiceDep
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
