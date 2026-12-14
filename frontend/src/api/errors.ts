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
