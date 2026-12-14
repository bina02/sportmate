"""Time rules shared by the participation service and the background worker."""

from datetime import timedelta

# How long before the start a game must have `min_players`, or it is cancelled.
# Games posted later than this before their start are not checked.
MIN_PLAYERS_CHECK_BEFORE = timedelta(hours=24)
