from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.chat import GAME_CHAT_OPEN_AFTER_END, game_is_over
from app.domain.enums import ConversationType
from app.domain.events import EventPublisher
from app.models import Conversation, Game, Message, User
from app.repositories.block_repository import BlockRepository
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.friendship_repository import FriendshipRepository
from app.repositories.game_repository import GameRepository
from app.repositories.user_repository import UserRepository
from app.services.game_service import GameNotFoundError
from app.services.user_service import UserNotFoundError


class ChatError(Exception):
    """A request that the chat rules turn down."""


class ConversationNotFoundError(ChatError):
    pass


class NotMemberError(ChatError):
    """DMs are for the two people in them, game chats for players holding a seat."""


class NotFriendsError(ChatError):
    """Only friends can message each other directly."""


class LeftChatError(NotMemberError):
    """The player left this game's chat after the game was over."""


class ReadOnlyError(ChatError):
    pass


class NotGameChatError(ChatError):
    """Only game chats can be left; a DM stays with the two people in it."""


class GameNotOverError(ChatError):
    """A game's chat can be left once the game has ended or was cancelled."""


class SelfTargetError(ChatError):
    pass


@dataclass(frozen=True)
class ConversationView:
    """A conversation as one of its members sees it."""

    conversation: Conversation
    other: User | None
    game: Game | None
    last_message: Message | None
    unread_count: int
    can_send: bool
    # A game chat whose game has ended or was cancelled.
    can_leave: bool = False


@dataclass(frozen=True)
class MessageView:
    message: Message
    # The viewer has blocked the sender; the app shows the message folded.
    sender_blocked: bool


@dataclass(frozen=True)
class _Access:
    member_ids: list[int]
    can_send: bool
    game: Game | None = None


class ChatService:
    """Direct messages between friends and one group chat per game.

    Messages are written through REST and stored before anyone is told; the event to
    online members is sent after the commit and is only a faster way to learn about a
    message that the next fetch would return anyway.
    """

    def __init__(
        self,
        session: AsyncSession,
        conversations: ConversationRepository,
        games: GameRepository,
        users: UserRepository,
        friendships: FriendshipRepository,
        blocks: BlockRepository,
        events: EventPublisher,
    ) -> None:
        self._session = session
        self._conversations = conversations
        self._games = games
        self._users = users
        self._friendships = friendships
        self._blocks = blocks
        self._events = events

    async def conversations(
        self, user: User, now: datetime | None = None
    ) -> list[ConversationView]:
        now = now or datetime.now(UTC)
        rows = await self._conversations.list_for_user(user.id, now - GAME_CHAT_OPEN_AFTER_END)
        others = [row.other.id for row in rows if row.other is not None]
        friends = await self._friendships.friend_ids_among(user.id, others) if others else set()
        return [
            ConversationView(
                conversation=row.conversation,
                other=row.other,
                game=row.game,
                last_message=row.last_message,
                unread_count=row.unread_count,
                # Game chats are only listed while they are open.
                can_send=row.other.id in friends if row.other is not None else True,
                can_leave=row.game is not None
                and game_is_over(row.game.status, row.game.ends_at, now),
            )
            for row in rows
        ]

    async def unread_total(self, user: User, now: datetime | None = None) -> int:
        now = now or datetime.now(UTC)
        return await self._conversations.unread_total(user.id, now - GAME_CHAT_OPEN_AFTER_END)

    async def open_dm(self, user: User, other_id: int) -> ConversationView:
        """The DM with a friend, created on first use."""
        if other_id == user.id:
            raise SelfTargetError(other_id)
        other = await self._users.get(other_id)
        if other is None or await self._blocks.exists_between(user.id, other_id):
            raise UserNotFoundError(other_id)
        if not await self._friendships.friend_ids_among(user.id, [other_id]):
            raise NotFriendsError(other_id)
        conversation = await self._conversations.get_or_create_dm(user.id, other_id)
        await self._session.commit()
        return ConversationView(conversation, other, None, None, 0, can_send=True)

    async def open_game_chat(self, user: User, game_id: int) -> ConversationView:
        """The chat of a game, for players holding a seat in it."""
        game = await self._games.get(game_id)
        if game is None:
            raise GameNotFoundError(game_id)
        conversation = await self._conversations.get_or_create_for_game(game_id)
        await self._session.commit()
        access = await self._access(conversation, user)
        return ConversationView(
            conversation,
            None,
            game,
            None,
            0,
            can_send=access.can_send,
            can_leave=game_is_over(game.status, game.ends_at, datetime.now(UTC)),
        )

    async def leave(self, conversation_id: int, user: User, now: datetime | None = None) -> None:
        """Leave the chat of a game that is over. It drops out of the player's list and
        unread count, and its messages no longer reach them. Leaving twice is fine."""
        now = now or datetime.now(UTC)
        conversation = await self._conversation(conversation_id)
        if conversation.type != ConversationType.GAME:
            raise NotGameChatError(conversation_id)
        if await self._conversations.has_left(conversation_id, user.id):
            return
        access = await self._access(conversation, user, now)
        if not game_is_over(access.game.status, access.game.ends_at, now):
            raise GameNotOverError(conversation_id)
        await self._conversations.leave(conversation_id, user.id)
        await self._session.commit()

    async def messages(
        self, conversation_id: int, user: User, *, before_id: int | None, limit: int
    ) -> list[MessageView]:
        conversation = await self._conversation(conversation_id)
        await self._access(conversation, user)
        page = await self._conversations.messages(conversation_id, before_id=before_id, limit=limit)
        blocked = await self._blocks.blocked_among(user.id, {m.sender_id for m in page})
        return [MessageView(message, message.sender_id in blocked) for message in page]

    async def send(self, conversation_id: int, user: User, body: str) -> MessageView:
        conversation = await self._conversation(conversation_id)
        access = await self._access(conversation, user)
        if not access.can_send:
            raise (
                NotFriendsError(conversation_id)
                if access.game is None
                else ReadOnlyError(conversation_id)
            )
        message = self._conversations.add_message(conversation_id, user, body)
        await self._session.flush()
        # The sender has read their own message.
        await self._conversations.mark_read(conversation_id, user.id, message.id)
        await self._session.refresh(message, ["created_at"])
        await self._session.commit()

        event = _message_event(conversation, message, user)
        recipients = [uid for uid in access.member_ids if uid != user.id]
        blockers = await self._blocks.blockers_of(user.id, recipients)
        await self._events.publish([uid for uid in recipients if uid not in blockers], event)
        if blockers:
            folded = event | {"message": event["message"] | {"sender_blocked": True}}
            await self._events.publish(blockers, folded)
        return MessageView(message, sender_blocked=False)

    async def mark_read(self, conversation_id: int, user: User, message_id: int | None) -> None:
        """Mark the conversation read up to `message_id`, or up to its newest message."""
        conversation = await self._conversation(conversation_id)
        await self._access(conversation, user)
        latest = await self._conversations.latest_message_id(conversation_id)
        if latest is None:
            return
        up_to = latest if message_id is None else min(message_id, latest)
        await self._conversations.mark_read(conversation_id, user.id, up_to)
        await self._session.commit()

    async def _conversation(self, conversation_id: int) -> Conversation:
        conversation = await self._conversations.get(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)
        return conversation

    async def _access(
        self, conversation: Conversation, user: User, now: datetime | None = None
    ) -> _Access:
        """Who is in the conversation and whether this member may write. NotMemberError
        for anyone else."""
        now = now or datetime.now(UTC)
        if conversation.type == ConversationType.DM:
            member_ids = await self._conversations.dm_member_ids(conversation.id)
            if user.id not in member_ids:
                raise NotMemberError(conversation.id)
            (other_id,) = [uid for uid in member_ids if uid != user.id]
            # Ending the friendship (or a block, which ends it) closes the DM for
            # writing; what was said stays readable.
            friends = await self._friendships.friend_ids_among(user.id, [other_id])
            return _Access(member_ids, can_send=bool(friends))

        game = await self._games.get(conversation.game_id)
        member_ids = await self._conversations.game_member_ids(conversation.game_id)
        if user.id not in member_ids:
            if await self._conversations.has_left(conversation.id, user.id):
                raise LeftChatError(conversation.id)
            raise NotMemberError(conversation.id)
        return _Access(
            member_ids, can_send=now <= game.ends_at + GAME_CHAT_OPEN_AFTER_END, game=game
        )


def _message_event(conversation: Conversation, message: Message, sender: User) -> dict:
    return {
        "type": "message",
        "conversation_id": conversation.id,
        "conversation_type": conversation.type.value,
        "game_id": conversation.game_id,
        "message": {
            "id": message.id,
            "sender": {
                "id": sender.id,
                "nickname": sender.nickname,
                "avatar_url": sender.avatar_url,
            },
            "body": message.body,
            "created_at": message.created_at.isoformat(),
            "sender_blocked": False,
        },
    }
