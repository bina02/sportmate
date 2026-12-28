"""Calling for substitutes while a game is being played (急募).

Joining normally stops when a game starts. When a player does not turn up or has to
leave, the host can ask for as many substitutes as the game is short of. The call goes
to the players who were waiting for this game and to players in the same area (those
who list the game's sport first, then anyone else); whoever accepts first gets the
seat and checks in on arrival. While a call is open the game also shows in the search.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

# A call can be opened from the start of the game until this long before its end, and
# closes then: arriving later is not worth the trip.
CLOSES_BEFORE_END = timedelta(minutes=15)
# Calls a host may open for one game. Each call notifies people who are not in it.
MAX_CALLS_PER_GAME = 3
# How many players outside the game's own waitlist one call reaches.
MAX_NEARBY_RECIPIENTS = 50
# The most seats one call asks for.
MAX_SEATS_PER_CALL = 5
# A substitute on their way counts as a filled seat for this long after accepting.
# One who has still not checked in by then can be replaced with another call.
ARRIVAL_TIME = timedelta(minutes=30)


@dataclass(frozen=True)
class SeatOnTheDay:
    """One seated entry as it stands during the game."""

    # The player and the guests who came with them.
    seats: int
    checked_in: bool
    left_early: bool
    # A substitute who accepted a call and is expected to arrive.
    on_the_way: bool = False


def call_window(starts_at: datetime, ends_at: datetime) -> tuple[datetime, datetime]:
    """From when a call may be opened, and when it closes."""
    return starts_at, ends_at - CLOSES_BEFORE_END


def vacancies(capacity: int, entries: Iterable[SeatOnTheDay]) -> int:
    """How many players the game is short of right now.

    Counted from who is actually there: players who checked in and have not left,
    plus substitutes on their way. A seated player who never checked in, or who left,
    is a place that can be filled, and so is a seat nobody took before the start.
    """
    present = sum(
        entry.seats
        for entry in entries
        if (entry.checked_in and not entry.left_early) or entry.on_the_way
    )
    return max(0, capacity - present)
