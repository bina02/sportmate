from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Row, and_, exists, func, select, union
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, joinedload

from app.domain.enums import ConversationType, ParticipationStatus
from app.models import (
    Conversation,
    ConversationLeave,
    ConversationMember,
    ConversationRead,
    Game,
    Message,
    Participation,
    User,
)


def dm_key(a: int, b: int) -> str:
    return f"{min(a, b)}:{max(a, b)}"


@dataclass(frozen=True)
class ConversationRow:
    """A conversation in a user's list."""

    conversation: Conversation
    # The other person of a DM, or the game of a game chat.
    other: User | None
    game: Game | None
    last_message: Message | None
    unread_count: int


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, conversation_id: int) -> Conversation | None:
        return await self._session.get(Conversation, conversation_id)

    def add_for_game(self, game_id: int) -> None:
        """The chat of a game that is being posted (one per game)."""
        self._session.add(Conversation(type=ConversationType.GAME, game_id=game_id))

    async def get_or_create_dm(self, a: int, b: int) -> Conversation:
        """The one DM between two users. Concurrent first messages end with one row."""
        key = dm_key(a, b)
        await self._session.execute(
            insert(Conversation)
            .values(type=ConversationType.DM, dm_key=key)
            .on_conflict_do_nothing(index_elements=["dm_key"])
        )
        conversation = await self._session.scalar(
            select(Conversation).where(Conversation.dm_key == key)
        )
        await self._session.execute(
            insert(ConversationMember)
            .values([{"conversation_id": conversation.id, "user_id": uid} for uid in (a, b)])
            .on_conflict_do_nothing()
        )
        return conversation

    async def get_or_create_for_game(self, game_id: int) -> Conversation:
        await self._session.execute(
            insert(Conversation)
            .values(type=ConversationType.GAME, game_id=game_id)
            .on_conflict_do_nothing(index_elements=["game_id"])
        )
        return await self._session.scalar(
            select(Conversation).where(Conversation.game_id == game_id)
        )

    async def dm_member_ids(self, conversation_id: int) -> list[int]:
        stmt = select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id
        )
        return list((await self._session.scalars(stmt)).all())

    async def game_member_ids(self, game_id: int) -> list[int]:
        """Members of a game chat are the players holding a seat, the host included,
        except those who left the chat once the game was over."""
        stmt = select(Participation.user_id).where(
            Participation.game_id == game_id,
            Participation.status == ParticipationStatus.JOINED,
            ~exists().where(
                Conversation.game_id == game_id,
                ConversationLeave.conversation_id == Conversation.id,
                ConversationLeave.user_id == Participation.user_id,
            ),
        )
        return list((await self._session.scalars(stmt)).all())

    async def has_left(self, conversation_id: int, user_id: int) -> bool:
        return bool(
            await self._session.scalar(
                select(
                    exists().where(
                        ConversationLeave.conversation_id == conversation_id,
                        ConversationLeave.user_id == user_id,
                    )
                )
            )
        )

    async def leave(self, conversation_id: int, user_id: int) -> None:
        """Record that the user left the chat; leaving twice is the same as once."""
        await self._session.execute(
            insert(ConversationLeave)
            .values(conversation_id=conversation_id, user_id=user_id)
            .on_conflict_do_nothing()
        )

    def add_message(self, conversation_id: int, sender: User, body: str) -> Message:
        message = Message(conversation_id=conversation_id, sender=sender, body=body)
        self._session.add(message)
        return message

    async def messages(
        self, conversation_id: int, *, before_id: int | None, limit: int
    ) -> Sequence[Message]:
        """One page ending just before `before_id` (or at the newest), oldest first."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .options(joinedload(Message.sender))
            .order_by(Message.id.desc())
            .limit(limit)
        )
        if before_id is not None:
            stmt = stmt.where(Message.id < before_id)
        return list(reversed((await self._session.scalars(stmt)).all()))

    async def mark_read(self, conversation_id: int, user_id: int, message_id: int) -> None:
        """Move the user's read marker forward; it never moves back."""
        stmt = insert(ConversationRead).values(
            conversation_id=conversation_id, user_id=user_id, last_read_message_id=message_id
        )
        await self._session.execute(
            stmt.on_conflict_do_update(
                index_elements=["conversation_id", "user_id"],
                set_={
                    "last_read_message_id": func.greatest(
                        ConversationRead.last_read_message_id, stmt.excluded.last_read_message_id
                    )
                },
            )
        )

    async def latest_message_id(self, conversation_id: int) -> int | None:
        return await self._session.scalar(
            select(func.max(Message.id)).where(Message.conversation_id == conversation_id)
        )

    async def list_for_user(
        self, user_id: int, game_chats_since: datetime
    ) -> list[ConversationRow]:
        """The user's DMs and the chats of games they hold a seat in.

        Game chats are listed for games that end after `game_chats_since`, unless the
        user has left them. Most recent
        activity first; conversations without messages come last.
        """
        last_id = (
            select(func.max(Message.id))
            .where(Message.conversation_id == Conversation.id)
            .correlate(Conversation)
            .scalar_subquery()
        )
        read_up_to = (
            select(ConversationRead.last_read_message_id)
            .where(
                ConversationRead.conversation_id == Conversation.id,
                ConversationRead.user_id == user_id,
            )
            .correlate(Conversation)
            .scalar_subquery()
        )
        unread = (
            select(func.count())
            .select_from(Message)
            .where(
                Message.conversation_id == Conversation.id,
                Message.sender_id != user_id,
                Message.id > func.coalesce(read_up_to, 0),
            )
            .correlate(Conversation)
            .scalar_subquery()
        )
        dms = (
            select(Conversation, User, last_id, unread)
            .join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
            .join(
                # The other member of the DM.
                User,
                User.id
                == select(ConversationMember.user_id)
                .where(
                    ConversationMember.conversation_id == Conversation.id,
                    ConversationMember.user_id != user_id,
                )
                .correlate(Conversation)
                .scalar_subquery(),
            )
            .where(ConversationMember.user_id == user_id)
        )
        games = (
            select(Conversation, Game, last_id, unread)
            .join(Game, Game.id == Conversation.game_id)
            # The list shows the game's picture, which needs its sport.
            .options(joinedload(Game.sport))
            .join(
                Participation,
                and_(
                    Participation.game_id == Game.id,
                    Participation.user_id == user_id,
                    Participation.status == ParticipationStatus.JOINED,
                ),
            )
            .where(
                Game.ends_at > game_chats_since,
                ~exists().where(
                    ConversationLeave.conversation_id == Conversation.id,
                    ConversationLeave.user_id == user_id,
                ),
            )
        )
        rows: list[tuple[Row, bool]] = [(row, True) for row in await self._session.execute(dms)]
        rows += [(row, False) for row in await self._session.execute(games)]
        last_messages = await self._messages_by_id([row[2] for row, _ in rows if row[2]])
        result = [
            ConversationRow(
                conversation=row[0],
                other=row[1] if is_dm else None,
                game=None if is_dm else row[1],
                last_message=last_messages.get(row[2]),
                unread_count=row[3],
            )
            for row, is_dm in rows
        ]
        result.sort(
            key=lambda r: (r.last_message.id if r.last_message else 0, r.conversation.id),
            reverse=True,
        )
        return result

    async def unread_total(self, user_id: int, game_chats_since: datetime) -> int:
        """The sum of `unread_count` over `list_for_user`, in one aggregate query.

        The conversations counted are the ones that list shows: DMs the user is in
        (with another member who still has a row) and the chats of games they hold a
        seat in that end after `game_chats_since` and that they have not left.
        """
        other_member = aliased(ConversationMember)
        dm_ids = (
            select(ConversationMember.conversation_id)
            .join(
                other_member,
                and_(
                    other_member.conversation_id == ConversationMember.conversation_id,
                    other_member.user_id != user_id,
                ),
            )
            .join(User, User.id == other_member.user_id)
            .where(ConversationMember.user_id == user_id)
        )
        game_ids = (
            select(Conversation.id)
            .join(Game, Game.id == Conversation.game_id)
            .join(
                Participation,
                and_(
                    Participation.game_id == Game.id,
                    Participation.user_id == user_id,
                    Participation.status == ParticipationStatus.JOINED,
                ),
            )
            .where(
                Game.ends_at > game_chats_since,
                ~exists().where(
                    ConversationLeave.conversation_id == Conversation.id,
                    ConversationLeave.user_id == user_id,
                ),
            )
        )
        visible = union(dm_ids, game_ids).subquery()
        stmt = (
            select(func.count())
            .select_from(Message)
            .join(visible, visible.c[0] == Message.conversation_id)
            .outerjoin(
                ConversationRead,
                and_(
                    ConversationRead.conversation_id == Message.conversation_id,
                    ConversationRead.user_id == user_id,
                ),
            )
            .where(
                Message.sender_id != user_id,
                Message.id > func.coalesce(ConversationRead.last_read_message_id, 0),
            )
        )
        return await self._session.scalar(stmt) or 0

    async def _messages_by_id(self, ids: Collection[int]) -> dict[int, Message]:
        if not ids:
            return {}
        stmt = select(Message).where(Message.id.in_(ids)).options(joinedload(Message.sender))
        return {message.id: message for message in await self._session.scalars(stmt)}
