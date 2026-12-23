import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { markBooked } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import type { GameDetail } from "../../types/api";
import { Sheet } from "../ui/Sheet";

/** For the host of a game posted as 人数が集まり次第予約: mark the venue booked, so the game is not called off. */
export function BookingAction({ game }: { game: GameDetail }) {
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
  const full = game.remaining === 0;

  return (
    <div className="card booking-notice">
      <p className="muted">
        {full ? "定員が埋まりました。会場を予約してください。" : "人数が集まったら会場を予約してください。"}
        間に合わず中止になっても、あなたの記録には残りません。
      </p>
      <button className="btn2 primary self-start" onClick={() => setAsking(true)}>
        予約完了にする
      </button>
      {asking && (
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
      )}
    </div>
  );
}
