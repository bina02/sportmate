// Games happen in Okinawa, so times are shown and entered in Japan time (UTC+9, no DST)
// whatever the device's own time zone is.
const TZ = "Asia/Tokyo";
const OFFSET = "+09:00";

const dayFormat = new Intl.DateTimeFormat("ja-JP", { timeZone: TZ, month: "numeric", day: "numeric", weekday: "short" });
const timeFormat = new Intl.DateTimeFormat("ja-JP", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });
const isoDate = new Intl.DateTimeFormat("sv-SE", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });

/** "12/20(土) 19:00〜21:00" */
export function formatGameTime(startsAt: string, endsAt: string): string {
  const start = new Date(startsAt);
  return `${dayFormat.format(start)} ${timeFormat.format(start)}〜${timeFormat.format(new Date(endsAt))}`;
}

/** "19:15" */
export function formatTime(instant: string): string {
  return timeFormat.format(new Date(instant));
}

/** Today's date in Okinawa as YYYY-MM-DD, for date inputs. */
export function todayInOkinawa(): string {
  return isoDate.format(new Date());
}

/**
 * Start and end instants from a date and two "HH:MM" times entered in Japan time.
 * An end time at or before the start time means the game runs past midnight.
 */
export function toGameTimes(date: string, start: string, end: string): { starts_at: string; ends_at: string } {
  const startsAt = new Date(`${date}T${start}:00${OFFSET}`);
  const endsAt = new Date(`${date}T${end}:00${OFFSET}`);
  if (endsAt <= startsAt) endsAt.setUTCDate(endsAt.getUTCDate() + 1);
  return { starts_at: startsAt.toISOString(), ends_at: endsAt.toISOString() };
}
