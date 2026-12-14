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

/** Messages for joining, leaving and answering requests. */
export function participationErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return "サーバーに接続できませんでした。";
  const detail = error.detail ?? "";
  if (error.status === 401) return "ログインしてください。";
  if (error.status === 403) return "この操作はホストのみ行えます。";
  if (detail.startsWith("Already applied")) return "すでに申し込み済みの人が含まれています。";
  if (detail.startsWith("Not your friends")) return "一緒に申し込めるのはフレンドだけです。";
  if (detail === "Not enough seats left") return "空き枠が足りません。";
  if (detail === "This game is no longer taking players") return "この試合は受付を終了しました。";
  if (detail === "This request has already been answered") return "この申し込みはすでに処理されています。";
  return "エラーが発生しました。時間をおいて再度お試しください。";
}
