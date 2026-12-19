import { useState } from "react";
import { participationErrorMessage } from "../../api/errors";
import type { useParticipation } from "../../hooks/useParticipation";
import type { GameDetail } from "../../types/api";
import { Sheet } from "../ui/Sheet";

type Props = {
  game: GameDetail;
  p: ReturnType<typeof useParticipation>;
  onClose: () => void;
};

/** Apply for a game: the player's own seat, plus one for each guest they bring. */
export function JoinSheet({ game, p, onClose }: Props) {
  // Applying to a game with a blocked user in it takes one extra confirmation.
  const [acknowledged, setAcknowledged] = useState(!game.blocked_user_joined);
  // Guests are friends without an account; the player answers for them.
  const maxGuests = game.max_group_size - 1;
  const [guests, setGuests] = useState(0);
  const seats = 1 + guests;
  // Free seats that are being kept for a group already in line are not there to take.
  const lineFirst = p.roster.data?.line_goes_first ?? false;
  const fits = game.remaining >= seats && !lineFirst;
  const approval = game.join_policy === "APPROVAL" || (guests > 0 && game.guests_need_approval);
  // Requests with guests that the host approves do not wait in line in a FREE game.
  const blocked = !fits && approval && game.join_policy === "FREE";
  const close = () => {
    p.resetJoin();
    onClose();
  };

  return (
    <Sheet title="参加を申し込む" onClose={close}>
      {maxGuests > 0 && (
        <div className="card soft">
          <div className="card-title">同行者(アプリ未登録の友達)</div>
          <div className="row">
            <button
              className="btn2 small"
              aria-label="同行者を減らす"
              disabled={guests === 0}
              onClick={() => setGuests((n) => n - 1)}
            >
              −
            </button>
            <span className="grow center strong" aria-live="polite">
              {guests === 0 ? "なし" : `+${guests}人`}
            </span>
            <button
              className="btn2 small"
              aria-label="同行者を増やす"
              disabled={guests >= maxGuests}
              onClick={() => setGuests((n) => n + 1)}
            >
              ＋
            </button>
          </div>
          <p className="muted">
            1人につき{maxGuests}人まで。同行者の分も席が埋まります。同行者が来なかったときは、あなたの無断欠席として記録されます。
            {game.guests_need_approval && game.join_policy === "FREE" && "同行者つきの申し込みはホストの承認が必要です。"}
          </p>
        </div>
      )}

      <div className="card soft">
        <div className="card-title">{guests === 0 ? "自分の1枠" : `${seats}枠(自分+同行者${guests}人)`}</div>
        <p className="muted">
          {blocked
            ? `残り${game.remaining}枠のため、この人数では申し込めません。同行者を減らしてください。`
            : lineFirst
              ? "空いている枠は、先にキャンセル待ちをしているグループのために確保されています。その次の順番で登録します。"
              : !fits
              ? guests === 0
                ? "満員のため、キャンセル待ちの順番を1つ受け取ります。空きが出ると順番に案内します。"
                : `残り${game.remaining}枠のため、キャンセル待ちに登録します。${seats}枠そろって空いたときに案内します。`
              : approval
                ? "ホストが承認すると参加が確定します。"
                : "申し込むとすぐに参加が確定します。"}
        </p>
      </div>

      {p.error && (
        <p className="alert error" role="alert">
          {participationErrorMessage(p.error)}
        </p>
      )}

      {!acknowledged ? (
        <div className="card warn">
          <div className="card-title">ブロックしたユーザーが参加しています</div>
          <p className="muted">それでも申し込みますか?</p>
          <button className="btn2 block" onClick={() => setAcknowledged(true)}>
            確認して進む
          </button>
        </div>
      ) : (
        <button className="btn" disabled={p.busy || blocked} onClick={() => p.join(guests, close)}>
          {p.busy ? "申し込み中…" : joinLabel(fits, approval)}
        </button>
      )}
    </Sheet>
  );
}

function joinLabel(fits: boolean, approval: boolean): string {
  if (!fits) return "キャンセル待ちに登録";
  return approval ? "参加を申し込む" : "参加する";
}
