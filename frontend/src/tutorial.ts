// The practice game a new player is walked through once, right after signing up.
// It lives only on this device: nobody else sees it and the server knows nothing of it.

const KEY = "sportmate.practice";

// "new": just signed up, the practice game opens by itself on home the first time.
// "pending": offered on home until played or skipped. "done": played or skipped.
type State = "new" | "pending" | "done";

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
    // Private mode without storage: the practice game simply is not offered.
  }
};

/** Start the practice game on home, unless it was already played or skipped. */
export const startPractice = () => {
  if (read() !== "done") write("new");
};
export const practicePending = () => {
  const state = read();
  return state === "new" || state === "pending";
};
/** True only before home has opened the practice game by itself once. */
export const practiceAutoStart = () => read() === "new";
/** Home opened it: from now on it is only offered, never opened again by itself. */
export const practiceAutoStarted = () => {
  if (read() === "new") write("pending");
};
export const finishPractice = () => write("done");
