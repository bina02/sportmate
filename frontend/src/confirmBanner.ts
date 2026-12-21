import { useSyncExternalStore } from "react";
import type { NotificationKind } from "./types/api";

/** A confirmation the banner at the top of the screen is showing. */
export type Confirmation = {
  gameId: number;
  title: string;
  /** Set when it came from a notification, which tapping the banner marks read. */
  notificationId?: number;
};

const TITLES: Partial<Record<NotificationKind, string>> = {
  REQUEST_APPROVED: "参加が確定しました",
  SEAT_CONFIRMED: "参加が確定しました",
  GAME_CONFIRMED: "開催が決まりました",
};

/** The banner's heading for a notification kind, or null for kinds that get no banner. */
export function confirmationTitle(kind: NotificationKind): string | null {
  return TITLES[kind] ?? null;
}

let current: Confirmation | null = null;
const listeners = new Set<() => void>();

function set(next: Confirmation | null) {
  current = next;
  listeners.forEach((listener) => listener());
}

/**
 * Show the banner. Called for a pushed notification, and also when the user's own action
 * confirms their seat at once (joining a 自由参加 game, accepting an offer), which sends
 * no notification.
 */
export function showConfirmBanner(confirmation: Confirmation) {
  set(confirmation);
}

export function hideConfirmBanner() {
  set(null);
}

export function useConfirmBanner(): Confirmation | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}
