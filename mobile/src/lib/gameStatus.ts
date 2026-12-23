import { PARTICIPATION_STATUS_LABELS } from "./labels";
import { standingOf, type StandingKind } from "./myStanding";
import { bookingDeadline, formatDayTime, formatTime, minPlayersDeadline } from "./time";
import type { GameDetail, Participation } from "../types/api";

/** What the game page's card needs of a game; the tutorial's practice games have only this. */
export type StatusGame = Pick<
  GameDetail,
  "status" | "starts_at" | "ends_at" | "join_policy" | "booking_status" | "min_players" | "current_count" | "remaining"
>;

/** "info": something to know, not a state of the viewer's own. "closed": nothing can be done any more. */
export type StatusTone = StandingKind | "info" | "closed";
export type ViewerStatus = { tone: StatusTone; title: string; sub?: string };

type Viewer = {
  me: Participation | null;
  isHost: boolean;
  /** Free seats are kept for the first group on the waitlist. */
  lineGoesFirst?: boolean;
  /** Applications waiting for the host's answer. */
  pendingCount?: number;
};

const upcoming = (game: StatusGame, now: number) =>
  (game.status === "OPEN" || game.status === "CONFIRMED") && new Date(game.starts_at).getTime() > now;

/** The top of the card: where the viewer stands, or what applying would mean. Null for a cancelled game. */
export function viewerStatus(game: StatusGame, viewer: Viewer, now = Date.now()): ViewerStatus | null {
  const { me, isHost, lineGoesFirst = false, pendingCount = 0 } = viewer;
  if (game.status === "CANCELLED") return null;
  if (isHost) {
    return { tone: "info", title: "あなたがホストです", sub: pendingCount > 0 ? `参加申し込みが${pendingCount}件届いています` : undefined };
  }
  const open = upcoming(game, now);
  if (me) {
    const standing = standingOf(me);
    if (!standing) return { tone: "closed", title: PARTICIPATION_STATUS_LABELS[me.status] };
    return { tone: standing.kind, title: standing.label, sub: standingNote(standing.kind, me, open) };
  }
  if (!open) {
    const over = game.status === "FINISHED" || new Date(game.ends_at).getTime() <= now;
    return { tone: "closed", title: over ? "試合は終了しました" : "試合が始まっています", sub: over ? undefined : "申し込みは締め切りました" };
  }
  if (game.remaining === 0 || lineGoesFirst) {
    return {
      tone: "info",
      title: game.remaining === 0 ? "定員に達しました" : "キャンセル待ちの方を案内中です",
      sub: "登録すると、空きが出たとき順番にお知らせします",
    };
  }
  return {
    tone: "info",
    title: `残り${game.remaining}枠`,
    sub: game.join_policy === "APPROVAL" ? "申し込み後、ホストが承認すると参加確定です" : "申し込むと参加確定です",
  };
}

function standingNote(kind: StandingKind, me: Participation, open: boolean): string {
  if (kind === "joined") {
    if (me.requested_guest_count != null) return `同行者を+${me.requested_guest_count}人に増やす申請中です`;
    return me.guest_count > 0 ? `あなた＋同行者${me.guest_count}人` : "あなたの席が確保されています";
  }
  if (!open) return "受付は終了しました";
  switch (kind) {
    case "answer":
      return `${formatTime(me.confirm_by!)}までに回答してください`;
    case "offer":
      return `${formatTime(me.offer_expires_at!)}までに承諾してください`;
    case "pending":
      return "ホストが承認すると確定します";
    case "waitlisted":
      return "空きが出ると順番にお知らせします";
  }
}

/** What could still call the game off, and by when: too few players, or no venue booked. */
export function cancelRisks(game: StatusGame, now = Date.now()): { kind: "players" | "booking"; title: string; sub: string }[] {
  if (!upcoming(game, now)) return [];
  const risks: ReturnType<typeof cancelRisks> = [];
  const short = game.status === "OPEN" && game.min_players != null ? game.min_players - game.current_count : 0;
  if (short > 0) {
    risks.push({
      kind: "players",
      title: `最少人数まであと${short}人`,
      sub: `${formatDayTime(minPlayersDeadline(game.starts_at))}までに集まらないと中止`,
    });
  }
  if (game.booking_status === "PENDING") {
    risks.push({ kind: "booking", title: "会場予約待ち", sub: `${formatDayTime(bookingDeadline(game.starts_at))}までに未予約なら中止` });
  }
  return risks;
}
