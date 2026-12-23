import { Pressable, StyleSheet, View } from "react-native";
import { cancelRisks, type StatusTone, type ViewerStatus } from "../../lib/gameStatus";
import { formatGameTime } from "../../lib/time";
import type { GameDetail, GameSummary } from "../../types/api";
import { Icon, type IconName } from "../../ui/Icon";
import { Card, T } from "../../ui/kit";
import { C } from "../../ui/theme";
import { seatSummary } from "../GameCard";
import { STANDING_COLORS } from "./StandingHeader";

const STATUS_ICONS: Record<StatusTone, IconName> = {
  answer: "bell",
  offer: "bell",
  joined: "check",
  pending: "hourglass",
  waitlisted: "queue",
  info: "users",
  closed: "calendar",
};

const STATUS_COLORS: Record<StatusTone, { fg: string; bg: string }> = {
  ...STANDING_COLORS,
  info: { fg: C.primaryStrong, bg: C.primarySoft },
  closed: { fg: C.text2, bg: C.elevated },
};

type Props = {
  game: GameSummary & Pick<GameDetail, "fee_note" | "min_players">;
  /** Where the viewer stands, across the top of the card. */
  status: ViewerStatus | null;
  onStatus?: () => void;
  onMap?: () => void;
  onMembers?: () => void;
  /** Added after the seats left, such as how many wait for approval. */
  seatsNote?: string;
  host: string;
  onHost?: () => void;
  onDetails?: () => void;
  detailsNote?: string;
};

/** A game on one card, short enough to read without scrolling: the viewer's status, then one fact a row. */
export function GameInfoCard({ game, status, onStatus, onMap, onMembers, seatsNote, host, onHost, onDetails, detailsNote }: Props) {
  const left = game.remaining === 0 ? "満員" : seatSummary(game).left;
  const area = game.area && game.area !== game.place_name ? game.area : undefined;
  return (
    <Card gap={0} style={s.card}>
      {status && <StatusStrip status={status} onPress={onStatus} />}
      <View style={{ paddingHorizontal: 18 }}>
        <FactRow icon="calendar" title={formatGameTime(game.starts_at, game.ends_at)} />
        <FactRow icon="pin" title={game.place_name} sub={area} onPress={onMap} end={onMap && "地図"} />
        <FactRow
          icon="users"
          title={`${game.current_count} / ${game.capacity}人`}
          sub={[left, seatsNote].filter(Boolean).join("・") || undefined}
          onPress={onMembers}
          end={onMembers && "一覧"}
        />
        <FactRow icon="yen" title={game.fee_note ?? "参加費の記載なし"} />
        {cancelRisks(game).map((r) => (
          <FactRow key={r.kind} warn icon={r.kind === "booking" ? "building" : "hourglass"} title={r.title} sub={r.sub} />
        ))}
        <FactRow icon="star" title={host} sub="ホスト" onPress={onHost} last={!onDetails} />
        {onDetails && <FactRow icon="info" title="くわしい情報" sub={detailsNote} onPress={onDetails} last />}
      </View>
    </Card>
  );
}

function StatusStrip({ status, onPress }: { status: ViewerStatus; onPress?: () => void }) {
  const { fg, bg } = STATUS_COLORS[status.tone];
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? "button" : undefined}
      style={({ pressed }) => [s.strip, { backgroundColor: bg }, pressed && { opacity: 0.75 }]}
    >
      <View style={[s.dot, { backgroundColor: fg }]}>
        <Icon name={STATUS_ICONS[status.tone]} size={16} color={C.bg} strokeWidth={2.5} />
      </View>
      <View style={{ flex: 1 }}>
        <T style={{ fontSize: 17, lineHeight: 23, fontWeight: "900", color: fg }}>{status.title}</T>
        {status.sub && (
          <T muted small>
            {status.sub}
          </T>
        )}
      </View>
      {onPress && <Icon name="chevron" size={16} color={C.muted} />}
    </Pressable>
  );
}

type RowProps = {
  icon: IconName;
  title: string;
  sub?: string;
  warn?: boolean;
  /** Words at the right end; without them a row that leads somewhere gets an arrow. */
  end?: string;
  onPress?: () => void;
  last?: boolean;
};

function FactRow({ icon, title, sub, warn, end, onPress, last }: RowProps) {
  return (
    <Pressable
      onPress={onPress}
      disabled={!onPress}
      accessibilityRole={onPress ? "button" : undefined}
      style={({ pressed }) => [s.row, last && { borderBottomWidth: 0 }, pressed && { opacity: 0.6 }]}
    >
      <Icon name={icon} size={19} color={warn ? C.warn : C.primaryStrong} />
      <View style={{ flex: 1 }}>
        <T strong style={{ fontSize: 15, lineHeight: 20, ...(warn && { color: C.warn }) }}>
          {title}
        </T>
        {sub && (
          <T muted small>
            {sub}
          </T>
        )}
      </View>
      {end ? <T style={s.end}>{end}</T> : onPress && <Icon name="chevron" size={16} color={C.faint} />}
    </Pressable>
  );
}

const s = StyleSheet.create({
  card: { padding: 0, paddingHorizontal: 0, paddingVertical: 0, overflow: "hidden", borderRadius: 22 },
  strip: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingHorizontal: 18 },
  dot: { width: 28, height: 28, borderRadius: 14, alignItems: "center", justifyContent: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: 14, minHeight: 44, paddingVertical: 7, borderBottomWidth: 1, borderBottomColor: C.lineSoft },
  end: { fontSize: 13, fontWeight: "700", color: C.primaryStrong },
});
