"""Local time for the service area.

Okinawa has no daylight saving time, so a fixed UTC+9 offset is exact and needs no
tz database in the container. Timestamps are stored in UTC; calendar dates in filters
("games on 12/20") are Okinawa dates.
"""

from datetime import date, datetime, time, timedelta, timezone

OKINAWA_TZ = timezone(timedelta(hours=9), "JST")
# The same offset by name, for PostgreSQL's timezone().
OKINAWA_TZ_NAME = "Asia/Tokyo"


def start_of_day(day: date) -> datetime:
    """The first instant of `day` in Okinawa, as an aware datetime."""
    return datetime.combine(day, time.min, OKINAWA_TZ)
