import { useNavigate } from "react-router";
import { StepsBar, useScrollTop } from "./StepsBar";
import { errorMessage, photoErrorMessage } from "../../api/errors";
import { Icon } from "../../components/ui/Icon";
import { useAuth } from "../../hooks/useAuth";
import { useProfileEditor } from "../../hooks/useProfileEditor";
import { useProfilePhotos } from "../../hooks/useProfilePhotos";
import { useReferenceData } from "../../hooks/useReferenceData";
import { SKILL_LEVEL_LABELS } from "../../labels";
import { ACCEPTED_IMAGE_TYPES } from "../../photoUpload";
import { sportCover } from "../../sportCover";
import { startPractice } from "../../tutorial";
import type { MyProfile, SkillLevel } from "../../types/api";

const BIO_MAX = 200;

export function WelcomeProfilePage() {
  const { user } = useAuth();
  return user ? <ProfileForm user={user} /> : null;
}

/** Second step after signing up: picture, name, area, a few words and a level per sport. */
function ProfileForm({ user }: { user: MyProfile }) {
  const { sports, areas } = useReferenceData();
  const navigate = useNavigate();
  useScrollTop();
  const { draft, update, setSportLevel, saving } = useProfileEditor(user);
  const { avatar } = useProfilePhotos();
  const names = new Map(sports.map((s) => [s.code, s.name]));
  const picked = Object.keys(draft.sports);
  const nicknameOk = draft.nickname.trim() !== "";

  // New players get the practice game on home, whether they filled this in or not.
  const finish = () => {
    startPractice();
    navigate("/", { replace: true });
  };

  return (
    <div className="screen welcome">
      <StepsBar step={2} />
      <div className="body welcome-body">
        <h1 className="welcome-title">
          あなたのことを
          <br />
          教えてください
        </h1>
        <p className="muted small">プロフィールは試合のホストや参加者に表示されます。</p>

        <label className={user.avatar_url ? "avatar-pick has-photo" : "avatar-pick"}>
          {user.avatar_url ? <img src={user.avatar_url} alt="" /> : <Icon name="user" size={40} />}
          <span className="avatar-pick-plus" aria-hidden="true">
            <Icon name="plus" size={18} />
          </span>
          <span className="visually-hidden">{user.avatar_url ? "アイコンを変更" : "アイコン写真を選ぶ"}</span>
          <input
            type="file"
            accept={ACCEPTED_IMAGE_TYPES}
            className="visually-hidden"
            disabled={avatar.isPending}
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) avatar.mutate(file);
            }}
          />
        </label>
        {avatar.isPending && <p className="muted small center">アップロード中…</p>}
        {avatar.isError && (
          <p className="alert error" role="alert">
            {photoErrorMessage(avatar.error)}
          </p>
        )}

        <label className="field">
          <span className="field-head">
            ニックネーム<small>必須</small>
          </span>
          <input
            className="input"
            maxLength={50}
            placeholder="ニックネーム"
            value={draft.nickname}
            onChange={(e) => update({ nickname: e.target.value })}
          />
        </label>
        <label className="field">
          <span className="field-head">
            エリア<small>任意</small>
          </span>
          <span className="select-with-icon">
            <Icon name="pin" size={18} />
            <select className="select" value={draft.home_area} onChange={(e) => update({ home_area: e.target.value })}>
              <option value="">よく行くエリアを選ぶ</option>
              {areas.map((a) => (
                <option key={a}>{a}</option>
              ))}
            </select>
          </span>
        </label>
        <label className="field">
          <span className="field-head">
            自己紹介<small>任意</small>
          </span>
          <span className="textarea-wrap">
            <textarea
              className="textarea"
              rows={4}
              maxLength={BIO_MAX}
              placeholder="例:週末によくフットサルしてます。初心者の方も気軽に誘ってください!"
              value={draft.bio}
              onChange={(e) => update({ bio: e.target.value })}
            />
            <small className="counter">
              {draft.bio.length} / {BIO_MAX}
            </small>
          </span>
        </label>

        {picked.length > 0 && (
          <section className="stack tight">
            <div className="field-head">
              種目ごとのレベル<small>あとから変更可</small>
            </div>
            {picked.map((code) => {
              const cover = sportCover(code, names.get(code) ?? code);
              return (
                <div key={code} className="level-row">
                  <span className="level-thumb" style={cover.photo ? { backgroundImage: `url(${cover.photo})` } : { background: cover.gradient }}>
                    {!cover.photo && cover.emoji}
                  </span>
                  <span className="grow strong ellipsis">{cover.label}</span>
                  <div className="segmented small" role="radiogroup" aria-label={`${cover.label}のレベル`}>
                    {(Object.keys(SKILL_LEVEL_LABELS) as SkillLevel[]).map((lv) => (
                      <button
                        type="button"
                        key={lv}
                        role="radio"
                        aria-checked={draft.sports[code] === lv}
                        onClick={() => setSportLevel(code, lv)}
                      >
                        {SKILL_LEVEL_LABELS[lv]}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </section>
        )}
      </div>
      <div className="footer">
        {saving.isError && (
          <p className="alert error" role="alert">
            {errorMessage(saving.error)}
          </p>
        )}
        <button
          className="btn"
          disabled={!nicknameOk || saving.isPending}
          onClick={() => saving.mutate({ ...draft, nickname: draft.nickname.trim() }, { onSuccess: finish })}
        >
          {!nicknameOk ? "ニックネームを入力してください" : saving.isPending ? "保存中…" : "はじめる"}
        </button>
        <button type="button" className="text-btn muted center-self" onClick={finish}>
          あとで入力する
        </button>
      </div>
    </div>
  );
}
