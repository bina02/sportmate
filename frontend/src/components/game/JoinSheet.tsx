import { useState } from "react";
import { participationErrorMessage } from "../../api/errors";
import type { useParticipation } from "../../hooks/useParticipation";
import type { GameDetail, Member } from "../../types/api";
import { Avatar } from "../ui/Avatar";
import { Sheet } from "../ui/Sheet";

type Props = {
  game: GameDetail;
  p: ReturnType<typeof useParticipation>;
  /** Friends who are not in the game already. */
  friends: Member[];
  onClose: () => void;
};

/** Apply for a game, alone or with friends (up to half the roster, at most three friends). */
export function JoinSheet({ game, p, friends, onClose }: Props) {
  // Applying to a game with a blocked user in it takes one extra confirmation.
  const [acknowledged, setAcknowledged] = useState(!game.blocked_user_joined);
  const people = 1 + p.companionIds.length;
  const canBringFriends = friends.length > 0 && p.maxCompanions > 0;
  const fits = game.remaining >= people;
  const busyIds = new Set(p.busyFriends.map((f) => f.id));
  const close = () => {
    p.resetJoin();
    onClose();
  };

  return (
    <Sheet title={canBringFriends ? "一緒に行く友達を選ぶ" : "参加を申し込む"} onClose={close}>
      {!game.allow_companions && friends.length > 0 && (
        <p className="muted">この試合はホストの設定により、1人ずつの申し込みのみです。</p>
      )}
      {canBringFriends && (
        <>
          <p className="muted">
            アプリに登録済みのフレンドを最大{p.maxCompanions}人まで一緒に申し込めます(1組{game.max_group_size}人まで)。
          </p>
          <div className="stack tight">
            {friends.map((f) => {
              const busy = busyIds.has(f.id);
              const checked = p.companionIds.includes(f.id);
              const limit = !checked && p.companionIds.length >= p.maxCompanions;
              return (
                <label key={f.id} className={busy ? "check disabled" : "check"}>
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={limit || (busy && !checked)}
                    onChange={() => p.toggleCompanion(f.id)}
                  />
                  <Avatar person={f} />
                  <span className="grow">
                    {f.nickname}
                    {busy && <span className="muted">・同じ時間に別の試合の予定あり</span>}
                  </span>
                </label>
              );
            })}
          </div>
        </>
      )}

      <div className="card soft">
        <div className="card-title">
          {p.companionIds.length > 0 ? `自分 + 友達${p.companionIds.length}人 = ${people}枠` : "自分の1枠"}
        </div>
        <p className="muted">
          {!fits
            ? `空き枠(残り${game.remaining})が足りないため、${people > 1 ? "グループ全体で" : ""}キャンセル待ちの順番を1つ受け取ります。空きが出ると順番に案内します。`
            : game.join_policy === "APPROVAL"
              ? "承認制の試合です。ホストが承認すると参加が確定します。"
              : "申し込むとすぐに参加が確定します。"}
          {p.companionIds.length > 0 &&
            "友達には通知が届きます。30分以内に友達が参加を確認すると確定し、確認がなければ友達の枠は自動で解放されます。"}
        </p>
      </div>

      {p.busyFriends.length > 0 ? (
        <div className="alert error" role="alert">
          {p.busyFriends.map((f) => f.nickname).join("、")}さんは同じ時間帯に別の試合の予定があります。
        </div>
      ) : (
        p.error && (
          <p className="alert error" role="alert">
            {participationErrorMessage(p.error)}
          </p>
        )
      )}

      {!acknowledged ? (
        <div className="card warn">
          <div className="card-title">ブロックしたユーザーが参加しています</div>
          <p className="muted">それでも申し込みますか?</p>
          <button className="btn2 block" onClick={() => setAcknowledged(true)}>
            確認して進む
          </button>
        </div>
      ) : p.busyFriends.length > 0 ? (
        <button className="btn" disabled={p.busy} onClick={() => p.joinWithoutBusyFriends(close)}>
          {p.busyFriends.length === p.companionIds.length
            ? "自分だけで申し込む"
            : `${p.busyFriends.map((f) => f.nickname).join("、")}さんを外して申し込む`}
        </button>
      ) : (
        <button className="btn" disabled={p.busy} onClick={() => p.join(close)}>
          {p.busy ? "申し込み中…" : joinLabel(game, people, fits)}
        </button>
      )}
    </Sheet>
  );
}

function joinLabel(game: GameDetail, people: number, fits: boolean): string {
  if (!fits) return people > 1 ? `${people}人でキャンセル待ちに登録` : "キャンセル待ちに登録";
  if (game.join_policy === "APPROVAL") return people > 1 ? `${people}人で参加を申し込む` : "参加を申し込む";
  return people > 1 ? `${people}枠で申し込む` : "参加する";
}
