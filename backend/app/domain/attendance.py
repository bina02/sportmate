"""Check-in and attendance rules.

Attendance is decided by each player's own check-in, not by the host. The host checks
in like everyone else.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from math import asin, cos, radians, sin, sqrt

from app.domain.enums import Attendance, CheckInMethod

# Check-in opens this long before the start and closes this long after it.
CHECK_IN_OPENS_BEFORE = timedelta(minutes=30)
CHECK_IN_CLOSES_AFTER = timedelta(minutes=30)

# Radius around a pinned location; registered venues carry their own.
DEFAULT_RADIUS_M = 100
# The radius is widened by the accuracy the phone reports, but never beyond this.
MAX_RADIUS_M = 300

# How long a QR code shown by a checked-in player stays valid. The app shows a new
# one every 30 seconds; the extra time covers the scan and the request.
QR_TOKEN_LIFETIME = timedelta(seconds=45)

# After the game ends, players have this long to vouch for (or dispute) someone who
# could not check in. Then the worker makes attendance final.
REVIEW_PERIOD = timedelta(hours=24)
# Players with no relation to the absent one who must say "they were there".
VOUCHES_NEEDED = 2
# Vouching is for the dead battery, not a habit: it counts this often per player...
PEER_RELIEF_LIMIT = 2
# ...within this period.
PEER_RELIEF_PERIOD = timedelta(days=90)
# With fewer check-ins the game is taken not to have happened (rain, no court).
MIN_CHECK_INS_FOR_GAME = 2

# Leaving a seat this close to the start is recorded as a late cancellation.
LATE_CANCEL_WITHIN = timedelta(hours=3)
# Leaving because a blocked user was seated later is not recorded, this often...
BLOCK_WAIVER_LIMIT = 2
# ...within this period.
BLOCK_WAIVER_PERIOD = timedelta(days=90)


def check_in_window(starts_at: datetime) -> tuple[datetime, datetime]:
    return starts_at - CHECK_IN_OPENS_BEFORE, starts_at + CHECK_IN_CLOSES_AFTER


def allowed_radius_m(venue_radius_m: int, accuracy_m: float) -> float:
    """How far from the venue a reported position may be."""
    return min(venue_radius_m + max(accuracy_m, 0.0), max(venue_radius_m, MAX_RADIUS_M))


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres (haversine). Exact enough at these distances."""
    earth_radius_m = 6_371_000
    d_lat, d_lng = radians(lat2 - lat1), radians(lng2 - lng1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    return 2 * earth_radius_m * asin(sqrt(a))


@dataclass(frozen=True)
class PlayerRecord:
    """What is known about one seated player when attendance is made final."""

    checked_in: bool
    vouches: int = 0
    disputes: int = 0
    # Times vouching already counted for this player within PEER_RELIEF_PERIOD.
    reliefs_used: int = 0


def judge(players: dict[int, PlayerRecord]) -> dict[int, tuple[Attendance, CheckInMethod | None]]:
    """Final attendance per player id. The method is set when vouching decided it."""
    if sum(p.checked_in for p in players.values()) < MIN_CHECK_INS_FOR_GAME:
        return {pid: (Attendance.VOID, None) for pid in players}
    result: dict[int, tuple[Attendance, CheckInMethod | None]] = {}
    for pid, player in players.items():
        if player.checked_in:
            result[pid] = (Attendance.ATTENDED, None)
        elif (
            player.vouches >= VOUCHES_NEEDED
            # One "they were not there" cancels the vouching.
            and player.disputes == 0
            and player.reliefs_used < PEER_RELIEF_LIMIT
        ):
            result[pid] = (Attendance.ATTENDED, CheckInMethod.PEER)
        else:
            result[pid] = (Attendance.NO_SHOW, None)
    return result


# The home screen's 〇月の記録 shows whether the player played in each of these weeks.
RECORD_WEEKS_SHOWN = 7


@dataclass(frozen=True)
class MonthRecord:
    """A player's month in numbers, counted from the games they attended."""

    # 1-12, Okinawa calendar.
    month: int
    this_month: int
    last_month: int
    # Weeks in a row (Monday to Sunday) with a game attended. The current week counts
    # once played in, and does not break the streak before that.
    streak_weeks: int
    # The last RECORD_WEEKS_SHOWN weeks, oldest first: played in or not.
    recent_weeks: list[bool]


def week_start(day: date) -> date:
    """The Monday of the week `day` falls in."""
    return day - timedelta(days=day.weekday())


def month_record(
    today: date, this_month: int, last_month: int, weeks_played: Collection[date]
) -> MonthRecord:
    """`weeks_played`: the Monday of every week with a game attended."""
    weeks = set(weeks_played)
    current = week_start(today)
    week = current if current in weeks else current - timedelta(weeks=1)
    streak = 0
    while week in weeks:
        streak += 1
        week -= timedelta(weeks=1)
    recent = [
        current - timedelta(weeks=RECORD_WEEKS_SHOWN - 1 - i) in weeks
        for i in range(RECORD_WEEKS_SHOWN)
    ]
    return MonthRecord(today.month, this_month, last_month, streak, recent)
