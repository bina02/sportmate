import type { Participation } from "../types/api";

/**
 * Where a player stands in a game. "answer" and "offer" ask them to do something before
 * a deadline, so they come before the plain status they sit on.
 */
export type StandingKind = "answer" | "offer" | "joined" | "pending" | "waitlisted";

export type Standing = { kind: StandingKind; label: string };

/** null: not in the game (turned down, or left). */
export function standingOf(
  me: Pick<Participation, "status" | "waitlist_position" | "offer_expires_at" | "confirm_by">,
): Standing | null {
  if (me.confirm_by) return { kind: "answer", label: "回答が必要です" };
  if (me.offer_expires_at) return { kind: "offer", label: "空きが出ました" };
  switch (me.status) {
    case "JOINED":
      return { kind: "joined", label: "参加確定" };
    case "PENDING":
      return { kind: "pending", label: "承認待ち" };
    case "WAITLISTED":
      return { kind: "waitlisted", label: me.waitlist_position ? `キャンセル待ち ${me.waitlist_position}番` : "キャンセル待ち" };
    default:
      return null;
  }
}
