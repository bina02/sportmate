import { useState } from "react";
import { useAuth } from "../hooks/useAuth";
import { useHostTransfer } from "../hooks/useHostTransfer";
import type { GameDetail, Participation } from "../types/api";

/** The host hands the game to a seated player; that player accepts or declines. */
export function HostTransferPanel({ game, joined, open }: { game: GameDetail; joined: Participation[]; open: boolean }) {
  const { user } = useAuth();
  const seated = joined.some((p) => p.user.id === user?.id);
  const t = useHostTransfer(game.id, seated && open);
  const [choosing, setChoosing] = useState(false);
  if (!user || !seated || !open) return null;

  const isHost = user.id === game.host.id;
  const others = joined.filter((p) => p.user.id !== user.id);

  if (t.pending && t.pending.to_user.id === user.id) {
    return (
      <div className="notice offer" role="status">
        <p>
          <strong>ホストの引き継ぎを依頼されています。</strong>
          引き受けると、あなたがこの試合のホストになります。会場予約の引き継ぎは当事者同士で行ってください。
        </p>
        <p className="actions">
          <button className="primary" disabled={t.busy} onClick={t.accept}>
            引き受ける
          </button>
          <button className="secondary" disabled={t.busy} onClick={t.decline}>
            断る
          </button>
        </p>
      </div>
    );
  }
  if (!isHost) return null;

  return (
    <div className="my-status">
      {t.failed && <p className="error">操作できませんでした。画面を更新してもう一度お試しください。</p>}
      {t.pending ? (
        <p className="actions">
          {t.pending.to_user.nickname}さんにホストの引き継ぎを依頼中です。
          <button className="secondary" disabled={t.busy} onClick={t.withdraw}>
            取り消す
          </button>
        </p>
      ) : choosing ? (
        <fieldset className="group">
          <legend>ホストを引き継ぐ相手</legend>
          {others.map((p) => (
            <button
              key={p.id}
              className="secondary"
              disabled={t.busy}
              onClick={() => {
                t.request(p.user.id);
                setChoosing(false);
              }}
            >
              {p.user.nickname}
            </button>
          ))}
          <button className="link" onClick={() => setChoosing(false)}>
            やめる
          </button>
          <small className="muted">相手が引き受けるまで、ホストはあなたのままです。</small>
        </fieldset>
      ) : (
        others.length > 0 && (
          <button className="link" onClick={() => setChoosing(true)}>
            ホストを他の参加者に引き継ぐ
          </button>
        )
      )}
    </div>
  );
}
