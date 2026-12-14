import { QRCodeSVG } from "qrcode.react";
import { useSearchParams } from "react-router";
import { attendanceErrorMessage } from "../api/errors";
import { useAttendance } from "../hooks/useAttendance";
import { ATTENDANCE_LABELS } from "../labels";
import { formatTime } from "../time";
import type { GameDetail } from "../types/api";

/**
 * Check-in for a seated player: by position, or by scanning the code another player
 * shows. The code is a link back to this page, so any phone camera can scan it.
 */
export function CheckInPanel({ game, seated }: { game: GameDetail; seated: boolean }) {
  const a = useAttendance(game.id, seated);
  const [params] = useSearchParams();
  const scanned = params.get("code");
  const sheet = a.sheet;
  if (!sheet || game.status === "CANCELLED") return null;

  const now = new Date();
  const opened = now >= new Date(sheet.check_in_opens_at);
  const open = opened && now <= new Date(sheet.check_in_closes_at);
  const started = now >= new Date(game.starts_at);
  const inProgress = started && now <= new Date(game.ends_at);
  const reviewOpen = started && now <= new Date(sheet.review_closes_at) && game.status !== "FINISHED";
  const absent = sheet.players.filter((p) => !p.checked_in && p.user.id !== sheet.me.user.id);
  const checkedInCount = sheet.players.filter((p) => p.checked_in).length;
  if (!opened) {
    return <p className="muted">チェックインは{formatTime(sheet.check_in_opens_at)}から始まります。</p>;
  }

  return (
    <div className="participation">
      <h3>
        チェックイン({checkedInCount}/{sheet.players.length}人)
      </h3>
      {a.error && <p className="error">{attendanceErrorMessage(a.error)}</p>}

      {sheet.me.attendance ? (
        <p>
          <span className="badge">{ATTENDANCE_LABELS[sheet.me.attendance]}</span>
        </p>
      ) : sheet.me.checked_in ? (
        <p className="success">チェックイン済みです。</p>
      ) : open ? (
        <div className="join">
          <button className="primary" disabled={a.busy} onClick={a.checkInByPosition}>
            現在地でチェックイン
          </button>
          {scanned && (
            <button className="secondary" disabled={a.busy} onClick={() => a.checkInByCode(scanned)}>
              読み取ったQRコードでチェックイン
            </button>
          )}
          <small className="muted">
            位置情報が使えないときは、チェックイン済みの参加者のQRコードをカメラで読み取ってください。
            フレンドや一緒に申し込んだ人のコードは使えません。
          </small>
        </div>
      ) : (
        <p className="muted">チェックインの受付時間は終了しました。</p>
      )}

      {sheet.me.checked_in && open && a.code && (
        <figure className="qr">
          <QRCodeSVG value={`${window.location.origin}/games/${game.id}?code=${encodeURIComponent(a.code)}`} size={168} />
          <figcaption className="muted">位置情報が使えない参加者に見せてください(30秒ごとに更新)</figcaption>
        </figure>
      )}

      {sheet.me.checked_in && inProgress && !sheet.me.left_early && (
        <p className="actions">
          途中で帰る場合:
          <button className="secondary" disabled={a.busy} onClick={() => a.leaveEarly("INJURY")}>
            けが
          </button>
          <button className="secondary" disabled={a.busy} onClick={() => a.leaveEarly("PERSONAL")}>
            都合
          </button>
        </p>
      )}

      {reviewOpen && absent.length > 0 && (
        <>
          <h3>チェックインしていない参加者</h3>
          <ul className="requests">
            {absent.map((p) => (
              <li key={p.user.id}>
                <span>
                  {p.user.nickname}
                  {p.my_answer !== null && <small>{p.my_answer ? "「来ていた」と回答済み" : "「来ていなかった」と回答済み"}</small>}
                </span>
                {p.can_answer && (
                  <span className="actions">
                    <button className="secondary" disabled={a.busy} onClick={() => a.answer(p.user.id, true)}>
                      来ていた
                    </button>
                    <button className="secondary" disabled={a.busy} onClick={() => a.answer(p.user.id, false)}>
                      来ていなかった
                    </button>
                  </span>
                )}
              </li>
            ))}
          </ul>
          <small className="muted">
            関係のない参加者2人以上が「来ていた」と回答すると出席になります。受付は{formatTime(sheet.review_closes_at)}までです。
          </small>
        </>
      )}
    </div>
  );
}
