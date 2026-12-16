import { Link } from "react-router";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { useMyGames } from "../hooks/useMyGames";
import { okinawaDayNumber } from "../time";
import type { MyGame } from "../types/api";

const WEEKS_SHOWN = 7;

/** Year and month on the Okinawa calendar, as one number (2026*12 + 11 for December 2026). */
function okinawaMonth(instant: Date): number {
  const d = new Date(instant.getTime() + 9 * 3_600_000);
  return d.getUTCFullYear() * 12 + d.getUTCMonth();
}

/** Monday-based week number on the Okinawa calendar (the epoch was a Thursday). */
function okinawaWeek(instant: Date): number {
  return Math.floor((okinawaDayNumber(instant) + 3) / 7);
}

/**
 * The player's month in numbers: games played this month (against last month),
 * attendance rate, and how many weeks in a row they have played.
 * Counted from the games they attended; a week not over yet does not break the streak.
 */
export function monthStats(past: MyGame[], now = new Date()) {
  const attended = past.filter((g) => g.attendance === "ATTENDED").map((g) => new Date(g.game.starts_at));
  const month = okinawaMonth(now);
  const thisMonth = attended.filter((d) => okinawaMonth(d) === month).length;
  const lastMonth = attended.filter((d) => okinawaMonth(d) === month - 1).length;
  const weeks = new Set(attended.map(okinawaWeek));
  const current = okinawaWeek(now);
  let week = weeks.has(current) ? current : current - 1;
  let streak = 0;
  while (weeks.has(week)) {
    streak += 1;
    week -= 1;
  }
  const recent = Array.from({ length: WEEKS_SHOWN }, (_, i) => weeks.has(current - (WEEKS_SHOWN - 1 - i)));
  return { thisMonth, diff: thisMonth - lastMonth, streak, recent, monthNumber: (month % 12) + 1 };
}

/** 〇月の記録 on home: three tiles that link to the full record on マイページ. */
export function MonthRecord() {
  const { user } = useAuth();
  const { items, games } = useMyGames("past");
  const record = useUserProfile(user?.id ?? NaN).profile.data;
  if (!user || !games.isSuccess) return null;

  const stats = monthStats(items);
  const a = record?.attendance;
  const rate = a?.attendance_rate ?? null;

  return (
    <section className="stack" aria-label="今月の記録">
      <div className="section-head">
        <h2 className="section-title">{stats.monthNumber}月の記録</h2>
        <Link to="/profile" className="text-btn small">
          マイページで見る
        </Link>
      </div>
      <div className="stat-tiles">
        <div className="stat-tile">
          <span className="stat-label">参加</span>
          <span className="stat-value">
            {stats.thisMonth}
            <small>回</small>
          </span>
          <span className={stats.diff > 0 ? "stat-sub up" : "stat-sub"}>
            {stats.diff === 0 ? "先月と同じ" : `先月より ${stats.diff > 0 ? "+" : ""}${stats.diff}`}
          </span>
        </div>
        <div className="stat-tile">
          <span className="stat-label">出席率</span>
          <span className="stat-value">
            {rate === null ? "—" : Math.round(rate * 100)}
            {rate !== null && <small>%</small>}
          </span>
          <span className={a && a.no_show === 0 && rate !== null ? "stat-sub up" : "stat-sub"}>
            {rate === null ? "記録なし" : `ノーショー ${a?.no_show ?? 0}`}
          </span>
        </div>
        <div className="stat-tile">
          <span className="stat-label">連続参加</span>
          <span className="stat-value">
            {stats.streak}
            <small>週</small>
          </span>
          <span className="week-bars" aria-label={`直近${WEEKS_SHOWN}週の参加`}>
            {stats.recent.map((on, i) => (
              <i key={i} className={on ? "on" : undefined} />
            ))}
          </span>
        </div>
      </div>
    </section>
  );
}
