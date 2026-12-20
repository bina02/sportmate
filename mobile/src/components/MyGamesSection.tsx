import { useState } from "react";
import { View } from "react-native";
import { useMyGames, type MyGamesTab } from "../hooks/useMyGames";
import { ATTENDANCE_LABELS } from "../lib/labels";
import { go } from "../lib/nav";
import { formatTime } from "../lib/time";
import type { MyGame } from "../types/api";
import { Alert, Btn2, Card, Empty, Loading, Row, T, Tag, UnderlineTabs } from "../ui/kit";
import { GameCard, GameTags } from "./GameCard";
import { PushNudge } from "./PushNudge";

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

/** The player's games by tab; on マイ試合 and マイページ. */
export function MyGamesSection() {
  const [tab, setTab] = useState<MyGamesTab>("joined");
  const { games, items, offers } = useMyGames(tab);

  return (
    <>
      <UnderlineTabs options={TABS} value={tab} onChange={setTab} />

      {tab !== "past" && <PushNudge />}
      {tab !== "past" &&
        offers.map((g) => (
          <Card key={g.game.id} tone="warn" title={`空きが出ました・${formatTime(g.offer_expires_at!)}までに承諾`} onPress={() => go(`/games/${g.game.id}/offer`)}>
            <T muted>
              {g.game.title}・待ち{g.waitlist_position ?? 1}番
            </T>
          </Card>
        ))}

      {games.isPending && <Loading />}
      {games.isError && <Alert>試合を読み込めませんでした。</Alert>}
      {games.data && items.length === 0 && (
        <View style={{ alignItems: "center", gap: 12 }}>
          <Empty>{EMPTY[tab]}</Empty>
          <Btn2 title="試合を探す" onPress={() => go("/search")} />
        </View>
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
      <Row style={{ marginTop: 6 }}>
        <Btn2 small title="チェックイン" onPress={() => go(`/games/${game.id}/check-in`)} />
        <Btn2 small title="チャット" onPress={() => go(`/games/${game.id}/chat`)} />
      </Row>
    </GameCard>
  );
}

function StatusTag({ entry, past }: { entry: MyGame; past: boolean }) {
  if (past) {
    return entry.attendance ? (
      <Tag tone={entry.attendance === "ATTENDED" ? "success" : "warn"}>{ATTENDANCE_LABELS[entry.attendance]}</Tag>
    ) : (
      <Tag tone="gray">集計中</Tag>
    );
  }
  if (entry.game.status === "CANCELLED") return null;
  if (entry.is_host) return <Tag>ホスト</Tag>;
  if (entry.confirm_by) return <Tag tone="warn">回答待ち</Tag>;
  switch (entry.status) {
    case "JOINED":
      return <Tag>確定</Tag>;
    case "PENDING":
      return <Tag tone="gray">承認待ち</Tag>;
    case "WAITLISTED":
      return <Tag tone="warn">待ち{entry.waitlist_position ?? ""}番</Tag>;
    default:
      return null;
  }
}
