import { useQuery } from "@tanstack/react-query";
import { useNow } from "../hooks/useNow";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { getMonthRecord } from "../api/participations";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { myGamesKey, useMyGames } from "../hooks/useMyGames";
import { go } from "../lib/nav";
import { checkInWindow, formatTime, untilGame } from "../lib/time";
import type { MyGame } from "../types/api";
import { Icon, type IconName } from "../ui/Icon";
import { Btn2, Button, Row, T, Tag, TextBtn } from "../ui/kit";
import { SportCover } from "../ui/SportCover";
import { C, R } from "../ui/theme";
import { GameRowText } from "./GameCard";

/** A section heading with an optional link on the right (.section-head). */
export function SectionHead({ title, count, link, onLink }: { title: string; count?: number; link?: string; onLink?: () => void }) {
  return (
    <View style={{ flexDirection: "row", alignItems: "baseline", justifyContent: "space-between" }}>
      <Row gap={6}>
        <T style={{ fontSize: 19, fontWeight: "900" }}>{title}</T>
        {count !== undefined && (
          <View style={s.countPill}>
            <Text style={{ color: "#fff", fontSize: 11, fontWeight: "800" }}>{count}</Text>
          </View>
        )}
      </Row>
      {link && <TextBtn small title={link} onPress={onLink} />}
    </View>
  );
}

export { useNow };

/**
 * The top of home for a player with a game coming up: the soonest game they are in
 * (as a player or the host), with check-in right there once it opens.
 */
export function NextGameCard() {
  const { items } = useMyGames("joined");
  const now = useNow();
  // Seated players only: a friend who was brought along has not said yes yet.
  // A game they left partway through is over for them.
  const next = items.find((g) => !g.confirm_by && !g.left_early && new Date(g.game.ends_at).getTime() >= now);
  if (!next) return null;

  const { game } = next;
  const { opens, closes } = checkInWindow(game.starts_at);
  const live = now >= new Date(game.starts_at).getTime();

  return (
    <View style={s.nextGame} accessibilityLabel="次の試合">
      <Row between>
        <Text style={s.nextLabel}>次の試合</Text>
        <Text style={[s.until, live && { backgroundColor: C.successSoft, color: C.success }]}>{untilGame(game.starts_at, game.ends_at, now)}</Text>
      </Row>
      <Pressable onPress={() => go(`/games/${game.id}`)} style={{ flexDirection: "row", gap: 12 }}>
        <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="thumb" />
        <GameRowText game={{ ...game, tagline: null, distance_m: null }}>
          {/* The sport by name: the photo alone can mislead, and the place may be named after another sport. */}
          <Row gap={6} style={{ marginTop: 2 }}>
            <Tag small>{game.sport.name}</Tag>
            {next.is_host && <Tag small>ホスト</Tag>}
          </Row>
        </GameRowText>
      </Pressable>
      <CheckInRow mine={next} now={now} opens={opens} closes={closes} />
    </View>
  );
}

/** Where check-in stands: a button while it is open, otherwise when it opens or that it is done. */
function CheckInRow({ mine, now, opens, closes }: { mine: MyGame; now: number; opens: number; closes: number }) {
  const to = `/games/${mine.game.id}/check-in`;
  if (mine.checked_in) {
    return (
      <Row between style={s.foot}>
        <Tag tone="success">✓ チェックイン済み</Tag>
        {now <= closes && <Btn2 small icon="qr" title="コードを見せる" onPress={() => go(to)} />}
      </Row>
    );
  }
  if (now >= opens && now <= closes) {
    return (
      <Button
        icon="location"
        title={`チェックイン  ${formatTime(new Date(closes).toISOString())}まで`}
        onPress={() => go(to)}
        style={{ height: 48, shadowColor: C.primary, shadowOpacity: 0.35, shadowRadius: 11, shadowOffset: { width: 0, height: 8 } }}
      />
    );
  }
  if (now < opens) {
    return (
      <Row between style={s.foot}>
        <T muted small style={{ flex: 1 }}>
          チェックインは{formatTime(new Date(opens).toISOString())}から会場で
        </T>
        <Btn2 small icon="chat" title="チャット" onPress={() => go(`/games/${mine.game.id}/chat`)} />
      </Row>
    );
  }
  return null;
}

type Todo = { key: string; to: string; icon: IconName; tone: "warn" | "blue" | "green"; title: string; sub: string; action: string };
const TODO_TONES = { warn: [C.warnSoft, C.warn], blue: [C.primarySoft, C.primaryStrong], green: [C.successSoft, C.success] } as const;

/**
 * やること: what the player has to act on now, soonest deadline first — a freed seat held
 * for them, a friend's invitation to answer, join requests to approve as host.
 */
export function HomeTodos() {
  const { games, offers } = useMyGames("joined");
  const upcoming = games.data ?? [];
  const approving = upcoming.filter((g) => g.is_host && g.pending_count > 0);

  const todos: Todo[] = [
    ...offers.map((g) => ({
      key: `offer-${g.game.id}`,
      to: `/games/${g.game.id}/offer`,
      icon: "star" as const,
      tone: "warn" as const,
      title: "空きが出ました",
      sub: `${formatTime(g.offer_expires_at!)}までに承諾・${g.game.title}`,
      action: "承諾",
    })),
    ...upcoming
      .filter((g) => g.confirm_by)
      .map((g) => ({
        key: `invite-${g.game.id}`,
        to: `/games/${g.game.id}`,
        icon: "users" as const,
        tone: "blue" as const,
        title: "試合に誘われています",
        sub: `${formatTime(g.confirm_by!)}までに回答・${g.game.title}`,
        action: "回答",
      })),
    ...approving.map((g) => ({
      key: `requests-${g.game.id}`,
      to: `/games/${g.game.id}`,
      icon: "check" as const,
      tone: "green" as const,
      title: `参加申請 ${g.pending_count}件が承認待ち`,
      sub: `${g.game.title}(あなたがホスト)`,
      action: "確認",
    })),
  ];
  if (todos.length === 0) return null;

  return (
    <View style={{ gap: 8 }}>
      <SectionHead title="やること" count={todos.length} />
      <View style={s.todoList}>
        {todos.map((t, i) => (
          <Pressable key={t.key} onPress={() => go(t.to)} style={[s.todoRow, i > 0 && { borderTopWidth: 1, borderTopColor: C.lineSoft }]}>
            <View style={[s.todoIcon, { backgroundColor: TODO_TONES[t.tone][0] }]}>
              <Icon name={t.icon} size={18} color={TODO_TONES[t.tone][1]} />
            </View>
            <View style={{ flex: 1, minWidth: 0 }}>
              <T style={{ fontSize: 14, fontWeight: "700" }}>{t.title}</T>
              <T muted small numberOfLines={1}>
                {t.sub}
              </T>
            </View>
            <Text style={s.todoAction}>{t.action}</Text>
          </Pressable>
        ))}
      </View>
    </View>
  );
}

const WEEKS_SHOWN = 7;

/** 〇月の記録 on home: three tiles that link to the full record on マイページ. */
export function MonthRecord() {
  const { user } = useAuth();
  // Under the my-games key, so a change to the player's games refreshes it too.
  const month = useQuery({ queryKey: [...myGamesKey, "record", user?.id ?? null], queryFn: getMonthRecord, enabled: !!user });
  const record = useUserProfile(user?.id ?? NaN).profile.data;
  if (!user || !month.data) return null;

  const m = month.data;
  const diff = m.this_month - m.last_month;
  const a = record?.attendance;
  const rate = a?.attendance_rate ?? null;

  return (
    <View style={{ gap: 8 }} accessibilityLabel="今月の記録">
      <SectionHead title={`${m.month}月の記録`} link="マイページで見る" onLink={() => go("/profile")} />
      <View style={{ flexDirection: "row", gap: 10 }}>
        <StatTile label="参加" value={m.this_month} unit="回" sub={diff === 0 ? "先月と同じ" : `先月より ${diff > 0 ? "+" : ""}${diff}`} up={diff > 0} />
        <StatTile
          label="出席率"
          value={rate === null ? "—" : Math.round(rate * 100)}
          unit={rate === null ? undefined : "%"}
          sub={rate === null || !a ? "記録なし" : `${a.attended + a.no_show + a.late_cancel + a.left_early}試合中${a.attended}回`}
          up={!!a && a.no_show === 0 && rate !== null}
        />
        <StatTile label="連続参加" value={m.streak_weeks} unit="週">
          <View style={{ flexDirection: "row", gap: 3, marginTop: 6 }} accessibilityLabel={`直近${WEEKS_SHOWN}週の参加`}>
            {m.recent_weeks.map((on, i) => (
              <View key={i} style={{ flex: 1, height: 6, borderRadius: 3, backgroundColor: on ? C.warnStrong : C.line }} />
            ))}
          </View>
        </StatTile>
      </View>
    </View>
  );
}

function StatTile({ label, value, unit, sub, up, children }: { label: string; value: string | number; unit?: string; sub?: string; up?: boolean; children?: React.ReactNode }) {
  return (
    <View style={s.tile}>
      <Text style={{ fontSize: 11, color: C.muted }}>{label}</Text>
      <Text style={{ fontSize: 26, fontWeight: "900", color: C.text }}>
        {value}
        {unit && <Text style={{ fontSize: 12, fontWeight: "600", color: C.muted }}> {unit}</Text>}
      </Text>
      {sub && (
        <Text style={{ fontSize: 11, color: up ? C.success : C.muted }} numberOfLines={1}>
          {sub}
        </Text>
      )}
      {children}
    </View>
  );
}

const s = StyleSheet.create({
  countPill: { minWidth: 20, height: 20, paddingHorizontal: 6, borderRadius: 10, backgroundColor: C.danger, alignItems: "center", justifyContent: "center" },
  nextGame: { gap: 12, borderWidth: 1, borderColor: C.primarySoft, backgroundColor: "#141d36", borderRadius: R.card, padding: 14 },
  nextLabel: { fontSize: 12, fontWeight: "800", color: C.primaryStrong, letterSpacing: 0.5 },
  until: { fontSize: 12, fontWeight: "800", color: C.text2, backgroundColor: C.elevated, paddingHorizontal: 10, paddingVertical: 3, borderRadius: 999, overflow: "hidden" },
  foot: { paddingTop: 10, borderTopWidth: 1, borderTopColor: C.lineSoft },
  todoList: { borderWidth: 1, borderColor: C.lineSoft, backgroundColor: C.surface, borderRadius: R.card, overflow: "hidden" },
  todoRow: { flexDirection: "row", alignItems: "center", gap: 12, paddingVertical: 12, paddingHorizontal: 14 },
  todoIcon: { width: 36, height: 36, borderRadius: 11, alignItems: "center", justifyContent: "center" },
  todoAction: { fontSize: 12, fontWeight: "800", color: C.bg, backgroundColor: C.text, borderRadius: 10, paddingHorizontal: 11, paddingVertical: 7, overflow: "hidden" },
  tile: { flex: 1, minWidth: 0, borderWidth: 1, borderColor: C.lineSoft, backgroundColor: C.surface, borderRadius: R.card, padding: 12, gap: 2 },
});
