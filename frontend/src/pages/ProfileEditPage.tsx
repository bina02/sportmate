import type { FormEvent } from "react";
import { errorMessage } from "../api/errors";
import { Screen } from "../components/layout/Screen";
import { LoginMethods } from "../components/LoginMethods";
import { AvatarEditor } from "../components/profile/AvatarEditor";
import { PhotosEditor } from "../components/profile/PhotosEditor";
import { SportLevelsEditor } from "../components/profile/SportLevelsEditor";
import { useAuth } from "../hooks/useAuth";
import { useProfileEditor } from "../hooks/useProfileEditor";
import { useProfilePhotos } from "../hooks/useProfilePhotos";
import { OTHER_SPORT, useReferenceData } from "../hooks/useReferenceData";
import { AGE_GROUP_LABELS } from "../labels";
import type { MyProfile } from "../types/api";

export function ProfileEditPage() {
  const { user } = useAuth();
  // RequireAuth renders this page only once the user is loaded.
  return user ? <ProfileForm user={user} /> : null;
}

function ProfileForm({ user }: { user: MyProfile }) {
  const { sports, areas } = useReferenceData();
  const { draft, update, setSportLevel, save, saving } = useProfileEditor(user);
  const photos = useProfilePhotos();
  const playable = sports.filter((s) => s.code !== OTHER_SPORT);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    save();
  };

  return (
    <Screen title="プロフィール編集" back="/profile">
      <form className="stack create-form" onSubmit={onSubmit}>
        <AvatarEditor user={user} avatar={photos.avatar} />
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
        <div className="field">
          自己紹介の写真
          <PhotosEditor photos={user.photos} addPhoto={photos.addPhoto} removePhoto={photos.removePhoto} />
        </div>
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
          <SportLevelsEditor sports={playable} value={draft.sports} onChange={setSportLevel} />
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
