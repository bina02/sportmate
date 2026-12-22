import type { ReactNode } from "react";
import { StyleSheet, Text, View } from "react-native";
import { useAuth } from "../../hooks/useAuth";
import { useReferenceData } from "../../hooks/useReferenceData";
import { gameProgress } from "../../lib/gameProgress";
import { BOOKING_STATUS_LABELS, GAME_LEVEL_LABELS, JOIN_POLICY_LABELS } from "../../lib/labels";
import { formatDate, formatTimeRange, okinawaDate, toGameTimes } from "../../lib/time";
import { practiceGame, type PracticeGame } from "../../lib/tutorial";
import type { GameSummary } from "../../types/api";
import { Icon } from "../../ui/Icon";
import { Avatar, Card, Facts, T, Tag } from "../../ui/kit";
import { AppLogo } from "../../ui/marks";
import { SportCover } from "../../ui/SportCover";
import { C, PAD } from "../../ui/theme";
import { GameTags, SeatBar, seatSummary } from "../GameCard";
import { GameProgress } from "../game/GameProgress";
import { InfoRow } from "../game/GameTabs";

/** What the practice screens show of a game: the same fields as a real game page. */
export type PracticeGameInfo = GameSummary & {
  host: string;
  /** The coach's game shows the app's logo for its host. */
  hostIsCoach: boolean;
  fee_note: string | null;
  notes: string | null;
  min_players: number | null;
};

/** The game the player posted in step 1, as its page shows it: only the host is in. */
export function ownGame(game: PracticeGame, nickname: string): PracticeGameInfo {
  const times = toGameTimes(game.date, game.startTime, game.endTime);
  return {
    id: 0,
    title: game.title,
    tagline: game.tagline ?? null,
    sport: game.sport,
    area: game.area,
    place_name: game.place,
    ...times,
    capacity: game.capacity,
    current_count: 1,
    remaining: game.capacity - 1,
    status: "OPEN",
    cancel_reason: null,
    cancel_note: null,
    join_policy: game.joinPolicy,
    skill_level: game.skillLevel,
    booking_status: "BOOKED",
    cover_url: null,
    host: nickname,
    hostIsCoach: false,
    fee_note: game.feeNote ?? null,
    notes: game.notes ?? null,
    min_players: game.minPlayers ?? null,
  };
}

/**
 * When the coach's game is: tomorrow evening, or the evening after when the player's own
 * practice game is at that time. In a real game the two would clash and the second
 * application would be refused, so the practice does not show that.
 */
function coachGameTimes(own: PracticeGame | null): { starts_at: string; ends_at: string } {
  const slot = (days: number) => toGameTimes(okinawaDate(days), "19:00", "21:00");
  const tomorrow = slot(1);
  if (!own) return tomorrow;
  const mine = toGameTimes(own.date, own.startTime, own.endTime);
  const overlaps = mine.starts_at < tomorrow.ends_at && mine.ends_at > tomorrow.starts_at;
  return overlaps ? slot(2) : tomorrow;
}

/** The coach's game the player joins in step 2: an evening soon, three seats left. */
export function coachGame(sport: { code: string; name: string }, own: PracticeGame | null = null): PracticeGameInfo {
  return {
    id: 0,
    title: `${sport.name}しませんか・初心者歓迎`,
    tagline: "はじめての方も気軽にどうぞ！",
    sport,
    area: "那覇市",
    place_name: "練習用コート",
    ...coachGameTimes(own),
    capacity: 10,
    current_count: 7,
    remaining: 3,
    status: "OPEN",
    cancel_reason: null,
    cancel_note: null,
    join_policy: "FREE",
    skill_level: "ANY",
    booking_status: "BOOKED",
    cover_url: null,
    host: "SportMateコーチ",
    hostIsCoach: true,
    fee_note: "1人500円(練習用)",
    notes: "飲み物・タオル\nこれは練習用の試合です。実際には開催されません。",
    min_players: 4,
  };
}

const FALLBACK_SPORT = { code: "futsal", name: "フットサル" };

/** The coach's game, in the first sport the player picked when signing up. */
export function useCoachGame(): PracticeGameInfo {
  const { user } = useAuth();
  const { sports } = useReferenceData();
  const code = user?.sports[0]?.sport;
  const sport = sports.find((s) => s.code === code);
  return coachGame(sport ? { code: sport.code, name: sport.name } : FALLBACK_SPORT, practiceGame());
}

/**
 * A practice game laid out like a real game page (app/games/[id]), with a 練習 tag on
 * its picture. `top` goes right under the picture, where the real page tells a host it
 * was posted. `seated`: the player has a seat (their own game, or the coach's once joined).
 */
export function PracticeGameView({ game, top, seated = false }: { game: PracticeGameInfo; top?: ReactNode; seated?: boolean }) {
  const seats = seatSummary(game);
  const progress = gameProgress(game, seated);
  return (
    <>
      <SportCover sport={game.sport} variant="hero" style={{ marginHorizontal: -PAD, marginTop: -16 }}>
        <View style={s.heroText}>
          <GameTags game={game} extra={<Tag tone="practice">練習</Tag>} />
          <Text style={s.heroTitle}>{game.title}</Text>
          {game.tagline && <Text style={{ fontSize: 14, lineHeight: 21, color: "#fff" }}>{game.tagline}</Text>}
        </View>
      </SportCover>

      {top}

      <View style={{ flexDirection: "row", gap: 8 }}>
        <Card gap={2} style={s.chip}>
          <Icon name="calendar" size={16} color={C.primaryStrong} />
          <T strong style={{ marginTop: 4 }}>{formatDate(game.starts_at)}</T>
          <T muted small>{formatTimeRange(game.starts_at, game.ends_at)}</T>
        </Card>
        <Card gap={2} style={s.chip}>
          <Icon name="pin" size={16} color={C.primaryStrong} />
          <T strong numberOfLines={1} style={{ marginTop: 4 }}>{game.area ?? game.place_name}</T>
          <T muted small numberOfLines={1}>{game.place_name}</T>
        </Card>
        <Card gap={2} style={s.chip}>
          <Icon name="users" size={16} color={C.primaryStrong} />
          <T strong style={{ marginTop: 4 }}>
            {game.current_count} / {game.capacity}人
          </T>
          {seats.left ? <T small style={{ color: seats.full ? C.warn : C.muted }}>{seats.left}</T> : <SeatBar game={game} />}
        </Card>
      </View>

      {progress && <GameProgress progress={progress} />}

      <Card style={s.rowCard}>
        {game.hostIsCoach ? <AppLogo size={40} /> : <Avatar person={{ nickname: game.host, avatar_url: null }} />}
        <View style={{ flex: 1, gap: 2 }}>
          <T strong>
            {game.host} <T muted small>ホスト</T>
          </T>
          <T muted small>出席率とノーショー記録はプロフィールで確認できます</T>
        </View>
      </Card>

      <Card gap={0} style={{ paddingVertical: 4 }}>
        <InfoRow icon="pin" title={game.place_name} sub={game.area ?? undefined} />
        <InfoRow icon="yen" title={game.fee_note ?? "参加費の記載なし"} />
        <InfoRow icon="star" title={GAME_LEVEL_LABELS[game.skill_level]} />
        <InfoRow icon="users" title={JOIN_POLICY_LABELS[game.join_policy]} last />
      </Card>

      <Card>
        <Facts
          rows={[
            game.min_players ? ["最少人数", `${game.min_players}人(24時間前に判定)`] : null,
            ["会場予約", BOOKING_STATUS_LABELS[game.booking_status]],
          ]}
        />
      </Card>

      {game.notes && (
        <Card title="持ち物・ルール">
          <T>{game.notes}</T>
        </Card>
      )}
    </>
  );
}

const s = StyleSheet.create({
  chip: { flex: 1, minWidth: 0, paddingVertical: 11, paddingHorizontal: 10 },
  rowCard: { flexDirection: "row", alignItems: "center", gap: 12 },
  heroText: { position: "absolute", left: PAD, right: PAD, bottom: 14, gap: 8 },
  heroTitle: { fontSize: 25, lineHeight: 33, fontWeight: "900", color: "#fff" },
});
