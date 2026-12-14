import { useState } from "react";
import { Link, useLocation } from "react-router";
import { CheckInPanel } from "./CheckInPanel";
import { HostTransferPanel } from "./HostTransferPanel";
import { participationErrorMessage } from "../api/errors";
import { useAuth } from "../hooks/useAuth";
import { MAX_COMPANIONS, useParticipation } from "../hooks/useParticipation";
import { PARTICIPATION_STATUS_LABELS } from "../labels";
import { formatTime } from "../time";
import type { GameDetail, Participation } from "../types/api";

/** Join / leave controls, the roster, and the host's request inbox for one game. */
export function ParticipationPanel({ game }: { game: GameDetail }) {
  const { user } = useAuth();
  const location = useLocation();
  const p = useParticipation(game.id);
  // Applying to a game with a blocked user in it takes one extra confirmation.
  const [acknowledged, setAcknowledged] = useState(false);
  const roster = p.roster.data;
  if (!roster) return null;

  const isHost = user?.id === game.host.id;
  const open = (game.status === "OPEN" || game.status === "CONFIRMED") && new Date(game.starts_at) > new Date();
  const me = roster.me;
  const inGame = new Set(roster.joined.map((x) => x.user.id));
  const friends = p.friends.filter((f) => !inGame.has(f.id));

  return (
    <div className="participation">
      {p.busyFriends.length > 0 ? (
        <div className="error" role="alert">
          <p>{p.busyFriends.map((f) => f.nickname).join("、")}さんは同じ時間帯に別の試合の予定があります。</p>
          <button className="secondary" disabled={p.busy} onClick={p.joinWithoutBusyFriends}>
            {p.busyFriends.length === p.companionIds.length
              ? "自分だけで申し込む"
              : `${p.busyFriends.map((f) => f.nickname).join("、")}さんを外して申し込む`}
          </button>
        </div>
      ) : (
        p.error && <p className="error">{participationErrorMessage(p.error)}</p>
      )}

      {!user ? (
        open && (
          <p>
            <Link to="/login" state={{ from: location.pathname }}>
              ログイン
            </Link>
            すると参加できます。
          </p>
        )
      ) : isHost ? (
        <p className="notice">あなたはこの試合のホストです。</p>
      ) : me ? (
        <MyStatus
          me={me}
          group={roster.my_group}
          open={open}
          busy={p.busy}
          onLeave={p.leave}
          onAccept={p.acceptOffer}
        />
      ) : open ? (
        <div className="join">
          {friends.length > 0 && (
            <fieldset className="group">
              <legend>フレンドと一緒に申し込む(最大{MAX_COMPANIONS}人)</legend>
              {friends.map((f) => (
                <label key={f.id} className="check">
                  <input
                    type="checkbox"
                    checked={p.companionIds.includes(f.id)}
                    disabled={!p.companionIds.includes(f.id) && p.companionIds.length >= MAX_COMPANIONS}
                    onChange={() => p.toggleCompanion(f.id)}
                  />
                  {f.nickname}
                </label>
              ))}
              <small className="muted">全員の枠が空いていれば全員参加、足りなければ全員でキャンセル待ちになります。</small>
            </fieldset>
          )}
          {game.blocked_user_joined && !acknowledged ? (
            <div className="notice">
              <p>ブロックしたユーザーがこの試合に参加しています。それでも申し込みますか？</p>
              <button className="secondary" onClick={() => setAcknowledged(true)}>
                確認して進む
              </button>
            </div>
          ) : (
            <button className="primary" disabled={p.busy} onClick={p.join}>
              {joinLabel(game, 1 + p.companionIds.length)}
            </button>
          )}
        </div>
      ) : (
        <p className="muted">この試合は受付を終了しました。</p>
      )}

      {me?.status === "JOINED" && (
        <p>
          <Link to={`/games/${game.id}/chat`}>参加者チャットを開く</Link>
        </p>
      )}
      <HostTransferPanel game={game} joined={roster.joined} open={open} />
      <CheckInPanel game={game} seated={me?.status === "JOINED"} />

      <h3>参加者({roster.joined.length}人)</h3>
      <ul className="members">
        {roster.joined.map((x) => (
          <li key={x.id}>
            {user ? <Link to={`/users/${x.user.id}`}>{x.user.nickname}</Link> : x.user.nickname}
            {x.user.id === game.host.id && <span className="badge">ホスト</span>}
          </li>
        ))}
      </ul>
      {(roster.waitlist_count > 0 || roster.pending_count > 0) && (
        <p className="muted">
          {roster.waitlist_count > 0 && `キャンセル待ち ${roster.waitlist_count}人`}
          {roster.waitlist_count > 0 && roster.pending_count > 0 && " · "}
          {roster.pending_count > 0 && `承認待ち ${roster.pending_count}人`}
        </p>
      )}

      {isHost && roster.pending && roster.pending.length > 0 && (
        <>
          <h3>参加申し込み</h3>
          <ul className="requests">
            {groupRequests(roster.pending).map((members) => (
              <li key={members[0].id}>
                <span>
                  {members.map((m) => m.user.nickname).join("、")}
                  {members.length > 1 && <small>{members.length}人で申し込み</small>}
                </span>
                <span className="actions">
                  <button className="primary" disabled={!open || p.busy} onClick={() => p.approve(members[0].id)}>
                    承認
                  </button>
                  <button className="secondary" disabled={!open || p.busy} onClick={() => p.reject(members[0].id)}>
                    見送る
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}

      {isHost && roster.waitlist && roster.waitlist.length > 0 && (
        <>
          <h3>キャンセル待ち</h3>
          <ol className="members">
            {groupRequests(roster.waitlist).map((members) => (
              <li key={members[0].id}>
                {members.map((m) => m.user.nickname).join("、")}
                {members.some((m) => m.offer_expires_at) && <span className="badge">枠を案内中</span>}
                {/* Approval games have no automatic order: the host picks who gets a free seat. */}
                {game.join_policy === "APPROVAL" && open && game.remaining >= members.length && (
                  <button className="secondary" disabled={p.busy} onClick={() => p.approve(members[0].id)}>
                    承認
                  </button>
                )}
              </li>
            ))}
          </ol>
        </>
      )}
    </div>
  );
}

function MyStatus(props: {
  me: Participation;
  group: Participation[];
  open: boolean;
  busy: boolean;
  onLeave: () => void;
  onAccept: () => void;
}) {
  const { me, group, open, busy, onLeave, onAccept } = props;
  const [confirming, setConfirming] = useState(false);
  const others = group.filter((m) => m.id !== me.id);

  return (
    <div className="my-status">
      <p>
        <span className={`badge ${me.status.toLowerCase()}`}>{PARTICIPATION_STATUS_LABELS[me.status]}</span>
        {me.status === "WAITLISTED" && me.waitlist_position && ` ${me.waitlist_position}番目`}
        {me.status === "PENDING" && " ホストの承認をお待ちください。"}
      </p>
      {me.offer_expires_at && (
        <div className="notice offer" role="status">
          <p>
            <strong>空きが出ました。</strong>
            {formatTime(me.offer_expires_at)}までに参加を確定してください。時間を過ぎると次の方に案内されます。
          </p>
          <button className="primary" disabled={busy} onClick={onAccept}>
            参加を確定する
          </button>
        </div>
      )}
      {others.length > 0 && (
        <p className="muted">一緒に申し込み: {others.map((m) => m.user.nickname).join("、")}</p>
      )}
      {open &&
        (confirming ? (
          <p className="actions">
            {me.status === "JOINED" ? "参加をキャンセルしますか？" : "申し込みを取り消しますか？"}
            <button className="secondary" disabled={busy} onClick={onLeave}>
              はい
            </button>
            <button className="link" onClick={() => setConfirming(false)}>
              やめる
            </button>
          </p>
        ) : (
          <button className="secondary" onClick={() => setConfirming(true)}>
            {me.status === "JOINED" ? "参加をキャンセル" : me.offer_expires_at ? "今回は見送る" : "申し込みを取り消す"}
          </button>
        ))}
      {others.length > 0 && <small className="muted">キャンセルしても、一緒に申し込んだフレンドの参加はそのままです。</small>}
    </div>
  );
}

function joinLabel(game: GameDetail, people: number): string {
  const fits = game.remaining >= people;
  if (!fits) return "キャンセル待ちに登録";
  return game.join_policy === "APPROVAL" ? "参加を申し込む" : "参加する";
}

/** People who applied together are answered together, so show them as one row. */
function groupRequests(rows: Participation[]): Participation[][] {
  const groups = new Map<string, Participation[]>();
  for (const row of rows) {
    const key = row.group_id ?? `single-${row.id}`;
    groups.set(key, [...(groups.get(key) ?? []), row]);
  }
  return [...groups.values()];
}
