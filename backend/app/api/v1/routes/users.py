from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import (
    AccountServiceDep,
    CurrentUserDep,
    PhoneVerificationServiceDep,
    RateLimiterDep,
    UserServiceDep,
)
from app.domain.account_keys import UnsupportedPhoneError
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
