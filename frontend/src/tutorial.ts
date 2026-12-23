// The practice a new player is walked through once, right after signing up: they post a
// practice game of their own, then pick one of the coach's games from a list, join it
// and say hello in its chat.
// It lives only on this device: nobody else sees it and the server knows nothing of it.

import type { GameLevel, JoinPolicy } from "./types/api";

const KEY = "sportmate.practice";
const GAME_KEY = "sportmate.practice.game";
const PICK_KEY = "sportmate.practice.pick";

// "new": just signed up, the practice opens by itself on home the first time.
// "pending": offered on home until played or skipped. "done": played or skipped.
type State = "new" | "pending" | "done";

/** The game the player posted in the practice, kept to show it back to them. */
export type PracticeGame = {
  sport: { code: string; name: string };
  title: string;
  date: string;
  startTime: string;
  endTime: string;
  place: string;
  area: string;
  capacity: number;
  skillLevel: GameLevel;
  joinPolicy: JoinPolicy;
  // Kept since the practice uses the real form; older saved games lack them.
  tagline?: string;
  minPlayers?: number;
  feeNote?: string;
  notes?: string;
};

const read = (): State | null => {
  try {
    const value = localStorage.getItem(KEY);
    return value === "new" || value === "pending" || value === "done" ? value : null;
  } catch {
    return null;
  }
};

const write = (value: State) => {
  try {
    localStorage.setItem(KEY, value);
  } catch {
    // Private mode without storage: the practice simply is not offered.
  }
};

/**
 * Start the practice on home for an account that has just signed up. The state lives on
 * the device, not the account, so a practice finished by an earlier account here (or by
 * the same person before they deleted their account) must not hide it from a new one.
 */
export const startPractice = () => {
  write("new");
  try {
    localStorage.removeItem(GAME_KEY);
    localStorage.removeItem(PICK_KEY);
  } catch {
    // Nothing was kept.
  }
};
export const practicePending = () => {
  const state = read();
  return state === "new" || state === "pending";
};
/** True only before home has opened the practice by itself once. */
export const practiceAutoStart = () => read() === "new";
/** Home opened it: from now on it is only offered, never opened again by itself. */
export const practiceAutoStarted = () => {
  if (read() === "new") write("pending");
};
export const finishPractice = () => {
  write("done");
  try {
    localStorage.removeItem(GAME_KEY);
    localStorage.removeItem(PICK_KEY);
  } catch {
    // Nothing was kept.
  }
};

/** The practice game the player posted, or null before step 1 is done. */
export const practiceGame = (): PracticeGame | null => {
  try {
    const raw = localStorage.getItem(GAME_KEY);
    return raw ? (JSON.parse(raw) as PracticeGame) : null;
  } catch {
    return null;
  }
};
export const savePracticeGame = (game: PracticeGame) => {
  try {
    localStorage.setItem(GAME_KEY, JSON.stringify(game));
  } catch {
    // Without storage the practice still goes on; it just is not resumed later.
  }
};

/** Which of the coach's games the player picked in step 2 (its place in the list). */
export const practicePick = (): number => {
  try {
    return Number(localStorage.getItem(PICK_KEY)) || 0;
  } catch {
    return 0;
  }
};
export const savePracticePick = (pick: number) => {
  try {
    localStorage.setItem(PICK_KEY, String(pick));
  } catch {
    // The chat then shows the first game's name; the practice still goes on.
  }
};
