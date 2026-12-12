import { SPORTS, useVenueSearch } from "../hooks/useVenueSearch";

export function VenueList() {
  const { sport, setSport, health, venues } = useVenueSearch();

  return (
    <main className="page">
      <header className="header">
        <h1>スポーツメイト</h1>
        <span className={`status ${health.data?.status === "ok" ? "ok" : "ng"}`}>
          {health.isPending ? "接続中…" : health.data?.status === "ok" ? "サーバー接続OK" : "サーバー未接続"}
        </span>
      </header>

      <nav className="chips" aria-label="種目">
        {SPORTS.map((s) => (
          <button key={s.code} className={s.code === sport ? "chip active" : "chip"} onClick={() => setSport(s.code)}>
            {s.label}
          </button>
        ))}
      </nav>

      <h2>施設一覧 {venues.data ? `(${venues.data.length})` : ""}</h2>
      {venues.isPending && <p>読み込み中…</p>}
      {venues.isError && <p>施設を読み込めませんでした。</p>}
      <ul className="venues">
        {venues.data?.map((v) => (
          <li key={v.id}>
            <strong>{v.name}</strong>
            <span>
              {v.area ?? "所在地未確認"} · {v.venue_type}
            </span>
          </li>
        ))}
      </ul>
    </main>
  );
}
