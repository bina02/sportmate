from fastapi import APIRouter, HTTPException, status

from app.api.deps import CurrentUserDep, UserServiceDep
from app.schemas.participation import Member
from app.schemas.user import MyProfile, ProfileUpdate, PublicProfile, UserSportsUpdate
from app.services.user_service import UnknownSportError, UserNotFoundError

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=MyProfile)
async def read_me(user: CurrentUserDep) -> MyProfile:
    return MyProfile.from_user(user)


@router.patch("/me", response_model=MyProfile)
async def update_me(
    body: ProfileUpdate, user: CurrentUserDep, service: UserServiceDep
) -> MyProfile:
    return MyProfile.from_user(await service.update_profile(user, body))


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


@router.get("/{user_id}", response_model=PublicProfile)
async def read_user(user_id: int, _: CurrentUserDep, service: UserServiceDep) -> PublicProfile:
    """Another player's profile. Only signed-in users can see profiles."""
    try:
        user = await service.get(user_id)
    except UserNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found") from None
    return PublicProfile.from_user(user)
