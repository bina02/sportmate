import { bookingDeadline, formatDayTime } from "./time";
import type { GameDetail } from "../types/api";

export type StepState = "done" | "now" | "todo";
export type Progress = {
  steps: { label: string; state: StepState }[];
  /** 1-based number of the step that is up now. */
  current: number;
  tone: "warn" | "ok" | "info";
  title: string;
  sub: string;
};

const LABELS = ["募集", "参加確定", "会場予約", "試合当日"] as const;

/**
 * Where a game stands on its way to kickoff, as the viewer sees it: recruiting, the
 * viewer's own seat, the venue booking, the day itself. Null once the game has
 * started or is no longer on.
 */
export function gameProgress(game: GameDetail, seated: boolean, now = Date.now()): Progress | null {
  const starts = new Date(game.starts_at).getTime();
  if ((game.status !== "OPEN" && game.status !== "CONFIRMED") || starts <= now) return null;
  const booked = game.booking_status !== "PENDING";
  const done = [seated || game.status === "CONFIRMED", seated, booked];
  const current = done.findIndex((d) => !d) === -1 ? 3 : done.findIndex((d) => !d);
  const steps = LABELS.map((label, i) => ({
    label,
    state: (i < 3 && done[i] ? "done" : i === current ? "now" : "todo") as StepState,
  }));

  if (current === 0) {
    return { steps, current: 1, tone: "info", title: `参加者を募集中・残り${game.remaining}枠`, sub: `${formatDayTime(game.starts_at)}キックオフ` };
  }
  if (current === 1) {
    return {
      steps,
      current: 2,
      tone: "info",
      title: game.remaining > 0 ? `残り${game.remaining}枠` : "定員に達しました",
      sub: game.remaining > 0 ? "申し込むと参加確定です" : "キャンセル待ちに登録すると、空きが出たときにお知らせします",
    };
  }
  if (current === 2) {
    return {
      steps,
      current: 3,
      tone: "warn",
      title: `会場予約待ち・${formatDayTime(bookingDeadline(game.starts_at))}まで`,
      sub: "期限までに予約されないと中止になり、お知らせが届きます",
    };
  }
  const hours = (starts - now) / 3_600_000;
  const left = hours < 24 ? (hours < 1 ? "まもなく" : `あと${Math.floor(hours)}時間で`) : `あと${Math.floor(hours / 24)}日で`;
  return {
    steps,
    current: 4,
    tone: "ok",
    title: `${booked && game.booking_status !== "NOT_NEEDED" ? "予約完了・" : ""}${left}キックオフ`,
    sub: `${game.place_name}・${formatDayTime(game.starts_at)}`,
  };
}
