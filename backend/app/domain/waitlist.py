"""What happens to a seat that frees up while people are waiting.

More than three hours before the start, the first group in line that fits is seated
directly. Closer to the start a player may no longer be watching their phone, and
seating them unasked would turn them into a no-show, so the seat is held for them and
they have a short time to accept it. The time gets shorter as the start approaches.
"""

from datetime import datetime, timedelta

# Seats freed earlier than this before the start are given without asking.
ASK_BEFORE_SEATING_WITHIN = timedelta(hours=3)

# (time left until the start is more than, time to accept)
_ACCEPT_WINDOWS = (
    (timedelta(hours=2), timedelta(minutes=15)),
    (timedelta(hours=1), timedelta(minutes=10)),
    (timedelta(0), timedelta(minutes=5)),
)


def offer_deadline(now: datetime, starts_at: datetime) -> datetime | None:
    """When an offer made at `now` expires, or None when the seat is given directly.

    The deadline is worked out again each time the seat moves on to the next player,
    and never falls after the start of the game.
    """
    left = starts_at - now
    if left > ASK_BEFORE_SEATING_WITHIN:
        return None
    for more_than, window in _ACCEPT_WINDOWS:
        if left > more_than:
            return min(now + window, starts_at)
    return starts_at
