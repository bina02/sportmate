import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { markBooked } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import { bookingDeadline, formatDayTime } from "../../time";
import type { GameDetail } from "../../types/api";
import { Sheet } from "../ui/Sheet";

/**
 * A game posted as 人数が集まり次第予約 whose venue is not booked yet: everyone sees
 * that, and until when; the host marks it booked here. `actionOnly`: just the host's
 * button and its sheet, for a card that already says what is waiting (GameProgress).
 */
export function BookingNotice({ game, isHost, actionOnly }: { game: GameDetail; isHost: boolean; actionOnly?: boolean }) {
  const [asking, setAsking] = useState(false);
  const [courtNo, setCourtNo] = useState(game.court_no ?? "");
  const queryClient = useQueryClient();
  const book = useMutation({
    mutationFn: () => markBooked(game.id, courtNo),
    onSuccess: (updated) => {
      queryClient.setQueryData(gameKey(game.id), updated);
      setAsking(false);
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: gameKey(game.id) });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      queryClient.invalidateQueries({ queryKey: ["games"] });
    },
  });
  const deadline = formatDayTime(bookingDeadline(game.starts_at));
  const full = game.remaining === 0;

  const sheet = asking && (
    <Sheet title="会場の予約は完了しましたか?" onClose={() => setAsking(false)}>
      <p className="muted">参加者に「予約済み」と表示され、自動中止の対象から外れます。</p>
      <label className="field">
        コート番号(任意)
        <input className="input" maxLength={20} value={courtNo} onChange={(e) => setCourtNo(e.target.value)} />
      </label>
      {book.isError && <p className="alert error">更新できませんでした。画面を更新してもう一度お試しください。</p>}
      <div className="row">
        <button className="btn grow" disabled={book.isPending} onClick={() => book.mutate()}>
          予約完了にする
        </button>
        <button className="btn2 grow" onClick={() => setAsking(false)}>
          やめる
        </button>
      </div>
    </Sheet>
  );
  if (actionOnly) {
    if (!isHost) return null;
    return (
      <>
        <p className="muted small">
          {full ? "定員が埋まりました。会場を予約してください。" : "人数が集まったら会場を予約してください。"}
          予約してもあなたの記録には影響しません。
        </p>
        <button className="btn2 primary self-start" onClick={() => setAsking(true)}>
          予約完了にする
        </button>
        {sheet}
      </>
    );
  }

  return (
    <div className="card warn booking-notice">
      <div className="card-title">会場はまだ予約されていません</div>
      {isHost ? (
        <p className="muted">
          {full ? "定員が埋まりました。会場を予約してください。" : "人数が集まったら会場を予約してください。"}
          {deadline}までに「予約完了」にしないと、試合は自動で中止になります(あなたの記録には残りません)。
        </p>
      ) : (
        <p className="muted">
          人数が集まり次第、ホストが予約します。{deadline}までに予約が完了しない場合、この試合は中止になりお知らせが届きます。
        </p>
      )}
      {isHost && (
        <button className="btn self-start" onClick={() => setAsking(true)}>
          予約完了にする
        </button>
      )}
      {sheet}
    </div>
  );
}
