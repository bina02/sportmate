import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { urgentCallErrorMessage } from "../../api/errors";
import { useAuth } from "../../hooks/useAuth";
import { useUrgentCall } from "../../hooks/useUrgentCall";
import { usePhoneGate } from "../../phone/PhoneVerification";
import { formatTime } from "../../time";
import type { GameDetail } from "../../types/api";

/**
 * 急募: while a game is being played, the host calls for substitutes for the players
 * who did not come or had to leave, and anyone who can get there takes the seat.
 * Renders nothing outside the game's hours.
 */
export function UrgentCall({ game, isHost, seated }: { game: GameDetail; isHost: boolean; seated: boolean }) {
  const { user } = useAuth();
  const u = useUrgentCall(game);
  const state = u.state;
  if (!state) return null;
  const error = u.error ? (
    <p className="alert error" role="alert">
      {urgentCallErrorMessage(u.error)}
    </p>
  ) : null;

  if (isHost) return <HostCall game={game} u={u} error={error} />;
  if (!state.is_open) return error;
  // Players already in the game only see that the host is looking for someone.
  if (seated) return <p className="alert info">ホストが急募中です(あと{state.seats_left}人)。</p>;
  return <Invitation game={game} u={u} signedIn={!!user} error={error} />;
}

type Call = ReturnType<typeof useUrgentCall>;

function HostCall({ game, u, error }: { game: GameDetail; u: Call; error: React.ReactNode }) {
  const state = u.state!;
  const most = Math.min(state.vacancies, 5);
  const [seats, setSeats] = useState(1);
  const wanted = Math.min(seats, Math.max(most, 1));

  if (state.is_open && state.call) {
    return (
      <div className="card warn urgent-call">
        <div className="row between">
          <div className="card-title">急募中</div>
          <span className="tag warn">
            {state.call.filled} / {state.call.seats}人 決定
          </span>
        </div>
        <p className="muted">
          キャンセル待ちの方と、近くのプレイヤー（{game.sport.name}をする人を優先）に通知し、「さがす」にも載せました。先着順で決まり、{formatTime(state.call.closes_at)}
          に締め切ります。来た人は会場でチェックインします。
        </p>
        {error}
        <button className="btn2 block" disabled={u.busy} onClick={u.close}>
          急募を締め切る
        </button>
      </div>
    );
  }
  if (!state.can_open) {
    // Someone accepted and is on the way, or there is nothing to fill.
    if (state.call?.status === "FILLED" && state.vacancies === 0) {
      return <p className="alert success">急募で{state.call.filled}人が決まりました。会場に着いたらチェックインしてもらってください。</p>;
    }
    if (state.vacancies > 0 && state.calls_left === 0) {
      return <p className="alert info">この試合の急募は3回までです。</p>;
    }
    return error;
  }
  return (
    <div className="card warn urgent-call">
      <div className="card-title">欠員が{state.vacancies}人います</div>
      <p className="muted">
        来ていない人・途中で帰った人の代わりを、今から募集できます。キャンセル待ちの方と近くのプレイヤー（{game.sport.name}
        をする人を優先）に通知が届き、「さがす」にも載ります。先着順で決まります。
      </p>
      {most > 1 && (
        <div className="row">
          <button className="btn2 small" aria-label="募集人数を減らす" disabled={wanted <= 1} onClick={() => setSeats(wanted - 1)}>
            −
          </button>
          <span className="grow center strong" aria-live="polite">
            {wanted}人
          </span>
          <button className="btn2 small" aria-label="募集人数を増やす" disabled={wanted >= most} onClick={() => setSeats(wanted + 1)}>
            ＋
          </button>
        </div>
      )}
      {error}
      <button className="btn" disabled={u.busy} onClick={() => u.open(wanted)}>
        {wanted}人を急募する
      </button>
    </div>
  );
}

function Invitation({ game, u, signedIn, error }: { game: GameDetail; u: Call; signedIn: boolean; error: React.ReactNode }) {
  const state = u.state!;
  const navigate = useNavigate();
  const location = useLocation();
  const { requireVerifiedPhone } = usePhoneGate();
  return (
    <div className="card warn urgent-call">
      <div className="row between">
        <div className="card-title">急募中・今すぐ参加できます</div>
        <span className="tag warn">あと{state.seats_left}人</span>
      </div>
      <p className="muted">
        開催中の試合に欠員が出ました。試合は{formatTime(game.ends_at)}まで。先着順で参加が確定し、会場に着いたらチェックインします。
        参加を決めて来なかった場合は無断欠席になります。
      </p>
      {error}
      {signedIn ? (
        <button
          className="btn"
          disabled={u.busy || !state.can_accept}
          onClick={() => requireVerifiedPhone(() => u.accept(() => navigate(`/games/${game.id}/check-in`)))}
        >
          {state.can_accept ? "今すぐ参加する" : "この試合には参加できません"}
        </button>
      ) : (
        <Link to="/login" state={{ from: location.pathname }} className="btn">
          ログインして参加する
        </Link>
      )}
    </div>
  );
}
