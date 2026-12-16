import { Link } from "react-router";
import { GameCard } from "../components/GameCard";
import { Loading, Screen } from "../components/layout/Screen";
import { SportFilter } from "../components/game/SportFilter";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useGameSearch } from "../hooks/useGameSearch";
import { useUnreadNotificationCount } from "../hooks/useNotifications";
import { useReferenceData } from "../hooks/useReferenceData";
import type { Period } from "../time";

const PERIODS: { value: Period; label: string }[] = [
  { value: "", label: "すべての日程" },
  { value: "3h", label: "3時間以内" },
  { value: "today", label: "今日" },
  { value: "tomorrow", label: "明日" },
  { value: "weekend", label: "今週末" },
  { value: "week", label: "7日以内" },
];

const RADII = [0, 1, 3, 5, 10, 20];

/** さがす: find a game by sport, area and day. */
export function GameList() {
  const { sports, areas } = useReferenceData();
  const { filters, update, games, locating, sortByDistance } = useGameSearch();
  const near = filters.sort === "near";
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
      title="さがす"
      actions={actions}
    >
      <SportFilter sports={sports} value={filters.sport} onSelect={(code) => update({ sport: code })} />

      <div className="chips">
        <button
          className="chip"
          aria-pressed={near}
          disabled={locating.state === "locating"}
          onClick={() => sortByDistance(!near)}
        >
          <Icon name="pin" size={16} />
          {locating.state === "locating" ? "現在地を確認中…" : "近い順"}
        </button>
        {near && (
          <select
            className="select compact"
            aria-label="距離"
            value={filters.radiusKm}
            onChange={(e) => update({ radiusKm: Number(e.target.value) })}
          >
            {RADII.map((km) => (
              <option key={km} value={km}>
                {km === 0 ? "距離指定なし" : `${km}km以内`}
              </option>
            ))}
          </select>
        )}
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

      {locating.state === "denied" && (
        <p className="alert info" role="status">
          位置情報の利用が許可されていません。近い順で探すには、ブラウザの設定でこのサイトの位置情報を「許可」にしてから、もう一度「近い順」を押してください。
        </p>
      )}
      {locating.state === "unavailable" && (
        <p className="alert info" role="status">
          現在地を取得できませんでした。電波の良い場所でもう一度お試しいただくか、エリアで絞り込んでください。
        </p>
      )}

      {games.isPending && <Loading />}
      {games.isError && <p className="alert error">試合を読み込めませんでした。</p>}
      {games.data?.length === 0 && (
        <div className="empty">
          <p>{near && filters.radiusKm > 0 ? `${filters.radiusKm}km以内に試合はまだありません。` : "条件に合う試合はまだありません。"}</p>
          <p className="muted">条件を変えるか、自分で試合を作って仲間を募集しましょう。</p>
        </div>
      )}
      {games.data?.map((g) => <GameCard key={g.id} game={g} />)}
    </Screen>
  );
}

