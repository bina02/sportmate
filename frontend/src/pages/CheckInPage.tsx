import { QRCodeSVG } from "qrcode.react";
import { useState } from "react";
import { useParams, useSearchParams } from "react-router";
import { attendanceErrorMessage } from "../api/errors";
import { Loading, Screen, useLeave } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { useAttendance } from "../hooks/useAttendance";
import { useAuth } from "../hooks/useAuth";
import { useGameDetail } from "../hooks/useGameDetail";
import { useParticipation } from "../hooks/useParticipation";
import { ATTENDANCE_LABELS } from "../labels";
import { formatTime, formatTimeRange } from "../time";
import type { AttendanceSheet, GameDetail } from "../types/api";

/**
 * Check-in for a seated player: by position, or by scanning the code another player
 * shows. The code is a link back to this screen, so any phone camera can scan it.
 */
export function CheckInPage() {
  const id = Number(useParams().id);
  const toGame = useLeave(`/games/${id}`);
  const { user } = useAuth();
  const game = useGameDetail(id);
  const roster = useParticipation(id).roster;
  const seated = roster.data?.me?.status === "JOINED";
  const a = useAttendance(id, seated);

  let content;
  if (game.isError) content = <p className="empty">試合が見つかりませんでした。</p>;
  else if (!game.data || !roster.data) content = <Loading />;
  else if (!seated || !user) {
    content = (
      <div className="empty">
        <p>チェックインできるのは、この試合に参加が確定している人だけです。</p>
        <button type="button" className="btn2" onClick={toGame}>
          試合の詳細へ
        </button>
      </div>
    );
  } else if (game.data.status === "CANCELLED") content = <p className="empty">この試合は中止になりました。</p>;
  else if (!a.sheet) content = <Loading />;
  else content = <CheckIn game={game.data} sheet={a.sheet} a={a} />;

  return (
    <Screen title="チェックイン" back={`/games/${id}`}>
      {content}
    </Screen>
  );
}

function CheckIn({ game, sheet, a }: { game: GameDetail; sheet: AttendanceSheet; a: ReturnType<typeof useAttendance> }) {
  const [params] = useSearchParams();
  const scanned = params.get("code");
  const [showRoster, setShowRoster] = useState(false);
  const [leaving, setLeaving] = useState(false);

  const now = new Date();
  const opened = now >= new Date(sheet.check_in_opens_at);
  const open = opened && now <= new Date(sheet.check_in_closes_at);
  const started = now >= new Date(game.starts_at);
  const inProgress = started && now <= new Date(game.ends_at);
  const reviewOpen = started && now <= new Date(sheet.review_closes_at) && game.status !== "FINISHED";
  const absent = sheet.players.filter((p) => !p.checked_in && p.user.id !== sheet.me.user.id);
  const checkedIn = sheet.players.filter((p) => p.checked_in).length;
  // Guests have no account and cannot check in: the host says whether they came.
  const isHost = game.host.id === sheet.me.user.id;
  const withGuests = sheet.players.filter((p) => p.guest_count > 0);

  return (
    <>
      <div>
        <div className="strong">{game.title}</div>
        <div className="muted">
          チェックイン可能時間 {formatTimeRange(sheet.check_in_opens_at, sheet.check_in_closes_at)}・{game.place_name}
        </div>
      </div>

      {a.error && (
        <p className="alert error" role="alert">
          {attendanceErrorMessage(a.error)}
        </p>
      )}

      {sheet.me.attendance ? (
        <div className="card accent">
          <div className="card-title">出席結果: {ATTENDANCE_LABELS[sheet.me.attendance]}</div>
        </div>
      ) : sheet.me.checked_in ? (
        <div className="card accent">
          <div className="card-title">チェックイン済みです</div>
          {open && a.code && <p className="muted">位置情報が使えない参加者には、下のQRコードを見せてください。</p>}
        </div>
      ) : !opened ? (
        <div className="card soft">
          <div className="card-title">チェックインは{formatTime(sheet.check_in_opens_at)}から始まります</div>
          <p className="muted">試合開始の30分前から、開始30分後まで受け付けます。会場に着いたらこの画面を開いてください。</p>
        </div>
      ) : open ? (
        <>
          <div className="card soft">
            <div className="card-title">会場に着いたらチェックイン</div>
            <p className="muted">会場から一定の範囲内にいるかを位置情報で確認します。GPSの誤差の分だけ範囲を広げて判定します。</p>
          </div>
          <button className="btn" disabled={a.busy} onClick={a.checkInByPosition}>
            {a.busy ? "確認中…" : "位置情報でチェックイン"}
          </button>
          {scanned ? (
            <button className="btn2 block" disabled={a.busy} onClick={() => a.checkInByCode(scanned)}>
              読み取ったQRコードでチェックイン
            </button>
          ) : (
            <div className="card">
              <div className="card-title">GPSがつかめませんか?</div>
              <p className="muted">
                チェックイン済みの他の参加者のQRコードを、スマホのカメラで読み取ってください。友達や一緒に申し込んだ人のコードは使えません。
              </p>
            </div>
          )}
        </>
      ) : (
        <div className="card soft">
          <div className="card-title">チェックインの受付は終了しました</div>
        </div>
      )}

      {sheet.me.checked_in && open && a.code && (
        <figure className="qr-box">
          <QRCodeSVG value={`${window.location.origin}/games/${game.id}/check-in?code=${encodeURIComponent(a.code)}`} size={184} />
          <figcaption className="muted">30秒ごとに更新されます</figcaption>
        </figure>
      )}

      <div className="row between">
        <span className="muted">
          チェックイン済み {checkedIn} / {sheet.players.length}人
        </span>
        <button className="text-btn" onClick={() => setShowRoster((v) => !v)} aria-expanded={showRoster}>
          {showRoster ? "名簿を閉じる" : "名簿を見る"}
        </button>
      </div>
      {showRoster && (
        <ul className="list">
          {sheet.players.map((p) => (
            <li key={p.user.id} className="list-row">
              <Avatar person={p.user} />
              <span className="grow">
                {p.user.nickname}
                {p.guest_count > 0 && <span className="muted"> +{p.guest_count}</span>}
              </span>
              {p.checked_in ? <span className="tag">チェックイン済み</span> : <span className="tag gray">未</span>}
            </li>
          ))}
        </ul>
      )}

      {isHost && reviewOpen && withGuests.length > 0 && (
        <section className="stack">
          <h2 className="section-title">同行者の出席</h2>
          <p className="muted">
            同行者はチェックインできません。来なかったときは、連れてきた人の無断欠席として記録されます。
            {formatTime(sheet.review_closes_at)}まで変更できます。
          </p>
          {withGuests.map((p) => (
            <div key={p.user.id} className="card">
              <div className="row">
                <Avatar person={p.user} />
                <span className="grow strong">
                  {p.user.nickname} +{p.guest_count}
                </span>
                {p.guests_no_show && <span className="tag gray">来なかったと報告済み</span>}
              </div>
              <div className="row">
                <button className="btn2 grow" disabled={a.busy || !p.guests_no_show} onClick={() => a.reportGuests(p.user.id, true)}>
                  全員来た
                </button>
                <button className="btn2 grow" disabled={a.busy || p.guests_no_show} onClick={() => a.reportGuests(p.user.id, false)}>
                  来なかった人がいる
                </button>
              </div>
            </div>
          ))}
        </section>
      )}

      {reviewOpen && absent.length > 0 && (
        <section className="stack">
          <h2 className="section-title">チェックインしていない参加者</h2>
          <p className="muted">
            来ていたかどうか教えてください。関係のない参加者2人以上が「来ていた」と答えると出席になります。受付は
            {formatTime(sheet.review_closes_at)}までです。
          </p>
          {absent.map((p) => (
            <div key={p.user.id} className="card">
              <div className="row">
                <Avatar person={p.user} />
                <span className="grow strong">{p.user.nickname}</span>
                {p.my_answer !== null && <span className="tag gray">{p.my_answer ? "来ていたと回答" : "来ていなかったと回答"}</span>}
              </div>
              {p.can_answer && (
                <div className="row">
                  <button className="btn2 grow" disabled={a.busy} onClick={() => a.answer(p.user.id, true)}>
                    来ていた
                  </button>
                  <button className="btn2 grow" disabled={a.busy} onClick={() => a.answer(p.user.id, false)}>
                    来ていなかった
                  </button>
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      {sheet.me.checked_in && inProgress && !sheet.me.left_early && (
        <div className="leave">
          {leaving ? (
            <div className="card warn">
              <div className="card-title">途中で帰る理由</div>
              <p className="muted">途中離脱を記録すると、出席として扱われます。</p>
              <div className="row">
                <button className="btn2 grow" disabled={a.busy} onClick={() => a.leaveEarly("INJURY")}>
                  ケガ
                </button>
                <button className="btn2 grow" disabled={a.busy} onClick={() => a.leaveEarly("PERSONAL")}>
                  個人の事情
                </button>
              </div>
              <button className="text-btn muted self-start" onClick={() => setLeaving(false)}>
                やめる
              </button>
            </div>
          ) : (
            <button className="btn2 block danger" onClick={() => setLeaving(true)}>
              試合中に途中離脱(ケガ・個人の事情)
            </button>
          )}
        </div>
      )}
      {sheet.me.left_early && <p className="muted center">途中離脱を記録しました。</p>}
    </>
  );
}
