import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { openDm } from "../api/chat";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { SKILL_LEVEL_LABELS, STUDENT_TYPE_LABELS } from "../labels";

/** Another player's profile, with the friend and block actions. */
export function UserPage() {
  const id = Number(useParams().id);
  const { user: me } = useAuth();
  const u = useUserProfile(id);
  const navigate = useNavigate();
  const [confirmingBlock, setConfirmingBlock] = useState(false);
  const profile = u.profile.data;

  if (u.profile.isError) return <p>ユーザーが見つかりませんでした。</p>;
  if (!profile) return <p>読み込み中…</p>;
  const isMe = me?.id === profile.id;

  return (
    <section className="card">
      <h2 className="title">{profile.nickname}</h2>
      <p className="muted">
        {profile.home_area ?? "エリア未設定"}
        {(profile.student_type === "JUNIOR_HIGH" || profile.student_type === "HIGH_SCHOOL") && (
          <span className="badge">{STUDENT_TYPE_LABELS[profile.student_type]}</span>
        )}
      </p>
      {profile.bio && <p className="notes">{profile.bio}</p>}
      {profile.sports.length > 0 && (
        <p className="muted">{profile.sports.map((s) => `${s.sport}(${SKILL_LEVEL_LABELS[s.skill_level]})`).join(" · ")}</p>
      )}

      <p className="muted">
        出席 {profile.attendance.attended}回 · 無断欠席 {profile.attendance.no_show}回 · 直前キャンセル{" "}
        {profile.attendance.late_cancel}回
        {profile.attendance.attendance_rate !== null && ` · 出席率 ${Math.round(profile.attendance.attendance_rate * 100)}%`}
      </p>

      {u.error && <p className="error">操作できませんでした。もう一度お試しください。</p>}
      {isMe ? (
        <Link to="/profile">プロフィールを編集</Link>
      ) : (
        <div className="my-status">
          {profile.friendship === "FRIENDS" && (
            <p className="actions">
              <span className="badge joined">フレンド</span>
              <button
                className="primary"
                onClick={async () => navigate(`/messages/${(await openDm(id)).id}`)}
              >
                メッセージ
              </button>
              <button className="secondary" disabled={u.busy} onClick={() => u.unfriend(id)}>
                フレンド解除
              </button>
            </p>
          )}
          {profile.friendship === "NONE" && (
            <button className="primary" disabled={u.busy} onClick={() => u.request(id)}>
              フレンド申請
            </button>
          )}
          {profile.friendship === "REQUEST_SENT" && (
            <p className="actions">
              <span className="badge pending">申請中</span>
              <button className="secondary" disabled={u.busy} onClick={() => u.removeRequest(id)}>
                取り消す
              </button>
            </p>
          )}
          {profile.friendship === "REQUEST_RECEIVED" && (
            <p className="actions">
              フレンド申請が届いています。
              <button className="primary" disabled={u.busy} onClick={() => u.accept(id)}>
                承認
              </button>
              <button className="secondary" disabled={u.busy} onClick={() => u.removeRequest(id)}>
                見送る
              </button>
            </p>
          )}
          {confirmingBlock ? (
            <p className="actions">
              ブロックしますか？フレンドは解除され、相手には通知されません。
              <button className="secondary" disabled={u.busy} onClick={() => u.block(id)}>
                ブロックする
              </button>
              <button className="link" onClick={() => setConfirmingBlock(false)}>
                やめる
              </button>
            </p>
          ) : (
            <button className="link" onClick={() => setConfirmingBlock(true)}>
              このユーザーをブロック
            </button>
          )}
        </div>
      )}
    </section>
  );
}
