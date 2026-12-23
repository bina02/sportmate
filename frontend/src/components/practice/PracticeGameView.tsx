import { useState, type ReactNode } from "react";
import { GameDetailsSheet } from "../game/GameDetailsSheet";
import { GameHero } from "../game/GameHero";
import { GameInfoCard } from "../game/GameInfoCard";
import { AppLogo } from "../ui/AppLogo";
import { useAuth } from "../../hooks/useAuth";
import { useReferenceData } from "../../hooks/useReferenceData";
import { viewerStatus } from "../../gameStatus";
import { okinawaDate, toGameTimes } from "../../time";
import { practiceGame, type PracticeGame } from "../../tutorial";
import type { GameSummary } from "../../types/api";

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
