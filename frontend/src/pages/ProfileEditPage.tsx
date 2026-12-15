import type { FormEvent } from "react";
import { errorMessage } from "../api/errors";
import { Screen } from "../components/layout/Screen";
import { LoginMethods } from "../components/LoginMethods";
import { useAuth } from "../hooks/useAuth";
import { useProfileEditor } from "../hooks/useProfileEditor";
import { OTHER_SPORT, useReferenceData } from "../hooks/useReferenceData";
import { AGE_GROUP_LABELS, SKILL_LEVEL_LABELS } from "../labels";
import type { MyProfile, SkillLevel } from "../types/api";

export function ProfileEditPage() {
  const { user } = useAuth();
  // RequireAuth renders this page only once the user is loaded.
  return user ? <ProfileForm user={user} /> : null;
}

function ProfileForm({ user }: { user: MyProfile }) {
  const { sports, areas } = useReferenceData();
  const { draft, update, setSportLevel, save, saving } = useProfileEditor(user);
  // The popular sports and the ones already chosen; the rest are added from a list.
  const playable = sports.filter((s) => s.code !== OTHER_SPORT);
  const shown = playable.filter((s) => s.featured || s.code in draft.sports);
  const addable = playable.filter((s) => !shown.includes(s));

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    save();
  };

  return (
    <Screen title="プロフィール編集" back="/profile">
      <form className="stack create-form" onSubmit={onSubmit}>
        {user.email && <p className="muted">{user.email}(公開されません)</p>}
        <label className="field">
          ニックネーム
          <input
            className="input"
            required
            maxLength={50}
            value={draft.nickname}
            onChange={(e) => update({ nickname: e.target.value })}
          />
        </label>
        <label className="field">
          自己紹介
          <textarea
            className="textarea"
            maxLength={500}
            rows={3}
            placeholder="例: 週末のフットサルが中心です。初心者も歓迎!"
            value={draft.bio}
            onChange={(e) => update({ bio: e.target.value })}
          />
        </label>
        <div className="fields-row">
          <div className="field">
            区分
            <p className="static-value">
              {AGE_GROUP_LABELS[user.age_group]}
              <span className="hint">生年月日から自動で決まります(毎年4月に更新)</span>
            </p>
          </div>
          <label className="field">
            活動エリア
            <select className="select" value={draft.home_area} onChange={(e) => update({ home_area: e.target.value })}>
              <option value="">選択しない</option>
              {areas.map((a) => (
                <option key={a}>{a}</option>
              ))}
            </select>
          </label>
        </div>

        <fieldset className="field">
          <legend>種目とレベル</legend>
          <div className="card sport-levels">
            {shown.map((s) => (
              <label key={s.code} className="row between">
                <span className="sport-name">{s.name}</span>
                <select
                  className="select compact"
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
              </label>
            ))}
          </div>
          {addable.length > 0 && (
            <select
              className="select"
              aria-label="ほかの種目を追加"
              value=""
              onChange={(e) => e.target.value && setSportLevel(e.target.value, "BEGINNER")}
            >
              <option value="">+ ほかの種目を追加</option>
              {addable.map((s) => (
                <option key={s.code} value={s.code}>
                  {s.name}
                </option>
              ))}
            </select>
          )}
        </fieldset>

        <LoginMethods />

        {saving.isError && (
          <p className="alert error" role="alert">
            {errorMessage(saving.error)}
          </p>
        )}
        {saving.isSuccess && <p className="alert success">保存しました。</p>}
        <button className="btn" disabled={saving.isPending}>
          {saving.isPending ? "保存中…" : "保存する"}
        </button>
      </form>
    </Screen>
  );
}
