// Games happen in Okinawa, so times are shown and entered in Japan time (UTC+9, no DST)
// whatever the device's own time zone is.
const TZ = "Asia/Tokyo";
const OFFSET = "+09:00";

const dayFormat = new Intl.DateTimeFormat("ja-JP", { timeZone: TZ, month: "numeric", day: "numeric", weekday: "short" });
const timeFormat = new Intl.DateTimeFormat("ja-JP", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });
const isoDate = new Intl.DateTimeFormat("sv-SE", { timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit" });

/** "12/20(土) 19:00〜21:00", or "12/17(水) 23:00〜翌02:00" for a game past midnight. */
export function formatGameTime(startsAt: string, endsAt: string): string {
  return `${dayFormat.format(new Date(startsAt))} ${formatTimeRange(startsAt, endsAt)}`;
}

/** "19:00〜21:00". An end on a later day in Okinawa gets 翌 (or "2日後" beyond that). */
export function formatTimeRange(startsAt: string, endsAt: string): string {
  const days = okinawaDayNumber(new Date(endsAt)) - okinawaDayNumber(new Date(startsAt));
  const prefix = days === 1 ? "翌" : days > 1 ? `${days}日後` : "";
  return `${formatTime(startsAt)}〜${prefix}${formatTime(endsAt)}`;
}

/** Days since the epoch on the Okinawa calendar (UTC+9, no DST). */
export function okinawaDayNumber(instant: Date): number {
  return Math.floor((instant.getTime() + 9 * 3_600_000) / 86_400_000);
}

/** True when an end time typed at or before the start means the next day. */
export function endsNextDay(start: string, end: string): boolean {
  return Boolean(start && end) && end <= start;
}

/** "12/20(土)" */
export function formatDate(instant: string): string {
  return dayFormat.format(new Date(instant));
}

/** "19:15" */
export function formatTime(instant: string): string {
  return timeFormat.format(new Date(instant));
}

/** "12/19(金) 19:00" */
export function formatDayTime(instant: string): string {
  return `${dayFormat.format(new Date(instant))} ${formatTime(instant)}`;
}

/** Before this long ahead of the start, a venue left as 人数が集まり次第予約 must be booked. */
export const BOOKING_DEADLINE_BEFORE_MS = 24 * 3_600_000;

/** When a game still waiting for its venue booking is cancelled. */
export function bookingDeadline(startsAt: string): string {
  return new Date(new Date(startsAt).getTime() - BOOKING_DEADLINE_BEFORE_MS).toISOString();
}

/** When a game still short of its minimum players is cancelled (docs/schedule.md). */
export function minPlayersDeadline(startsAt: string): string {
  return new Date(new Date(startsAt).getTime() - MIN_PLAYERS_DEADLINE_BEFORE_MS).toISOString();
}

/** Before this long ahead of the start, a game must have its minimum players. */
export const MIN_PLAYERS_DEADLINE_BEFORE_MS = 24 * 3_600_000;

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

const MAX_DURATION_MS = 12 * 3_600_000;
const MAX_LEAD_TIME_MS = 90 * 86_400_000;

/**
 * Why a game cannot be posted at these times, or null when it can.
 * The same rules the API checks, so the host hears about them on the step where the
 * times are entered instead of after pressing 試合を作成.
 */
export function gameTimeProblem(date: string, start: string, end: string, now = new Date()): string | null {
  if (!date || !start || !end) return null;
  const { starts_at, ends_at } = toGameTimes(date, start, end);
  const startsAt = new Date(starts_at).getTime();
  if (startsAt <= now.getTime()) return "開始時刻がすでに過ぎています。これから始まる日時を選んでください。";
  if (startsAt > now.getTime() + MAX_LEAD_TIME_MS) return "試合は90日先までしか作成できません。";
  if (new Date(ends_at).getTime() - startsAt > MAX_DURATION_MS) {
    // An end at or before the start was read as the next day: say so, since the host
    // most likely mistyped the end and never meant a game of 20 hours.
    return endsNextDay(start, end)
      ? `終了時刻(${end})が開始時刻(${start})より前になっています。終了時刻を開始より後にしてください。日をまたぐ試合は最長12時間までです。`
      : "試合時間は最長12時間です。終了時刻を確認してください。";
  }
  return null;
}

/** A date in Okinawa `days` from today, as YYYY-MM-DD. */
export function okinawaDate(days: number): string {
  return isoDate.format(new Date(Date.now() + days * 86_400_000));
}

export type Period = "" | "3h" | "today" | "tomorrow" | "weekend" | "week";

/** Hours ahead for the periods counted from now instead of by day. */
export const PERIOD_HOURS: Partial<Record<Period, number>> = { "3h": 3 };

/** First and last day (inclusive, YYYY-MM-DD) of a period counted from today in Okinawa. */
export function periodRange(period: Period): { from?: string; to?: string } {
  switch (period) {
    case "today":
      return { from: okinawaDate(0), to: okinawaDate(0) };
    case "tomorrow":
      return { from: okinawaDate(1), to: okinawaDate(1) };
    case "week":
      return { from: okinawaDate(0), to: okinawaDate(6) };
    case "weekend": {
      // The coming Saturday and Sunday; on a Sunday, just today.
      const weekday = new Date(`${okinawaDate(0)}T00:00:00Z`).getUTCDay();
      if (weekday === 0) return { from: okinawaDate(0), to: okinawaDate(0) };
      return { from: okinawaDate(6 - weekday), to: okinawaDate(7 - weekday) };
    }
    default:
      return {};
  }
}

// Check-in opens 30 minutes before the start and closes 30 minutes after it (the API's rule).
const CHECK_IN_WINDOW_MS = 30 * 60_000;

/** When check-in opens and closes for a game starting at `startsAt`, in epoch ms. */
export function checkInWindow(startsAt: string): { opens: number; closes: number } {
  const start = new Date(startsAt).getTime();
  return { opens: start - CHECK_IN_WINDOW_MS, closes: start + CHECK_IN_WINDOW_MS };
}

/** How soon a game is: "開催中", "あと40分", "あと3時間", "今日", "明日" or "5日後". */
export function untilGame(startsAt: string, endsAt: string, now: number): string {
  const start = new Date(startsAt).getTime();
  if (now >= start) return now <= new Date(endsAt).getTime() ? "開催中" : "終了";
  const minutes = Math.ceil((start - now) / 60_000);
  if (minutes < 60) return `あと${minutes}分`;
  if (minutes < 6 * 60) return `あと${Math.floor(minutes / 60)}時間`;
  const days = okinawaDayNumber(new Date(start)) - okinawaDayNumber(new Date(now));
  return days === 0 ? "今日" : days === 1 ? "明日" : `${days}日後`;
}
