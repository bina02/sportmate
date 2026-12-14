import { Link } from "react-router";
import { SeatCount } from "../components/SeatCount";
import { useAuth } from "../hooks/useAuth";
import { useGameSearch } from "../hooks/useGameSearch";
import { useReferenceData } from "../hooks/useReferenceData";
import { SKILL_LEVEL_LABELS } from "../labels";
import { formatGameTime, todayInOkinawa } from "../time";

export function GameList() {
  const { sports, areas } = useReferenceData();
  const { filters, update, games } = useGameSearch();
  const { user } = useAuth();

  return (
    <>
      <nav className="chips" aria-label="種目">
        {[{ code: "", name: "すべて" }, ...sports].map((s) => (
          <button
            key={s.code}
            className={s.code === filters.sport ? "chip active" : "chip"}
            onClick={() => update({ sport: s.code })}
          >
            {s.name}
          </button>
        ))}
      </nav>

      <div className="filters">
        <select aria-label="エリア" value={filters.area} onChange={(e) => update({ area: e.target.value })}>
          <option value="">すべてのエリア</option>
          {areas.map((a) => (
            <option key={a}>{a}</option>
          ))}
        </select>
        <input
          type="date"
          aria-label="日付"
          min={todayInOkinawa()}
          value={filters.date}
          onChange={(e) => update({ date: e.target.value })}
        />
        <label className="check">
          <input type="checkbox" checked={filters.hasSeats} onChange={(e) => update({ hasSeats: e.target.checked })} />
          空きあり
        </label>
        {user && (
          <label className="check">
            <input type="checkbox" checked={filters.friends} onChange={(e) => update({ friends: e.target.checked })} />
            フレンドの試合
          </label>
        )}
      </div>

      <h2>試合一覧 {games.data ? `(${games.data.length})` : ""}</h2>
      {games.isPending && <p>読み込み中…</p>}
      {games.isError && <p>試合を読み込めませんでした。</p>}
      {games.data?.length === 0 && (
        <p className="muted">
          条件に合う試合はまだありません。<Link to="/games/new">試合を作る</Link>
        </p>
      )}
      <ul className="games">
        {games.data?.map((g) => (
          <li key={g.id}>
            <Link to={`/games/${g.id}`}>
              <div>
                <strong>{g.title}</strong>
                <span>
                  {formatGameTime(g.starts_at, g.ends_at)} · {g.place_name}
                </span>
                <span>
                  {g.sport.name} · {g.area ?? "エリア未設定"} · {SKILL_LEVEL_LABELS[g.skill_level]}
                  {g.join_policy === "APPROVAL" && " · 承認制"}
                </span>
              </div>
              <SeatCount game={g} />
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
