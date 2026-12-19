"""What happens to a seat that frees up while people are waiting.

More than three hours before the start, the first group in line that fits is seated
directly. Closer to the start a player may no longer be watching their phone, and
seating them unasked would turn them into a no-show, so the seat is held for them and
they have a short time to accept it. The time gets shorter as the start approaches.

While the game is still more than those three hours away, a seat the first group in
line cannot use (it needs two, one is free) is kept for that group: nobody behind it and
no new applicant takes it, so a group is not passed over again and again. Inside the
three hours, or when the game is short of its minimum, filling the game comes first
and the seat goes to whoever fits.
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


def keeps_seats_for_first_in_line(
    now: datetime, starts_at: datetime, seated: int, min_players: int | None
) -> bool:
    """Whether a free seat waits for the first group in line instead of whoever fits.

    `seated` is the number of seats taken without the ones being handed over. Not
    close to the start, where an empty seat can no longer be filled later, and not
    while the game is below its minimum and would be cancelled for it.
    """
    if starts_at - now <= ASK_BEFORE_SEATING_WITHIN:
        return False
    return min_players is None or seated >= min_players
