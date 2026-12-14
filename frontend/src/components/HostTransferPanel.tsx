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
      <div className="card warn" role="status">
        <div className="card-title">ホストの引き継ぎを依頼されています</div>
        <p className="muted">
          引き受けると、あなたがこの試合のホストになります。会場予約の引き継ぎは当事者同士で行ってください。
        </p>
        <div className="row">
          <button className="btn2 primary grow" disabled={t.busy} onClick={t.accept}>
            引き受ける
          </button>
          <button className="btn2 grow" disabled={t.busy} onClick={t.decline}>
            断る
          </button>
        </div>
      </div>
    );
  }
  if (!isHost) return null;

  return (
    <div className="stack">
      {t.failed && <p className="alert error">操作できませんでした。画面を更新してもう一度お試しください。</p>}
      {t.pending ? (
        <div className="card soft">
          <p>{t.pending.to_user.nickname}さんにホストの引き継ぎを依頼中です。</p>
          <button className="btn2 small self-start" disabled={t.busy} onClick={t.withdraw}>
            依頼を取り消す
          </button>
        </div>
      ) : choosing ? (
        <div className="card">
          <div className="card-title">ホストを引き継ぐ相手</div>
          <div className="row wrap">
            {others.map((p) => (
              <button
                key={p.id}
                className="btn2 small"
                disabled={t.busy}
                onClick={() => {
                  t.request(p.user.id);
                  setChoosing(false);
                }}
              >
                {p.user.nickname}
              </button>
            ))}
          </div>
          <p className="muted">相手が引き受けるまで、ホストはあなたのままです。</p>
          <button className="text-btn muted self-start" onClick={() => setChoosing(false)}>
            やめる
          </button>
        </div>
      ) : (
        others.length > 0 && (
          <button className="text-btn self-start" onClick={() => setChoosing(true)}>
            ホストを他の参加者に引き継ぐ
          </button>
        )
      )}
    </div>
  );
}
