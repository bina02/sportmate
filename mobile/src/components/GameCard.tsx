import type { ReactNode } from "react";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { GAME_LEVEL_LABELS, GAME_STATUS_LABELS, JOIN_POLICY_SHORT } from "../lib/labels";
import { go } from "../lib/nav";
import { formatGameTime } from "../lib/time";
import type { GameSummary } from "../types/api";
import { Card, Row, Tag } from "../ui/kit";
import { SportCover } from "../ui/SportCover";
import { C } from "../ui/theme";

/** "850m", "2.3km", "14km". */
export function formatDistance(metres: number) {
  if (metres < 1000) return `${Math.max(10, Math.round(metres / 10) * 10)}m`;
  if (metres < 10_000) return `${(metres / 1000).toFixed(1)}km`;
  return `${Math.round(metres / 1000)}km`;
}

/** "10人中7人参加" and what is left, as shown on lists and the detail page. */
export function seatSummary(game: Pick<GameSummary, "capacity" | "current_count" | "remaining" | "status">) {
  const count = `${game.capacity}人中${game.current_count}人参加`;
  if (game.status === "CANCELLED" || game.status === "FINISHED") return { count, left: null, full: false };
  if (game.remaining === 0) return { count, left: "満員・キャンセル待ちで申込可", full: true };
  return { count, left: `残り${game.remaining}枠`, full: false };
}

export function GameTags({ game, extra }: { game: GameSummary; extra?: ReactNode }) {
  return (
    <Row wrap gap={6}>
      {extra}
      <Tag>{game.sport.name}</Tag>
      <Tag tone="gray">{JOIN_POLICY_SHORT[game.join_policy]}</Tag>
      <Tag tone="gray">{GAME_LEVEL_LABELS[game.skill_level]}</Tag>
      {game.status === "CANCELLED" || game.status === "FINISHED" ? (
        <Tag tone="danger">{GAME_STATUS_LABELS[game.status]}</Tag>
      ) : (
        <>
          {game.remaining === 0 && <Tag tone="warn">満員</Tag>}
          {game.booking_status === "PENDING" && <Tag tone="warn">会場予約前</Tag>}
        </>
      )}
    </Row>
  );
}

/** On a list only what is out of the ordinary: a call for substitutes (急募), full,
 * cancelled, needs approval, venue not booked. */
function ListTags({ game }: { game: GameSummary }) {
  if (game.urgent_seats != null) {
    return (
      <Row wrap gap={6} style={{ marginTop: 2 }}>
        <Tag tone="warn" small>
          急募・あと{game.urgent_seats}人
        </Tag>
        <Tag tone="gray" small>
          開催中・今から参加できます
        </Tag>
      </Row>
    );
  }
  const ended = game.status === "CANCELLED" || game.status === "FINISHED";
  const unbooked = !ended && game.booking_status === "PENDING";
  if (!ended && game.remaining > 0 && game.join_policy === "FREE" && !unbooked) return null;
  return (
    <Row wrap gap={6} style={{ marginTop: 2 }}>
      {ended ? <Tag tone="danger" small>{GAME_STATUS_LABELS[game.status]}</Tag> : game.remaining === 0 && <Tag tone="warn" small>満員・キャンセル待ち</Tag>}
      {!ended && game.join_policy === "APPROVAL" && (
        <Tag tone="gray" small>
          {JOIN_POLICY_SHORT[game.join_policy]}
        </Tag>
      )}
      {unbooked && (
        <Tag tone="warn" small>
          会場予約前
        </Tag>
      )}
    </Row>
  );
}

/** How full the game is, as a thin bar. */
export function SeatBar({ game }: { game: Pick<GameSummary, "capacity" | "current_count" | "remaining"> }) {
  const pct = Math.min(100, Math.round((game.current_count / Math.max(1, game.capacity)) * 100));
  return (
    <View style={s.seatBar}>
      <View style={[s.seatFill, { width: `${pct}%` }, game.remaining === 0 && { backgroundColor: C.warn }]} />
    </View>
  );
}

/** The text side of a game in a list: time, title, ひとこと and a line of facts. */
export function GameRowText({ game, children }: { game: GameSummary; children?: ReactNode }) {
  return (
    <View style={{ flex: 1, minWidth: 0, gap: 3 }}>
      <Text style={s.when}>{formatGameTime(game.starts_at, game.ends_at)}</Text>
      <Text style={s.title}>{game.title}</Text>
      {game.tagline && (
        <Text style={s.tagline} numberOfLines={1}>
          {game.tagline}
        </Text>
      )}
      <View style={s.meta}>
        {game.distance_m != null && <Text style={[s.metaText, s.distance]}>{formatDistance(game.distance_m)}</Text>}
        <Text style={[s.metaText, { flexShrink: 1 }]} numberOfLines={1}>
          {game.place_name}
        </Text>
        <Text style={s.metaText}>{GAME_LEVEL_LABELS[game.skill_level]}</Text>
        <Text style={s.metaText}>
          {game.current_count}/{game.capacity}人
        </Text>
      </View>
      {children}
    </View>
  );
}

/** A game in a list: its picture, then time, title and seats. `tags` replaces the
 * default tags; `children` adds a footer row. */
export function GameCard({ game, tags, children }: { game: GameSummary; tags?: ReactNode; children?: ReactNode }) {
  const body = (
    <View style={{ flexDirection: "row", gap: 12 }}>
      <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="thumb" />
      <GameRowText game={game}>
        {tags ?? <ListTags game={game} />}
        {!children && <View style={{ marginTop: 6 }}><SeatBar game={game} /></View>}
      </GameRowText>
    </View>
  );
  if (children) {
    return (
      <Card>
        <Pressable onPress={() => go(`/games/${game.id}`)}>{body}</Pressable>
        {children}
      </Card>
    );
  }
  return <Card onPress={() => go(`/games/${game.id}`)}>{body}</Card>;
}

/** A big picture card for the top of home. */
export function FeaturedGameCard({ game, width }: { game: GameSummary; width: number }) {
  const seats = seatSummary(game);
  return (
    <Pressable onPress={() => go(`/games/${game.id}`)} style={{ width, height: 300 }}>
      <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="card">
        <View style={s.featuredText}>
          <Row wrap gap={6}>
            <Tag tone="primary">{game.sport.name}</Tag>
            <Tag tone="photo">{GAME_LEVEL_LABELS[game.skill_level]}</Tag>
          </Row>
          <Text style={s.featuredTitle}>{game.title}</Text>
          {game.tagline && (
            <Text style={{ fontSize: 13, color: "#fff" }} numberOfLines={1}>
              {game.tagline}
            </Text>
          )}
          <Text style={{ fontSize: 12, color: "#d6dbe6" }}>
            {formatGameTime(game.starts_at, game.ends_at)}・{game.place_name}
          </Text>
          <Row between>
            <Text style={{ fontSize: 13, fontWeight: "700", color: "#fff" }}>{seats.count}</Text>
            {seats.left && <Text style={s.featuredLeft}>{seats.left}</Text>}
          </Row>
        </View>
      </SportCover>
    </Pressable>
  );
}

export const gameText = StyleSheet.create({
  when: { fontSize: 12, fontWeight: "700", color: C.primaryStrong },
  title: { fontSize: 15, lineHeight: 21, fontWeight: "700", color: C.text },
});

const s = StyleSheet.create({
  ...gameText,
  tagline: { fontSize: 13, color: C.text2 },
  meta: { flexDirection: "row", gap: 10, minWidth: 0 },
  metaText: { fontSize: 12, color: C.muted },
  distance: { color: C.primaryStrong, fontWeight: "700" },
  seatBar: { height: 5, borderRadius: 3, backgroundColor: C.line, overflow: "hidden" },
  seatFill: { height: "100%", backgroundColor: C.primary, borderRadius: 3 },
  featuredText: { position: "absolute", left: 16, right: 16, bottom: 16, gap: 6 },
  featuredTitle: { fontSize: 20, lineHeight: 26, fontWeight: "900", color: "#fff" },
  featuredLeft: { fontSize: 12, fontWeight: "800", backgroundColor: "#fff", color: "#0b0d11", paddingHorizontal: 12, paddingVertical: 6, borderRadius: 10, overflow: "hidden" },
});
