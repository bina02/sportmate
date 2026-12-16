"""Chat rules."""

from datetime import datetime, timedelta

from app.domain.enums import GameStatus

MAX_MESSAGE_LENGTH = 2000

# A game's chat stays open this long after the game ends (thanks, lost property,
# "same time next week?") and is read-only afterwards.
GAME_CHAT_OPEN_AFTER_END = timedelta(days=7)


def game_is_over(status: GameStatus, ends_at: datetime, now: datetime) -> bool:
    """A player may leave a game's chat once the game has ended or was called off.

    Before that the chat is how the players arrange the game, and the way out is to
    cancel the participation, which also takes them out of the chat.
    """
    return status in (GameStatus.FINISHED, GameStatus.CANCELLED) or ends_at <= now
