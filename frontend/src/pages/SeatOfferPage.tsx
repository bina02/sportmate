import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { participationErrorMessage } from "../api/errors";
import { GameCard } from "../components/GameCard";
import { Loading, Screen, useLeave } from "../components/layout/Screen";
import { useGameDetail } from "../hooks/useGameDetail";
import { useParticipation } from "../hooks/useParticipation";
import { formatTime } from "../time";

/** "mm:ss" left until `deadline`, ticking every second; null once it has passed. */
function useCountdown(deadline: string | null | undefined): string | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!deadline) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [deadline]);
  if (!deadline) return null;
  const left = Math.max(0, Math.floor((new Date(deadline).getTime() - now) / 1000));
  if (left === 0) return null;
  return `${String(Math.floor(left / 60)).padStart(2, "0")}:${String(left % 60).padStart(2, "0")}`;
}

/** A freed seat held for a waiting player: accept it before the deadline or pass. */
export function SeatOfferPage() {
  const id = Number(useParams().id);
  const toGame = useLeave(`/games/${id}`);
  const game = useGameDetail(id);
  const p = useParticipation(id);
  const me = p.roster.data?.me;
  const left = useCountdown(me?.offer_expires_at);
  const [passed, setPassed] = useState(false);

  if (!game.data || !p.roster.data) {
    return (
      <Screen title="空き枠のお知らせ" back={`/games/${id}`}>
        {game.isError ? <p className="empty">試合が見つかりませんでした。</p> : <Loading />}
      </Screen>
    );
  }

  let content;
  if (passed) {
    content = (
      <>
        <h2 className="offer-title">今回は見送りました</h2>
        <p className="muted center">空き枠は次の方に案内されます。記録には残りません。</p>
        <Link to="/" className="btn2 block">
          ほかの試合を探す
        </Link>
      </>
    );
  } else if (me?.status === "JOINED") {
    content = (
      <>
        <h2 className="offer-title">参加が確定しました</h2>
        <p className="muted center">試合のチャットで参加者と連絡が取れます。</p>
        <GameCard game={game.data} />
        <button type="button" className="btn" onClick={toGame}>
          試合の詳細へ
        </button>
      </>
    );
  } else if (me?.offer_expires_at && left) {
    content = (
      <>
        <h2 className="offer-title">空きが出ました</h2>
        <p className="muted center">
          {me.waitlist_position ? `キャンセル待ち${me.waitlist_position}番` : "キャンセル待ち"}のあなたに先に案内しています
        </p>
        <p className="countdown" aria-live="polite" aria-label={`残り時間 ${left}`}>
          {left}
        </p>
        <p className="muted center">{formatTime(me.offer_expires_at)}までに承諾してください。開始が近いほど承諾期限は短くなります。</p>
        <GameCard game={game.data} />
        {p.error && (
          <p className="alert error" role="alert">
            {participationErrorMessage(p.error)}
          </p>
        )}
        <button className="btn warn" disabled={p.busy} onClick={p.acceptOffer}>
          承諾して参加確定
        </button>
        <button className="btn2 block" disabled={p.busy} onClick={() => p.leave(() => setPassed(true))}>
          今回は見送る
        </button>
        <p className="muted center">承諾しないと次の人に回ります。見送っても記録は残りません。</p>
      </>
    );
  } else {
    content = (
      <>
        <h2 className="offer-title">この空き枠の受付は終了しました</h2>
        <p className="muted center">
          {me?.status === "WAITLISTED" ? "期限を過ぎたため、次の方に案内されました。" : "この枠はすでに他の方に案内されています。"}
        </p>
        <GameCard game={game.data} />
        <button type="button" className="btn2 block" onClick={toGame}>
          試合の詳細へ
        </button>
      </>
    );
  }

  return (
    <Screen title="空き枠のお知らせ" back={`/games/${id}`} bodyClassName="centered">
      {content}
    </Screen>
  );
}
