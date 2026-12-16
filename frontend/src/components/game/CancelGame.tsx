import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { cancelGame } from "../../api/games";
import { gameKey } from "../../hooks/useGameDetail";
import { myGamesKey } from "../../hooks/useMyGames";
import type { GameDetail } from "../../types/api";
import { Sheet } from "../ui/Sheet";

/** Within this long before the start, calling off counts as a late cancellation for the host. */
const LATE_CANCEL_WITHIN_MS = 3 * 3_600_000;

/** The host calls their game off, with a note that goes to everyone in it. */
export function CancelGame({ game }: { game: GameDetail }) {
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState("");
  const queryClient = useQueryClient();
  const cancel = useMutation({
    mutationFn: () => cancelGame(game.id, note),
    onSuccess: () => setAsking(false),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: gameKey(game.id) });
      queryClient.invalidateQueries({ queryKey: myGamesKey });
      queryClient.invalidateQueries({ queryKey: ["games"] });
    },
  });
  const late = new Date(game.starts_at).getTime() - Date.now() <= LATE_CANCEL_WITHIN_MS;

  return (
    <>
      <button className="text-btn danger self-start" onClick={() => setAsking(true)}>
        この試合を中止する
      </button>
      {asking && (
        <Sheet title="試合を中止しますか?" onClose={() => setAsking(false)}>
          <p className="muted">参加者・キャンセル待ちの方全員に中止のお知らせが届きます。中止した試合は元に戻せません。</p>
          {late && (
            <p className="alert error">
              開始3時間前を過ぎているため、あなたの記録に「直前キャンセル」が1回つきます。続けられる場合は、ホストの引き継ぎもご検討ください。
            </p>
          )}
          <label className="field">
            参加者へのメッセージ(任意)
            <textarea
              className="textarea"
              maxLength={200}
              rows={3}
              placeholder="例: 雨のため中止します。またよろしくお願いします!"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          {cancel.isError && <p className="alert error">中止できませんでした。画面を更新してもう一度お試しください。</p>}
          <div className="row">
            <button className="btn danger grow" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
              中止する
            </button>
            <button className="btn2 grow" onClick={() => setAsking(false)}>
              やめる
            </button>
          </div>
        </Sheet>
      )}
    </>
  );
}
