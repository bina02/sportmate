import { ApiError } from "./client";

/** A message for the user. Validation details stay in the console, not on screen. */
export function errorMessage(error: unknown, fallback = "エラーが発生しました。時間をおいて再度お試しください。"): string {
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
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
  return errorMessage(error);
}

const SCHEDULE_CONFLICT = "Schedule conflict: ";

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
  if (detail.startsWith("Cannot join this game")) return "この試合には申し込めません。";
  if (detail.startsWith("Group too large")) {
    const limit = Number(detail.split(" ").pop());
    return limit > 1 ? `この試合は1組${limit}人までです。` : "この試合は1人ずつの申し込みのみです。";
  }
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
  if (detail.startsWith("Too far from the venue")) return "会場から離れすぎています。会場に着いてからもう一度お試しください。";
  if (detail === "This venue has no location on record") return "この会場は位置情報が未登録です。QRコードでチェックインしてください。";
  if (detail === "This code is not valid") return "QRコードの有効期限が切れています。もう一度読み取ってください。";
  if (detail.startsWith("Friends and people")) return "フレンドや一緒に申し込んだ人のコード・回答は使えません。";
  if (detail === "Check-in is not open") return "チェックインの受付時間外です。";
  if (detail === "Check in first") return "先にチェックインしてください。";
  return "エラーが発生しました。時間をおいて再度お試しください。";
}
