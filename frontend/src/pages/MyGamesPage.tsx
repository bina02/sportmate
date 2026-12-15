import { useState } from "react";
import { Link } from "react-router";
import { GameCard, GameTags } from "../components/GameCard";
import { PushNudge } from "../components/PushNudge";
import { Loading, Screen } from "../components/layout/Screen";
import { useMyGames, type MyGamesTab } from "../hooks/useMyGames";
import { ATTENDANCE_LABELS } from "../labels";
import { formatTime } from "../time";
import type { MyGame } from "../types/api";

const TABS: { value: MyGamesTab; label: string }[] = [
  { value: "joined", label: "参加予定" },
  { value: "waiting", label: "待ち" },
  { value: "hosting", label: "ホスト" },
  { value: "past", label: "履歴" },
];

const EMPTY: Record<MyGamesTab, string> = {
  joined: "参加が確定した試合はまだありません。",
  waiting: "キャンセル待ち・承認待ちの試合はありません。",
  hosting: "ホストしている試合はありません。",
  past: "参加した試合の記録はまだありません。",
};

export function MyGamesPage() {
  return (
    <Screen title="マイ試合" back="/profile">
      <MyGamesSection />
    </Screen>
  );
}

/** The player's games by tab; also shown on マイページ. */
export function MyGamesSection() {
  const [tab, setTab] = useState<MyGamesTab>("joined");
  const { games, items, offers } = useMyGames(tab);

  return (
    <>
      <div className="underline-tabs" role="group" aria-label="表示する試合">
        {TABS.map((t) => (
          <button key={t.value} aria-pressed={tab === t.value} onClick={() => setTab(t.value)}>
            {t.label}
          </button>
        ))}
      </div>

      {tab !== "past" && <PushNudge />}
      {tab !== "past" &&
        offers.map((g) => (
          <Link key={g.game.id} to={`/games/${g.game.id}/offer`} className="card warn">
            <div className="card-title">空きが出ました・{formatTime(g.offer_expires_at!)}までに承諾</div>
            <div className="muted">
              {g.game.title}・待ち{g.waitlist_position ?? 1}番
            </div>
          </Link>
        ))}

      {games.isPending && <Loading />}
      {games.isError && <p className="alert error">試合を読み込めませんでした。</p>}
      {games.data && items.length === 0 && (
        <div className="empty">
          <p>{EMPTY[tab]}</p>
          <Link to="/search" className="btn2">
            試合を探す
          </Link>
        </div>
      )}
      {items.map((g) => (
        <MyGameCard key={g.game.id} entry={g} past={tab === "past"} />
      ))}
    </>
  );
}

function MyGameCard({ entry, past }: { entry: MyGame; past: boolean }) {
  const { game } = entry;
  const live = game.status === "OPEN" || game.status === "CONFIRMED";
  const tags = <GameTags game={game} extra={<StatusTag entry={entry} past={past} />} />;
  if (past || !live || entry.status !== "JOINED" || entry.confirm_by) return <GameCard game={game} tags={tags} />;
  return (
    <GameCard game={game} tags={tags}>
      <div className="row">
        <Link to={`/games/${game.id}/check-in`} className="btn2 small">
          チェックイン
        </Link>
        <Link to={`/games/${game.id}/chat`} className="btn2 small">
          チャット
        </Link>
      </div>
    </GameCard>
  );
}

function StatusTag({ entry, past }: { entry: MyGame; past: boolean }) {
  if (past) {
    return entry.attendance ? (
      <span className={entry.attendance === "ATTENDED" ? "tag success" : "tag warn"}>{ATTENDANCE_LABELS[entry.attendance]}</span>
    ) : (
      <span className="tag gray">集計中</span>
    );
  }
  if (entry.game.status === "CANCELLED") return null;
  if (entry.is_host) return <span className="tag">ホスト</span>;
  if (entry.confirm_by) return <span className="tag warn">回答待ち</span>;
  switch (entry.status) {
    case "JOINED":
      return <span className="tag">確定</span>;
    case "PENDING":
      return <span className="tag gray">承認待ち</span>;
    case "WAITLISTED":
      return <span className="tag warn">待ち{entry.waitlist_position ?? ""}番</span>;
    default:
      return null;
  }
}
