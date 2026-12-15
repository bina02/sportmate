import { Link, useLocation } from "react-router";
import { isMinorStudent } from "../components/AttendanceCard";
import { Loading } from "../components/layout/Screen";
import { ProfilePhotos } from "../components/ProfilePhotos";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { useReferenceData } from "../hooks/useReferenceData";
import { AGE_GROUP_LABELS, SKILL_LEVEL_LABELS } from "../labels";
import { sportEmoji } from "../sportCover";
import { MyGamesSection } from "./MyGamesPage";

/** マイページ: the signed-in player's profile as others see it, their record and their games. */
export function ProfilePage() {
  const { user } = useAuth();
  const { sports } = useReferenceData();
  const record = useUserProfile(user!.id).profile.data;
  const welcome = (useLocation().state as { welcome?: boolean } | null)?.welcome;
  if (!user) return null;
  const sportName = (code: string) => sports.find((s) => s.code === code)?.name ?? code;
  const a = record?.attendance;
  const rate = a?.attendance_rate ?? null;

  return (
    <div className="screen">
      <header className="mypage-bar">
        <Link to="/friends" className="round-btn" aria-label="友達">
          <Icon name="users" size={19} />
        </Link>
        <Link to="/settings" className="round-btn" aria-label="設定">
          <Icon name="gear" size={19} />
        </Link>
      </header>
      <div className="body">
        {welcome && user.sports.length === 0 && (
          <Link to="/profile/edit" className="card accent">
            <div className="card-title">登録ありがとうございます</div>
            <p className="muted">プレーする種目とレベルを登録すると、合う試合が見つかりやすくなります。</p>
          </Link>
        )}

        <section className="profile-top">
          <Avatar person={user} size="xl" />
          <h1 className="profile-name">
            {user.nickname}
            {isMinorStudent(user.age_group) && <span className="tag gray">{AGE_GROUP_LABELS[user.age_group]}</span>}
          </h1>
          <p className="muted">📍 {user.home_area ?? "エリア未設定"}</p>
          {user.bio ? (
            <p className="pre profile-bio">{user.bio}</p>
          ) : (
            <Link to="/profile/edit" className="text-btn small">
              自己紹介を追加する
            </Link>
          )}
          <Link to="/profile/edit" className="btn2 small">
            プロフィールを編集
          </Link>
        </section>
        <ProfilePhotos photos={user.photos} nickname={user.nickname} />

        {a ? (
          <>
            <div className="stat-row">
              <div>
                <b>{a.attended}</b>
                <small>出席</small>
              </div>
              <div className={rate !== null && rate >= 0.9 ? "good" : rate !== null && rate < 0.8 ? "low" : undefined}>
                <b>{rate === null ? "—" : `${Math.round(rate * 100)}%`}</b>
                <small>出席率</small>
              </div>
              <div>
                <b>{a.no_show}</b>
                <small>無断欠席</small>
              </div>
              <div>
                <b>{a.late_cancel}</b>
                <small>直前キャンセル</small>
              </div>
            </div>
            <p className={rate === null || rate >= 0.9 ? "record-note good" : "record-note"}>
              {rate === null
                ? "まだ記録がありません。はじめての人は「—」と表示され、不利になりません。"
                : "出席率はほかの人にも表示されます。承認制の試合では、ホストがこの記録を見て承認を決めます。"}
            </p>
          </>
        ) : (
          <Loading />
        )}

        <div className="section-head">
          <h2 className="section-title">種目とレベル</h2>
          <Link to="/profile/edit" className="text-btn small">
            編集
          </Link>
        </div>
        {user.sports.length > 0 ? (
          <div className="row wrap">
            {user.sports.map((s) => (
              <span key={s.sport} className="level-chip">
                {sportEmoji(s.sport)} {sportName(s.sport)}
                <em>{SKILL_LEVEL_LABELS[s.skill_level]}</em>
              </span>
            ))}
          </div>
        ) : (
          <Link to="/profile/edit">種目を登録する</Link>
        )}

        <MyGamesSection />
      </div>
    </div>
  );
}
