import type { FormEvent } from "react";
import { Link, useLocation } from "react-router";
import { errorMessage } from "../api/errors";
import { useAuth } from "../hooks/useAuth";
import { useProfileEditor } from "../hooks/useProfileEditor";
import { useReferenceData } from "../hooks/useReferenceData";
import { SKILL_LEVEL_LABELS, STUDENT_TYPE_LABELS } from "../labels";
import type { MyProfile, SkillLevel, StudentType } from "../types/api";

export function ProfilePage() {
  const { user } = useAuth();
  // RequireAuth renders this page only once the user is loaded.
  return user ? <ProfileForm user={user} /> : null;
}

function ProfileForm({ user }: { user: MyProfile }) {
  const { sports, areas } = useReferenceData();
  const { draft, update, setSportLevel, save, saving } = useProfileEditor(user);
  const { logout } = useAuth();
  const welcome = (useLocation().state as { welcome?: boolean } | null)?.welcome;

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    save();
  };

  return (
    <section className="card">
      <h2>プロフィール</h2>
      {welcome && user.sports.length === 0 && (
        <p className="notice">登録ありがとうございます!プレーする種目とレベルを選ぶと、合う試合が見つかりやすくなります。</p>
      )}
      <p className="muted">{user.email}</p>
      <form className="form" onSubmit={onSubmit}>
        <label>
          ニックネーム
          <input required maxLength={50} value={draft.nickname} onChange={(e) => update({ nickname: e.target.value })} />
        </label>
        <label>
          自己紹介
          <textarea maxLength={500} rows={3} value={draft.bio} onChange={(e) => update({ bio: e.target.value })} />
        </label>
        <label>
          区分
          <select value={draft.student_type} onChange={(e) => update({ student_type: e.target.value as StudentType })}>
            {Object.entries(STUDENT_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          活動エリア
          <select value={draft.home_area} onChange={(e) => update({ home_area: e.target.value })}>
            <option value="">選択しない</option>
            {areas.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </label>

        <fieldset className="sports">
          <legend>種目とレベル</legend>
          {sports.map((s) => (
            <div key={s.code} className="sport-row">
              <span>{s.name}</span>
              <select
                aria-label={`${s.name}のレベル`}
                value={draft.sports[s.code] ?? ""}
                onChange={(e) => setSportLevel(s.code, (e.target.value || null) as SkillLevel | null)}
              >
                <option value="">しない</option>
                {Object.entries(SKILL_LEVEL_LABELS).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
          ))}
        </fieldset>

        {saving.isError && <p className="error" role="alert">{errorMessage(saving.error)}</p>}
        {saving.isSuccess && <p className="success">保存しました。</p>}
        <button className="primary" disabled={saving.isPending}>
          {saving.isPending ? "保存中…" : "保存する"}
        </button>
      </form>
      <p>
        <Link to="/friends">友達リスト・リクエスト</Link>
      </p>
      <button className="link" onClick={logout}>
        ログアウト
      </button>
    </section>
  );
}
