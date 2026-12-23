from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUserDep, SocialServiceDep, UnrestrictedUserDep
from app.schemas.participation import Member
from app.schemas.social import FriendRequestCreate, FriendRequestResult, FriendRequestsRead
from app.services.social_service import (
    AlreadyFriendsError,
    AlreadyRequestedError,
    FriendRequestNotFoundError,
    NotFriendsError,
    SelfTargetError,
    SocialError,
)
from app.services.user_service import UserNotFoundError

router = APIRouter(tags=["friends"])

_NO_CONTENT = status.HTTP_204_NO_CONTENT


def http_error(exc: SocialError | UserNotFoundError) -> HTTPException:
    match exc:
        case UserNotFoundError():
            return HTTPException(404, "User not found")
        case FriendRequestNotFoundError():
            return HTTPException(404, "No pending friend request with this user")
        case NotFriendsError():
            return HTTPException(404, "You are not friends with this user")
        case AlreadyFriendsError():
            return HTTPException(409, "You are already friends")
        case AlreadyRequestedError():
            return HTTPException(409, "You have already sent this user a request")
        case SelfTargetError():
            return HTTPException(422, "You cannot do this to yourself")
    raise exc


@router.get("/friends", response_model=list[Member])
async def list_friends(user: CurrentUserDep, service: SocialServiceDep) -> list[Member]:
    return [Member.from_user(friend) for friend in await service.list_friends(user)]


@router.delete("/friends/{user_id}", status_code=_NO_CONTENT)
async def remove_friend(user_id: int, user: CurrentUserDep, service: SocialServiceDep) -> Response:
    try:
        await service.unfriend(user, user_id)
    except SocialError as exc:
        raise http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.get("/friends/requests", response_model=FriendRequestsRead)
async def list_friend_requests(
    user: CurrentUserDep, service: SocialServiceDep
) -> FriendRequestsRead:
    return FriendRequestsRead.build(await service.list_requests(user))


@router.post(
    "/friends/requests", response_model=FriendRequestResult, status_code=status.HTTP_201_CREATED
)
async def send_friend_request(
    body: FriendRequestCreate, user: UnrestrictedUserDep, service: SocialServiceDep
) -> FriendRequestResult:
    """Ask to be friends. If the other user had already asked you, you are friends now.

    404 also when either of you has blocked the other. 403 `Account restricted` while
    you are held, suspended or banned.
    """
    try:
        state = await service.send_request(user, body.user_id)
    except (SocialError, UserNotFoundError) as exc:
        raise http_error(exc) from None
    return FriendRequestResult(state=state)


@router.post("/friends/requests/{user_id}/accept", status_code=_NO_CONTENT)
async def accept_friend_request(
    user_id: int, user: CurrentUserDep, service: SocialServiceDep
) -> Response:
    """Accept the request `user_id` sent you."""
    try:
        await service.accept_request(user, user_id)
    except SocialError as exc:
        raise http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.delete("/friends/requests/{user_id}", status_code=_NO_CONTENT)
async def remove_friend_request(
    user_id: int, user: CurrentUserDep, service: SocialServiceDep
) -> Response:
    """Decline the request `user_id` sent you, or withdraw the one you sent them."""
    try:
        await service.remove_request(user, user_id)
    except SocialError as exc:
        raise http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.get("/blocks", response_model=list[Member])
async def list_blocks(user: CurrentUserDep, service: SocialServiceDep) -> list[Member]:
    """Users you have blocked, most recent first."""
    return [Member.from_user(blocked) for blocked in await service.list_blocked(user)]


@router.put("/blocks/{user_id}", status_code=_NO_CONTENT)
async def block_user(user_id: int, user: CurrentUserDep, service: SocialServiceDep) -> Response:
    """Block a user. Ends your friendship; they are not told."""
    try:
        await service.block(user, user_id)
    except (SocialError, UserNotFoundError) as exc:
        raise http_error(exc) from None
    return Response(status_code=_NO_CONTENT)


@router.delete("/blocks/{user_id}", status_code=_NO_CONTENT)
async def unblock_user(user_id: int, user: CurrentUserDep, service: SocialServiceDep) -> Response:
    await service.unblock(user, user_id)
    return Response(status_code=_NO_CONTENT)
