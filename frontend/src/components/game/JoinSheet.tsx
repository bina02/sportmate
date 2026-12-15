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

/** Apply for a game. Every application is for one seat: the player's own. */
export function JoinSheet({ game, p, onClose }: Props) {
  // Applying to a game with a blocked user in it takes one extra confirmation.
  const [acknowledged, setAcknowledged] = useState(!game.blocked_user_joined);
  const fits = game.remaining >= 1;
  const close = () => {
    p.resetJoin();
    onClose();
  };

  return (
    <Sheet title="参加を申し込む" onClose={close}>
      <div className="card soft">
        <div className="card-title">自分の1枠</div>
        <p className="muted">
          {!fits
            ? "満員のため、キャンセル待ちの順番を1つ受け取ります。空きが出ると順番に案内します。"
            : game.join_policy === "APPROVAL"
              ? "承認制の試合です。ホストが承認すると参加が確定します。"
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
        <button className="btn" disabled={p.busy} onClick={() => p.join(close)}>
          {p.busy ? "申し込み中…" : joinLabel(game, fits)}
        </button>
      )}
    </Sheet>
  );
}

function joinLabel(game: GameDetail, fits: boolean): string {
  if (!fits) return "キャンセル待ちに登録";
  return game.join_policy === "APPROVAL" ? "参加を申し込む" : "参加する";
}
