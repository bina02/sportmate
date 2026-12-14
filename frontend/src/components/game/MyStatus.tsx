import { useState } from "react";
import { PARTICIPATION_STATUS_LABELS } from "../../labels";
import { formatTime } from "../../time";
import type { Participation } from "../../types/api";

type Props = {
  me: Participation;
  group: Participation[];
  open: boolean;
  busy: boolean;
  onLeave: () => void;
  onAccept: () => void;
};

/** The viewer's own entry: status, a held seat to accept, and leaving. */
export function MyStatus({ me, group, open, busy, onLeave, onAccept }: Props) {
  const [confirming, setConfirming] = useState(false);
  const others = group.filter((m) => m.id !== me.id);
  const tone = me.status === "JOINED" ? "accent" : me.offer_expires_at ? "warn" : "soft";

  return (
    <div className={`card ${tone}`}>
      {me.offer_expires_at ? (
        <>
          <div className="card-title">空きが出ました・{formatTime(me.offer_expires_at)}までに承諾</div>
          <p className="muted">時間を過ぎると次の方に案内されます。見送っても記録は残りません。</p>
          <button className="btn warn" disabled={busy} onClick={onAccept}>
            承諾して参加確定
          </button>
        </>
      ) : (
        <>
          <div className="card-title">
            {me.status === "JOINED" ? "参加が確定しています" : PARTICIPATION_STATUS_LABELS[me.status]}
            {me.status === "WAITLISTED" && me.waitlist_position && `・${me.waitlist_position}番目`}
          </div>
          {me.status === "PENDING" && <p className="muted">ホストの承認をお待ちください。</p>}
          {me.status === "WAITLISTED" && <p className="muted">空きが出ると順番に通知でお知らせします。</p>}
        </>
      )}
      {others.length > 0 && (
        <p className="muted">
          一緒に申し込み: {others.map((m) => m.user.nickname).join("、")}(キャンセルしても友達の参加はそのままです)
        </p>
      )}
      {open &&
        (confirming ? (
          <div className="row wrap">
            <span className="grow">{me.status === "JOINED" ? "参加をキャンセルしますか?" : "申し込みを取り消しますか?"}</span>
            <button className="btn2 small danger" disabled={busy} onClick={onLeave}>
              はい
            </button>
            <button className="btn2 small" onClick={() => setConfirming(false)}>
              やめる
            </button>
          </div>
        ) : (
          <button className="text-btn muted self-start" onClick={() => setConfirming(true)}>
            {me.status === "JOINED" ? "参加をキャンセル" : me.offer_expires_at ? "今回は見送る" : "申し込みを取り消す"}
          </button>
        ))}
    </div>
  );
}
