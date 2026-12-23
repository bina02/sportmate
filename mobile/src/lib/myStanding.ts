import type { Participation } from "../types/api";

/**
 * Where a player stands in a game. "answer" and "offer" ask them to do something before
 * a deadline, so they come before the plain status they sit on.
 */
export type StandingKind = "answer" | "offer" | "joined" | "pending" | "waitlisted";

export type StandingStep = { label: string; state: "done" | "now" | "todo" };

export type Standing = {
  kind: StandingKind;
  label: string;
  /** The road to a seat; empty once they are seated. */
  steps: StandingStep[];
};

/** Every road has three steps, and the player is always on the middle one. */
function road(before: string, now: string, after = "参加確定"): StandingStep[] {
  return [
    { label: before, state: "done" },
    { label: now, state: "now" },
    { label: after, state: "todo" },
  ];
}

/** null: not in the game (turned down, or left). */
export function standingOf(
  me: Pick<Participation, "status" | "waitlist_position" | "offer_expires_at" | "confirm_by">,
): Standing | null {
  if (me.confirm_by) {
    // Saying yes only settles it when the seat is already theirs.
    const after = me.status === "PENDING" ? "ホスト承認" : me.status === "WAITLISTED" ? "空き待ち" : "参加確定";
    return { kind: "answer", label: "回答が必要です", steps: road("申し込み", "あなたの回答", after) };
  }
  if (me.offer_expires_at) {
    return { kind: "offer", label: "空きが出ました", steps: road("キャンセル待ち", "あなたの承諾") };
  }
  switch (me.status) {
    case "JOINED":
      return { kind: "joined", label: "参加確定", steps: [] };
    case "PENDING":
      return { kind: "pending", label: "承認待ち", steps: road("申し込み", "ホスト承認") };
    case "WAITLISTED": {
      const n = me.waitlist_position;
      return {
        kind: "waitlisted",
        label: n ? `キャンセル待ち ${n}番` : "キャンセル待ち",
        steps: road("申し込み", n ? `待ち${n}番` : "空き待ち"),
      };
    }
    default:
      return null;
  }
}
