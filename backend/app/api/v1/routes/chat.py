from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import ChatServiceDep, CurrentUserDep, UnrestrictedUserDep
from app.domain.errors import GameNotFoundError
from app.schemas.chat import (
    ConversationRead,
    DmCreate,
    MessageCreate,
    MessageRead,
    ReadMarker,
    UnreadCount,
)
from app.services.chat_service import (
    ChatError,
    ConversationNotFoundError,
    GameNotOverError,
    LeftChatError,
    NotFriendsError,
    NotGameChatError,
    NotMemberError,
    ReadOnlyError,
    SelfTargetError,
)
from app.services.user_service import UserNotFoundError

router = APIRouter(tags=["chat"])

_Failure = ChatError | GameNotFoundError | UserNotFoundError


def _http_error(exc: _Failure) -> HTTPException:
    match exc:
        case ConversationNotFoundError():
            return HTTPException(404, "Conversation not found")
        case GameNotFoundError():
            return HTTPException(404, "Game not found")
        case UserNotFoundError():
            return HTTPException(404, "User not found")
        case LeftChatError():
            return HTTPException(403, "You left this chat")
        case NotMemberError():
            return HTTPException(403, "You are not in this conversation")
        case NotFriendsError():
            return HTTPException(403, "You can only message friends")
        case ReadOnlyError():
            return HTTPException(409, "This chat is closed")
        case GameNotOverError():
            return HTTPException(409, "You can leave a game's chat once the game is over")
        case NotGameChatError():
            return HTTPException(422, "Only game chats can be left")
        case SelfTargetError():
            return HTTPException(422, "You cannot message yourself")
    raise exc


@router.get("/conversations", response_model=list[ConversationRead])
async def list_conversations(
    user: CurrentUserDep, service: ChatServiceDep
) -> list[ConversationRead]:
    """Your DMs and the chats of the games you hold a seat in, latest activity first."""
    return [ConversationRead.build(view) for view in await service.conversations(user)]


@router.get("/conversations/unread-count", response_model=UnreadCount)
async def count_unread(user: CurrentUserDep, service: ChatServiceDep) -> UnreadCount:
    return UnreadCount(unread_count=await service.unread_total(user))


@router.post("/conversations/dm", response_model=ConversationRead)
async def open_dm(
    body: DmCreate, user: CurrentUserDep, service: ChatServiceDep
) -> ConversationRead:
    """The DM with a friend; created the first time. 403 unless you are friends."""
    try:
        view = await service.open_dm(user, body.user_id)
    except (ChatError, UserNotFoundError) as exc:
        raise _http_error(exc) from None
    return ConversationRead.build(view)


@router.get("/games/{game_id}/conversation", response_model=ConversationRead)
async def open_game_chat(
    game_id: int, user: CurrentUserDep, service: ChatServiceDep
) -> ConversationRead:
    """The game's chat. Only players holding a seat see it (403 otherwise)."""
    try:
        view = await service.open_game_chat(user, game_id)
    except (ChatError, GameNotFoundError) as exc:
        raise _http_error(exc) from None
    return ConversationRead.build(view)


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageRead])
async def list_messages(
    conversation_id: int,
    user: CurrentUserDep,
    service: ChatServiceDep,
    before: Annotated[int | None, Query(description="Message id; older messages only")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[MessageRead]:
    """One page of messages, oldest first. Page back with `before=<first id>`."""
    try:
        page = await service.messages(conversation_id, user, before_id=before, limit=limit)
    except ChatError as exc:
        raise _http_error(exc) from None
    return [MessageRead.build(view) for view in page]


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=MessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    conversation_id: int,
    body: MessageCreate,
    user: UnrestrictedUserDep,
    service: ChatServiceDep,
) -> MessageRead:
    """Send a message. Members who are online get it over the WebSocket (`/ws`).

    403 `Account restricted` while the sender is held, suspended or banned.
    """
    try:
        view = await service.send(conversation_id, user, body.body)
    except ChatError as exc:
        raise _http_error(exc) from None
    return MessageRead.build(view)


@router.post("/conversations/{conversation_id}/read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_read(
    conversation_id: int, body: ReadMarker, user: CurrentUserDep, service: ChatServiceDep
) -> Response:
    try:
        await service.mark_read(conversation_id, user, body.message_id)
    except ChatError as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/conversations/{conversation_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_conversation(
    conversation_id: int, user: CurrentUserDep, service: ChatServiceDep
) -> Response:
    """Leave the chat of a game that has ended or was cancelled (409 before that). It
    drops out of your list and its messages stop reaching you; there is no way back in."""
    try:
        await service.leave(conversation_id, user)
    except ChatError as exc:
        raise _http_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
