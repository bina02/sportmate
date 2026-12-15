// The practice game a new player is walked through once, right after signing up.
// It lives only on this device: nobody else sees it and the server knows nothing of it.

const KEY = "sportmate.practice";

type State = "pending" | "done";

const read = (): State | null => {
  try {
    const value = localStorage.getItem(KEY);
    return value === "pending" || value === "done" ? value : null;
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

/** Offer the practice game on home, unless it was already played or skipped. */
export const startPractice = () => {
  if (read() !== "done") write("pending");
};
export const practicePending = () => read() === "pending";
export const finishPractice = () => write("done");
