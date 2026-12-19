import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { getMonthRecord } from "../api/participations";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { myGamesKey } from "../hooks/useMyGames";

const WEEKS_SHOWN = 7;

/** 〇月の記録 on home: three tiles that link to the full record on マイページ. */
export function MonthRecord() {
  const { user } = useAuth();
  // Under the my-games key, so a change to the player's games refreshes it too.
  const month = useQuery({
    queryKey: [...myGamesKey, "record", user?.id ?? null],
    queryFn: getMonthRecord,
    enabled: !!user,
  });
  const record = useUserProfile(user?.id ?? NaN).profile.data;
  if (!user || !month.data) return null;

  const m = month.data;
  const stats = { thisMonth: m.this_month, diff: m.this_month - m.last_month, streak: m.streak_weeks, recent: m.recent_weeks, monthNumber: m.month };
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
            {rate === null || !a ? "記録なし" : `${a.attended + a.no_show + a.late_cancel + a.left_early}試合中${a.attended}回`}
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
