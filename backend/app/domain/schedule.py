"""Time rules shared by the participation service and the background worker."""

from datetime import timedelta

# How long before the start a game must have `min_players`, or it is cancelled.
# Games posted later than this before their start are not checked.
MIN_PLAYERS_CHECK_BEFORE = timedelta(hours=24)

# How long before the start a venue left as "book once enough players join" must be
# booked, or the game is cancelled. The same 24 hours as the minimum-players check, so
# players learn whether the game is on at one moment, a day ahead.
BOOKING_DEADLINE_BEFORE = timedelta(hours=24)
