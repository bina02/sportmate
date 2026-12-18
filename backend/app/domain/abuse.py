"""Limits that keep one player from taking over a game or flooding others.

See docs/abuse.md for the scenarios each rule answers.
"""

from datetime import datetime, timedelta

# Friends one application may bring along.
MAX_COMPANIONS = 3

# Guests without an account one player may bring ("+3"); the host may allow fewer.
MAX_GUESTS = 3

# A friend who was brought along has this long to say yes. Until then their place is
# held; after it the place is freed and nothing is recorded against them.
CONFIRM_WITHIN = timedelta(minutes=30)

# How often one player may apply is limited by settings (`join_limit_per_hour`,
# `join_limit_per_game_per_day`): 10 an hour across all games, and 4 a day for one
# game, which is the first application and three more after cancelling or a no.


def group_limit(capacity: int, allow_companions: bool) -> int:
    """The largest group one application may bring in, the applicant included.

    One group never takes more than half the roster, so a player and three friends
    cannot fill a small game the moment it is posted.
    """
    if not allow_companions:
        return 1
    return max(1, min(1 + MAX_COMPANIONS, capacity // 2))


def guest_limit(capacity: int, max_guests: int) -> int:
    """The most guests one player may bring to this game.

    The host's setting, but never so many that the player and their guests take more
    than half the roster: a group of four cannot fill a game of six on its own.
    """
    return max(0, min(max_guests, MAX_GUESTS, capacity // 2 - 1))


def confirm_deadline(now: datetime, starts_at: datetime) -> datetime:
    """When a brought-along player must have said yes: 30 minutes, or the start if sooner."""
    return min(now + CONFIRM_WITHIN, starts_at)
