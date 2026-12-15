import { useState } from "react";

type Props = { nickname: string; busy: boolean; onRemove: () => void };

/**
 * The host's way to take a player out of the game. Asks once before acting: the player
 * cannot apply to this game again, and their seat goes to the next in line.
 */
export function RemovePlayer({ nickname, busy, onRemove }: Props) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <button className="text-btn muted" onClick={() => setAsking(true)} aria-label={`${nickname}さんを外す`}>
        外す
      </button>
    );
  }
  return (
    <div className="remove-confirm" role="group" aria-label={`${nickname}さんを外す確認`}>
      <p className="muted">
        {nickname}さんをこの試合から外しますか?この試合には再度申し込めなくなり、空いた枠はキャンセル待ちの方に案内されます。
      </p>
      <div className="row">
        <button className="btn2 small danger" disabled={busy} onClick={onRemove}>
          外す
        </button>
        <button className="btn2 small" onClick={() => setAsking(false)}>
          やめる
        </button>
      </div>
    </div>
  );
}
