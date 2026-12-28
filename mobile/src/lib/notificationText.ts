import { CANCEL_REASON_MESSAGES } from "./labels";
import { formatDayTime, formatTime } from "./time";
import type { AppNotification, CancelReason } from "../types/api";

/** The sentence shown for a notification, and where tapping it leads. */
export function describeNotification(n: AppNotification): { text: string; to: string | null } {
  const game = n.game_title ? `「${n.game_title}」` : "試合";
  const who = typeof n.data.nickname === "string" ? `${n.data.nickname}さん` : "参加者";
  const gamePage = n.game_id ? `/games/${n.game_id}` : null;

  switch (n.kind) {
    case "GAME_CONFIRMED":
      return { text: `${game}の定員が埋まり、開催が決まりました。`, to: gamePage };
    case "GAME_CANCELLED":
      return {
        text: `${game}は中止になりました。${CANCEL_REASON_MESSAGES[n.data.reason as CancelReason] ?? ""}${
          typeof n.data.note === "string" && n.data.note ? `「${n.data.note}」` : ""
        }`,
        to: gamePage,
      };
    case "SEAT_CONFIRMED":
      return { text: `${game}に空きが出て、参加が確定しました。`, to: gamePage };
    case "SEAT_OFFERED": {
      const until = typeof n.data.expires_at === "string" ? `${formatTime(n.data.expires_at)}までに` : "";
      return { text: `${game}に空きが出ました。${until}参加を確定してください。`, to: n.game_id ? `/games/${n.game_id}/offer` : null };
    }
    case "SEAT_OFFER_EXPIRED":
      return { text: `${game}の空き枠は受付時間を過ぎたため、次の方に案内されました。`, to: gamePage };
    case "WAITLIST_SEAT_FREE":
      return { text: `${game}に空きが出ました。キャンセル待ちから参加者を選んでください。`, to: gamePage };
    case "JOIN_REQUESTED":
      return { text: `${who}から${game}への参加申し込みが届きました。`, to: gamePage };
    case "REQUEST_APPROVED":
      return { text: `${game}への参加が承認されました。`, to: gamePage };
    case "REQUEST_REJECTED":
      return {
        text:
          n.data.reason === "GAME_FULL"
            ? `${game}は定員に達したため、申し込みは見送りになりました。`
            : n.data.reason === "NOT_ENOUGH_SEATS"
              ? `${game}の残り枠が申し込んだ人数より少なくなったため、申し込みは取り消されました。同行者を減らして申し込み直せます。`
              : `${game}への申し込みは見送りになりました。`,
        to: gamePage,
      };
    case "GUESTS_REQUESTED":
      return { text: `${who}が${game}の同行者を+${n.data.guests}人に増やしたいと申請しています。`, to: gamePage };
    case "GUESTS_APPROVED":
      return { text: `${game}の同行者を+${n.data.guests}人に増やす申請が承認されました。`, to: gamePage };
    case "GUESTS_REJECTED":
      return { text: `${game}の同行者を増やす申請は見送りになりました。今の人数のまま参加できます。`, to: gamePage };
    case "ADDED_BY_FRIEND": {
      const answer =
        typeof n.data.confirm_by === "string" ? `${formatTime(n.data.confirm_by)}までに参加するか回答してください。` : "";
      if (n.data.by_host) return { text: `${who}が${game}のメンバーにあなたを追加しました。${answer}`, to: gamePage };
      return { text: `${who}があなたと一緒に${game}へ申し込みました。${answer}`, to: gamePage };
    }
    case "COMPANION_DECLINED":
      return {
        text:
          n.data.reason === "EXPIRED"
            ? `${who}から${game}への参加確認がなかったため、枠を解放しました。`
            : `${who}は${game}への参加を見送りました。`,
        to: gamePage,
      };
    case "REMOVED_BY_HOST":
      return { text: `${game}の参加はホストにより取り消されました。`, to: null };
    case "CHECK_IN_OPEN":
      return {
        text: `${game}のチェックインが始まりました。会場に着いたらチェックインしてください。`,
        to: n.game_id ? `/games/${n.game_id}/check-in` : null,
      };
    case "BOOKING_NEEDED": {
      const until = typeof n.data.deadline === "string" ? `${formatDayTime(n.data.deadline)}までに` : "";
      return {
        text: `${game}の定員が埋まりました。${until}会場を予約して「予約完了」にしてください。過ぎると自動で中止になります。`,
        to: gamePage,
      };
    }
    case "NO_SHOW_RECORDED":
      return { text: `${game}はチェックインの記録がなく、無断欠席として記録されました。`, to: gamePage };
    case "PLAYER_LEFT_EARLY":
      return {
        text: `${who}が${game}を途中で離脱しました。理由を確認して、必要なら急募で代わりの人を呼べます。`,
        to: n.game_id ? `/games/${n.game_id}/check-in` : null,
      };
    case "LEFT_EARLY_RECORDED":
      return { text: `${game}は途中離脱として記録されました。`, to: gamePage };
    case "URGENT_CALL": {
      const until = typeof n.data.ends_at === "string" ? `${formatTime(n.data.ends_at)}まで・` : "";
      const seats = typeof n.data.seats === "number" ? `あと${n.data.seats}人・` : "";
      const sport = typeof n.data.sport === "string" ? n.data.sport : "";
      return { text: `【急募】${sport}${game}が開催中で、欠員が出ました。${until}${seats}先着順で今すぐ参加できます。`, to: gamePage };
    }
    case "URGENT_CALL_ACCEPTED":
      return { text: `${who}が急募に応えて${game}に向かっています。`, to: gamePage };
    case "BLOCKED_USER_JOINED":
      return { text: `${game}に、ブロックしたユーザーが参加しました。`, to: gamePage };
    case "HOST_TRANSFER_REQUESTED":
      return { text: `${who}から${game}のホスト引き継ぎを依頼されました。`, to: gamePage };
    case "HOST_TRANSFER_ACCEPTED":
      return { text: `${who}が${game}のホストを引き受けました。`, to: gamePage };
    case "HOST_TRANSFER_DECLINED":
      return { text: `${who}は${game}のホスト引き継ぎを辞退しました。`, to: gamePage };
    case "FRIEND_REQUEST":
      return { text: `${who}からフレンド申請が届きました。`, to: "/friends" };
    case "FRIEND_ACCEPTED":
      return { text: `${who}とフレンドになりました。`, to: "/friends" };
    case "ACCOUNT_SANCTIONED": {
      const note = typeof n.data.note === "string" && n.data.note ? `「${n.data.note}」` : "";
      switch (n.data.kind) {
        case "HOLD":
          return { text: "複数の通報があったため、運営が確認するまで参加とメッセージを制限しています。", to: "/profile" };
        case "WARNING":
          return { text: `通報をもとに、運営から警告がありました。${note}`, to: "/profile" };
        case "SUSPENSION": {
          const until = typeof n.data.ends_at === "string" ? `${formatDayTime(n.data.ends_at)}まで` : "";
          return { text: `通報をもとに、${until}アカウントの利用を停止しました。${note}`, to: "/profile" };
        }
        default:
          return { text: `通報をもとに、アカウントの利用を停止しました。${note}`, to: "/profile" };
      }
    }
    case "LOGIN_METHOD_ADDED": {
      const provider = n.data.provider === "line" ? "LINE" : "Google";
      return {
        text: `電話番号の確認により、このアカウントに${provider}でのログインが追加されました。心当たりがない場合は設定から連携を解除してください。`,
        to: "/profile/edit",
      };
    }
    default:
      return { text: "新しいお知らせがあります。", to: gamePage };
  }
}
