"""Chat rules."""

from datetime import timedelta

MAX_MESSAGE_LENGTH = 2000

# A game's chat stays open this long after the game ends (thanks, lost property,
# "same time next week?") and is read-only afterwards.
GAME_CHAT_OPEN_AFTER_END = timedelta(days=7)
