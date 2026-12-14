import { Link } from "react-router";
import { GameCard } from "../components/GameCard";
import { Loading, Screen } from "../components/layout/Screen";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useGameSearch } from "../hooks/useGameSearch";
import { useUnreadNotificationCount } from "../hooks/useNotifications";
import { useReferenceData } from "../hooks/useReferenceData";
import type { Period } from "../time";

const PERIODS: { value: Period; label: string }[] = [
  { value: "", label: "すべての日程" },
  { value: "today", label: "今日" },
  { value: "tomorrow", label: "明日" },
  { value: "weekend", label: "今週末" },
  { value: "week", label: "7日以内" },
];

/** Home: find a game by sport, area and day. */
export function GameList() {
  const { sports, areas } = useReferenceData();
  const { filters, update, games } = useGameSearch();
  const { user } = useAuth();
  const unread = useUnreadNotificationCount();

  const actions = user ? (
    <Link to="/notifications" className="icon-btn" aria-label={unread > 0 ? `お知らせ(未読${unread}件)` : "お知らせ"}>
      <Icon name="bell" />
      {unread > 0 && <span className="count-badge">{unread > 99 ? "99+" : unread}</span>}
    </Link>
  ) : (
    <Link to="/login" className="btn2 small">
      ログイン
    </Link>
  );

  return (
    <Screen
      title="試合を探す"
      actions={actions}
      footer={
        <Link to="/games/new" className="btn">
          <Icon name="plus" size={20} />
          試合を作成
        </Link>
      }
    >
      <div className="chips" role="group" aria-label="種目">
        {[{ code: "", name: "すべて" }, ...sports].map((s) => (
          <button
            key={s.code}
            className="chip"
            aria-pressed={s.code === filters.sport}
            onClick={() => update({ sport: s.code })}
          >
            {s.name}
          </button>
        ))}
      </div>

      <div className="chips">
        <select
          className="select compact"
          aria-label="エリア"
          value={filters.area}
          onChange={(e) => update({ area: e.target.value })}
        >
          <option value="">すべてのエリア</option>
          {areas.map((a) => (
            <option key={a}>{a}</option>
          ))}
        </select>
        <select
          className="select compact"
          aria-label="日程"
          value={filters.period}
          onChange={(e) => update({ period: e.target.value as Period })}
        >
          {PERIODS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </select>
        <button className="chip" aria-pressed={filters.hasSeats} onClick={() => update({ hasSeats: !filters.hasSeats })}>
          空きあり
        </button>
        {user && (
          <button className="chip" aria-pressed={filters.friends} onClick={() => update({ friends: !filters.friends })}>
            フレンドの試合
          </button>
        )}
      </div>

      {games.isPending && <Loading />}
      {games.isError && <p className="alert error">試合を読み込めませんでした。</p>}
      {games.data?.length === 0 && (
        <div className="empty">
          <p>条件に合う試合はまだありません。</p>
          <p className="muted">条件を変えるか、自分で試合を作って仲間を募集しましょう。</p>
        </div>
      )}
      {games.data?.map((g) => <GameCard key={g.id} game={g} />)}
    </Screen>
  );
}
