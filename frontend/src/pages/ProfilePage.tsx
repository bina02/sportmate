import { Link, useLocation } from "react-router";
import { AppSettings } from "../components/AppSettings";
import { AttendanceCard, isMinorStudent } from "../components/AttendanceCard";
import { DeleteAccount } from "../components/DeleteAccount";
import { Loading, Screen } from "../components/layout/Screen";
import { ProfilePhotos } from "../components/ProfilePhotos";
import { Avatar } from "../components/ui/Avatar";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { useReferenceData } from "../hooks/useReferenceData";
import { SKILL_LEVEL_LABELS, AGE_GROUP_LABELS } from "../labels";

/** The signed-in player's own profile, as others see it, with the way to edit it. */
export function ProfilePage() {
  const { user, logout } = useAuth();
  const { sports } = useReferenceData();
  const record = useUserProfile(user!.id).profile.data;
  const welcome = (useLocation().state as { welcome?: boolean } | null)?.welcome;
  if (!user) return null;
  const sportName = (code: string) => sports.find((s) => s.code === code)?.name ?? code;

  return (
    <Screen
      title="プロフィール"
      actions={
        <Link to="/profile/edit" className="btn2 small">
          編集
        </Link>
      }
    >
      {welcome && user.sports.length === 0 && (
        <Link to="/profile/edit" className="card accent">
          <div className="card-title">登録ありがとうございます</div>
          <p className="muted">プレーする種目とレベルを登録すると、合う試合が見つかりやすくなります。</p>
        </Link>
      )}
      <div className="row profile-head">
        <Avatar person={user} size="lg" />
        <div>
          <div className="row">
            <span className="profile-name">{user.nickname}</span>
            {isMinorStudent(user.age_group) && (
              <span className="tag gray">{AGE_GROUP_LABELS[user.age_group]}</span>
            )}
          </div>
          <div className="muted">{user.home_area ?? "エリア未設定"}</div>
        </div>
      </div>
      <div className="field">
        自己紹介
        {user.bio || user.photos.length > 0 ? (
          <>
            {user.bio && <p className="pre profile-bio">{user.bio}</p>}
            <ProfilePhotos photos={user.photos} nickname={user.nickname} />
          </>
        ) : (
          <Link to="/profile/edit">自己紹介と写真を追加する</Link>
        )}
      </div>

      <div className="field">
        種目別レベル
        {user.sports.length > 0 ? (
          <div className="row wrap">
            {user.sports.map((s) => (
              <span key={s.sport} className="chip">
                {sportName(s.sport)}・{SKILL_LEVEL_LABELS[s.skill_level]}
              </span>
            ))}
          </div>
        ) : (
          <Link to="/profile/edit">種目を登録する</Link>
        )}
      </div>

      {record ? <AttendanceCard title="参加記録" attendance={record.attendance} /> : <Loading />}
      <p className="muted">
        参加記録は他のユーザーにも表示されます。承認制の試合では、ホストがこの記録を見て承認を決めます。
      </p>

      <Link to="/friends" className="btn2 block">
        友達リスト・リクエスト
      </Link>
      <AppSettings />
      <div className="stack settings">
        <button className="text-btn muted self-start" onClick={() => logout()}>
          ログアウト
        </button>
        <DeleteAccount />
      </div>
    </Screen>
  );
}
