import { useState, type ReactNode } from "react";
import { GameDetailsSheet } from "../game/GameDetailsSheet";
import { GameHero } from "../game/GameHero";
import { GameInfoCard } from "../game/GameInfoCard";
import { AppLogo } from "../ui/AppLogo";
import { useAuth } from "../../hooks/useAuth";
import { useReferenceData } from "../../hooks/useReferenceData";
import { viewerStatus } from "../../gameStatus";
import { okinawaDate, toGameTimes } from "../../time";
import { practiceGame, practicePick, type PracticeGame } from "../../tutorial";
import type { GameLevel, GameSummary } from "../../types/api";

/** What the practice screens show of a game: the same fields as a real game page. */
export type PracticeGameInfo = GameSummary & {
  host: string;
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
    fee_note: game.feeNote ?? null,
    notes: game.notes ?? null,
    min_players: game.minPlayers ?? null,
  };
}

/**
 * An evening slot `days` from today, moved a day later while it clashes with the player's
 * own practice game: in a real game the second application would be refused, so the
 * practice does not show that.
 */
function freeSlot(days: number, start: string, end: string, own: PracticeGame | null) {
  const mine = own && toGameTimes(own.date, own.startTime, own.endTime);
  for (let d = days; ; d++) {
    const slot = toGameTimes(okinawaDate(d), start, end);
    if (!mine || !(mine.starts_at < slot.ends_at && mine.ends_at > slot.starts_at)) return slot;
  }
}

type Sport = { code: string; name: string };

type Plan = {
  title: (sport: string) => string;
  tagline: string;
  area: string;
  place: string;
  days: number;
  start: string;
  end: string;
  capacity: number;
  remaining: number;
  level: GameLevel;
  fee: string;
};

// The games differ in when, where, level and seats, so there is something to compare.
const PLANS: Plan[] = [
  {
    title: (n) => `${n}しませんか・初心者歓迎`,
    tagline: "はじめての方も気軽にどうぞ！",
    area: "那覇市",
    place: "練習用コート",
    days: 1,
    start: "19:00",
    end: "21:00",
    capacity: 10,
    remaining: 3,
    level: "ANY",
    fee: "1人500円(練習用)",
  },
  {
    title: (n) => `週末の朝${n}`,
    tagline: "朝からさわやかに汗を流そう",
    area: "北谷町",
    place: "練習用グラウンド",
    days: 3,
    start: "09:00",
    end: "11:00",
    capacity: 12,
    remaining: 7,
    level: "BEGINNER",
    fee: "無料(練習用)",
  },
  {
    title: (n) => `仕事帰りのガチ${n}`,
    tagline: "経験者どうしで本気でやりたい人向け",
    area: "宜野湾市",
    place: "練習用体育館",
    days: 2,
    start: "20:00",
    end: "22:00",
    capacity: 8,
    remaining: 1,
    level: "ADVANCED",
    fee: "1人800円(練習用)",
  },
];

/** One of the coach's games in the list the player picks from in step 2. */
function coachGame(id: number, sport: Sport, plan: Plan, own: PracticeGame | null): PracticeGameInfo {
  return {
    id,
    title: plan.title(sport.name),
    tagline: plan.tagline,
    sport,
    area: plan.area,
    place_name: plan.place,
    ...freeSlot(plan.days, plan.start, plan.end, own),
    capacity: plan.capacity,
    current_count: plan.capacity - plan.remaining,
    remaining: plan.remaining,
    status: "OPEN",
    cancel_reason: null,
    cancel_note: null,
    join_policy: "FREE",
    skill_level: plan.level,
    booking_status: "BOOKED",
    cover_url: null,
    host: "SportMateコーチ",
    fee_note: plan.fee,
    notes: "飲み物・タオル\nこれは練習用の試合です。実際には開催されません。",
    min_players: 4,
  };
}

const FALLBACK_SPORTS: Sport[] = [
  { code: "futsal", name: "フットサル" },
  { code: "basketball", name: "バスケットボール" },
  { code: "badminton", name: "バドミントン" },
];

/**
 * The coach's games the player picks from in step 2: one in each of the sports they
 * chose when signing up, topped up with common sports to make three.
 */
export function useCoachGames(): PracticeGameInfo[] {
  const { user } = useAuth();
  const { sports } = useReferenceData();
  const theirs: Sport[] = [];
  for (const s of user?.sports ?? []) {
    const known = sports.find((x) => x.code === s.sport);
    if (known) theirs.push({ code: known.code, name: known.name });
  }
  const chosen = [...theirs, ...FALLBACK_SPORTS.filter((f) => !theirs.some((t) => t.code === f.code))];
  const own = practiceGame();
  return PLANS.map((plan, i) => coachGame(i, chosen[i], plan, own));
}

/** The coach's game the player picked and joined in step 2. */
export function useCoachGame(): PracticeGameInfo {
  const games = useCoachGames();
  return games[practicePick()] ?? games[0];
}

/**
 * A practice game laid out like a real game page (GameDetailPage), with a 練習 tag on
 * its picture. `top` goes right under the picture, where the real page tells a host it
 * was posted. `mine`: the player's own game, which they host.
 */
export function PracticeGameView({ game, top, mine = false }: { game: PracticeGameInfo; top?: ReactNode; mine?: boolean }) {
  const [details, setDetails] = useState(false);
  return (
    <>
      <GameHero game={game} badge={<span className="tag practice-badge">練習</span>} />
      {top}
      <GameInfoCard
        game={game}
        status={viewerStatus(game, { me: null, isHost: mine })}
        host={game.host}
        onDetails={() => setDetails(true)}
        detailsNote="レベル・最少人数・持ち物"
      />
      {details && <GameDetailsSheet game={game} onClose={() => setDetails(false)} />}
    </>
  );
}

/** The coach's tip at the top of each practice screen. */
export function CoachNote({ children }: { children: ReactNode }) {
  return (
    <div className="coach-note" role="note">
      <AppLogo size={28} />
      <p>{children}</p>
    </div>
  );
}
