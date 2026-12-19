// What is still missing or out of range on each step of the form for posting a game.
// The form checks itself (its <form> is `noValidate`), so the host reads the reason in
// Japanese under the button instead of in the browser's own bubble, which is in the
// browser's language and names no field.

import { OTHER_SPORT } from "../hooks/useReferenceData";

/** `field` is the id of the input to bring the host back to. */
export type FormProblem = { field: string; message: string };

export function basicsProblem(d: { sport: string; sportName: string; title: string }): FormProblem | null {
  if (!d.sport || (d.sport === OTHER_SPORT && !d.sportName.trim())) return { field: "game-sport", message: "種目を選んでください。" };
  if (!d.title.trim()) return { field: "game-title", message: "タイトルを入力してください。" };
  return null;
}

export function timeFieldsProblem(d: { date: string; startTime: string; endTime: string }): FormProblem | null {
  if (!d.date) return { field: "game-date", message: "日付を選んでください。" };
  if (!d.startTime) return { field: "game-start", message: "開始時刻を入力してください。" };
  if (!d.endTime) return { field: "game-end", message: "終了時刻を入力してください。" };
  return null;
}

const whole = (value: string): number => (/^\d+$/.test(value.trim()) ? Number(value) : NaN);

export function rosterProblem(d: { capacity: string; minPlayers?: string }): FormProblem | null {
  if (!d.capacity.trim()) return { field: "game-capacity", message: "定員を入力してください。" };
  const capacity = whole(d.capacity);
  if (!(capacity >= 2 && capacity <= 100)) return { field: "game-capacity", message: "定員は2〜100人で入力してください(自分を含む)。" };
  if (d.minPlayers?.trim()) {
    const min = whole(d.minPlayers);
    if (!(min >= 2 && min <= capacity)) return { field: "game-min-players", message: "最少人数は2人以上、定員以下で入力してください。" };
  }
  return null;
}

// Inputs register here under their field id (see `fieldRef`), so a problem can bring
// the host back to the one it is about.
type Focusable = { focus: () => void };
const fields = new Map<string, Focusable>();

/** `ref={fieldRef("game-title")}` on an input makes `showField` able to focus it. */
export const fieldRef = (id: string) => (node: Focusable | null) => {
  if (node) fields.set(id, node);
  else fields.delete(id);
};

/** Put the cursor in the field a problem is about (the keyboard brings it into view). */
export function showField(problem: FormProblem) {
  fields.get(problem.field)?.focus();
}
