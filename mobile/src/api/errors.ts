import { ApiError } from "./client";

/** A message for the user. Validation details stay in the console, not on screen. */
export function errorMessage(error: unknown, fallback = "エラーが発生しました。時間をおいて再度お試しください。"): string {
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
  if (error.detail === PHONE_VERIFICATION_REQUIRED) return PHONE_VERIFICATION_MESSAGE;
  if (error.detail === ACCOUNT_RESTRICTED) return ACCOUNT_RESTRICTED_MESSAGE;
  switch (error.status) {
    case 401:
      return "メールアドレスまたはパスワードが正しくありません。";
    case 409:
      return "このメールアドレスはすでに登録されています。";
    case 422:
      if (error.detail?.includes("at least 13")) return "13歳以上の方のみ登録できます。";
      return "入力内容を確認してください。";
    default:
      return fallback;
  }
}

/** Messages for posting a game. */
export function gameFormErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 409) {
    if (error.detail?.startsWith(SCHEDULE_CONFLICT)) {
      return "選んだ友達の中に、同じ時間帯に別の試合の予定がある人がいます。";
    }
    return "同じ時間帯にすでに参加予定の試合があります。日時を確認してください。";
  }
  return gameValidationError(error)?.message ?? errorMessage(error);
}

const SCHEDULE_CONFLICT = "Schedule conflict: ";

// The API's checks on a new game, by the words of its message, and what to tell the host.
// `step` is the form step holding the fields the message is about.
const GAME_RULES: { match: string; message: string; step: 1 | 2 }[] = [
  { match: "starts_at must be in the future", message: "開始時刻がすでに過ぎています。これから始まる日時を選んでください。", step: 1 },
  { match: "up to 90 days ahead", message: "試合は90日先までしか作成できません。", step: 1 },
  { match: "at most 12 hours", message: "試合時間は最長12時間です。", step: 1 },
  { match: "ends_at must be after starts_at", message: "終了時刻は開始時刻より後にしてください。", step: 1 },
  { match: "min_players cannot exceed capacity", message: "最少人数は定員以下にしてください。", step: 1 },
  { match: "booking_status PENDING needs a start", message: "「人数が集まり次第予約」は開始の24時間以上前の試合でのみ選べます。会場を予約してから公開してください。", step: 2 },
  { match: "leave at least one seat open", message: "募集のため、最低1枠は空けてください。確定メンバーを減らしてください。", step: 2 },
  { match: "each member can be listed once", message: "同じフレンドが重複しています。", step: 2 },
];

/** Messages of a 422 response: FastAPI sends a list of `{loc, msg}` validation errors. */
function validationMessages(error: ApiError): string[] {
  const detail = (error.body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return [detail];
  if (!Array.isArray(detail)) return [];
  return detail.map((d) => String((d as { msg?: unknown }).msg ?? ""));
}

/**
 * What went wrong with a new game and on which step of the form, for a 422 from the API.
 * Unknown validation errors go back to step 1, where nearly every field is.
 */
export function gameValidationError(error: unknown): { message: string; step: 1 | 2 } | null {
  if (!(error instanceof ApiError) || error.status !== 422) return null;
  const messages = validationMessages(error);
  for (const rule of GAME_RULES) {
    if (messages.some((m) => m.includes(rule.match))) return { message: rule.message, step: rule.step };
  }
  return { message: "入力内容に誤りがあります。各項目を確認してください。", step: 1 };
}

/** Ids of the people in a join request who already have a game at that time. */
export function scheduleConflictIds(error: unknown): number[] {
  if (!(error instanceof ApiError) || !error.detail?.startsWith(SCHEDULE_CONFLICT)) return [];
  return error.detail.slice(SCHEDULE_CONFLICT.length).split(", ").map(Number);
}

/** Messages for joining, leaving and answering requests. */
export function participationErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
  const detail = error.detail ?? "";
  if (error.status === 401) return "ログインしてください。";
  if (error.status === 429) return "短時間に申し込みが続いたため、受付を一時停止しています。しばらくしてからお試しください。";
  if (detail === PHONE_VERIFICATION_REQUIRED) return PHONE_VERIFICATION_MESSAGE;
  if (detail === ACCOUNT_RESTRICTED) return ACCOUNT_RESTRICTED_MESSAGE;
  if (detail.startsWith("Cannot join this game")) return "この試合には申し込めません。";
  if (detail.startsWith("Group too large")) {
    const limit = Number(detail.split(" ").pop());
    return limit > 1 ? `この試合の同行者は1人につき${limit - 1}人までです。` : "この試合は同行者を受け付けていません。";
  }
  if (detail === "Guests unchanged") return "同行者の人数は変わっていません。";
  if (detail === "Only a seated player can ask for more guests")
    return "同行者を増やせるのは参加が確定してからです。今は申し込みを取り消して、人数を変えて申し込み直してください。";
  if (error.status === 403) return "この操作はホストのみ行えます。";
  if (detail.startsWith(SCHEDULE_CONFLICT)) return "同じ時間帯にすでに別の試合の予定があります。";
  if (detail.startsWith("Already applied")) return "すでに申し込み済みの人が含まれています。";
  if (detail.startsWith("Not your friends")) return "一緒に申し込めるのはフレンドだけです。";
  if (detail === "Not enough seats left") return "空き枠が足りません。";
  if (detail === "This game is no longer taking players") return "この試合は受付を終了しました。";
  if (detail === "The time to accept this seat has passed" || detail === "No seat is being held for you")
    return "この枠の受付時間が過ぎました。";
  if (detail === "This request has already been answered") return "この申し込みはすでに処理されています。";
  if (detail === "The time to answer this invitation has passed") return "回答期限が過ぎたため、枠は解放されました。";
  if (detail === "Nothing is waiting for your answer") return "この誘いはすでに回答済みです。";
  if (detail === "This player cannot be removed") return "この参加者は外せません。";
  return "エラーが発生しました。時間をおいて再度お試しください。";
}

/** Messages for check-in and attendance answers. */
export function attendanceErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return "位置情報を取得できませんでした。端末の設定を確認するか、QRコードをお試しください。";
  const detail = error.detail ?? "";
  if (detail === "This player brought no guests") return "この参加者は同行者を連れていません。";
  if (detail === "Only the host can do this") return "この操作はホストのみ行えます。";
  if (detail.startsWith("Too far from the venue")) return "会場から離れすぎています。会場に着いてからもう一度お試しください。";
  if (detail === "This venue has no location on record") return "この会場は位置情報が未登録です。QRコードでチェックインしてください。";
  if (detail === "This code is not valid") return "QRコードの有効期限が切れています。もう一度読み取ってください。";
  if (detail.startsWith("Friends and people")) return "フレンドや一緒に申し込んだ人のコード・回答は使えません。";
  if (detail === "Check-in is not open") return "チェックインの受付時間外です。";
  if (detail === "Check in first") return "先にチェックインしてください。";
  if (detail === "This player has not checked in") return "チェックインしていない参加者は、途中離脱にできません。";
  if (detail === "Attendance can no longer be changed") return "出席の記録は確定したため、変更できません。";
  return "エラーが発生しました。時間をおいて再度お試しください。";
}

/** Messages for a call for substitutes during a game (急募). */
export function urgentCallErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
  const detail = error.detail ?? "";
  if (error.status === 401) return "ログインしてください。";
  if (detail === PHONE_VERIFICATION_REQUIRED) return PHONE_VERIFICATION_MESSAGE;
  if (detail === ACCOUNT_RESTRICTED) return ACCOUNT_RESTRICTED_MESSAGE;
  if (detail === "Someone else took the seat" || detail === "This game is not calling for players") {
    return "ひと足違いで、急募の枠は埋まりました。";
  }
  if (detail === "You are already in this game") return "すでにこの試合に参加しています。";
  if (detail === "Schedule conflict") return "同じ時間帯に別の試合の予定があります。";
  if (detail === "Cannot join this game") return "この試合には参加できません。";
  if (detail === "A call is already open") return "すでに急募中です。";
  if (detail === "No more calls can be opened for this game") return "この試合の急募は3回までです。";
  if (detail.startsWith("Players can only be called")) return "急募できるのは、試合開始から終了15分前までです。";
  if (detail.startsWith("The game is short of")) return "欠員の人数より多くは募集できません。";
  if (error.status === 403) return "この操作はホストのみ行えます。";
  return "エラーが発生しました。時間をおいて再度お試しください。";
}

/** Messages for uploading a profile picture or photo. */
export function photoErrorMessage(error: unknown): string {
  if (error instanceof PhotoFileError) return error.message;
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
  if (error.status === 413) return "10MB以下の画像を選んでください。";
  if (error.status === 422) return "JPEG・PNG・WebPの画像を選んでください。";
  if (error.status === 409) return "写真は6枚までです。";
  if (error.status === 429) return "短時間にアップロードが続いたため、一時停止しています。しばらくしてからお試しください。";
  return "アップロードできませんでした。時間をおいて再度お試しください。";
}

/** Messages for changing a game's cover photo. */
export function coverErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 409) return "中止・終了した試合のカバーは変更できません。";
  if (error instanceof ApiError && error.status === 403) return "カバーはホストだけが変更できます。";
  return photoErrorMessage(error);
}

/** A file the browser can tell is unusable before sending it. */
export class PhotoFileError extends Error {}

/** The API's 409 when the ID asked for belongs to someone else. */
export const isHandleTaken = (error: unknown) => error instanceof ApiError && error.detail === "handle_taken";

// The API's 403 for joining or hosting before verifying a phone (docs/phone-verification.md).
export const PHONE_VERIFICATION_REQUIRED = "Phone verification required";
const PHONE_VERIFICATION_MESSAGE = "試合に参加・作成するには、電話番号の確認が必要です。";

// The API's 403 while the account is held, suspended or banned (docs/reports.md).
export const ACCOUNT_RESTRICTED = "Account restricted";
export const ACCOUNT_RESTRICTED_MESSAGE = "アカウントが制限されているため、この操作はできません。";
export const isAccountRestricted = (error: unknown) => error instanceof ApiError && error.detail === ACCOUNT_RESTRICTED;

/** Messages for sending a report. */
export function reportErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
  if (error.status === 409) return "この人は今日すでに通報しています。";
  if (error.status === 429) return "今日はこれ以上通報できません。";
  if (error.status === 404) return "通報できませんでした。相手のアカウントが見つかりません。";
  return "通報できませんでした。時間をおいて再度お試しください。";
}
