import { useQuery } from "@tanstack/react-query";
import { Link, useLocation } from "react-router";
import { getMyRestriction } from "../api/reports";
import { isMinorStudent } from "../components/AttendanceCard";
import { Loading } from "../components/layout/Screen";
import { BioSection } from "../components/profile/BioSection";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { useReferenceData } from "../hooks/useReferenceData";
import { AGE_GROUP_LABELS, SKILL_LEVEL_LABELS } from "../labels";
import { formatDayTime } from "../time";
import type { Restriction } from "../types/api";
import { sportEmoji } from "../sportCover";
import { MyGamesSection } from "./MyGamesPage";

/** マイページ: the signed-in player's profile as others see it, their record and their games. */
export function ProfilePage() {
  const { user } = useAuth();
  const { sports } = useReferenceData();
  const record = useUserProfile(user!.id).profile.data;
  const welcome = (useLocation().state as { welcome?: boolean } | null)?.welcome;
  const restriction = useQuery({ queryKey: ["restriction"], queryFn: getMyRestriction }).data;
  if (!user) return null;
  const sportName = (code: string) => sports.find((s) => s.code === code)?.name ?? code;
  const a = record?.attendance;
  const rate = a?.attendance_rate ?? null;
  // Every game with a result: attended, no-show or cancelled close to the start.
  const counted = a ? a.attended + a.no_show + a.late_cancel + a.left_early : 0;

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
        {restriction?.restricted && <RestrictedBanner restriction={restriction} />}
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
          <p className="muted">@{user.handle}</p>
          <p className="muted">📍 {user.home_area ?? "エリア未設定"}</p>
          <Link to="/profile/edit" className="btn2 small">
            プロフィールを編集
          </Link>
        </section>

        {a ? (
          <>
            <div className="stat-row">
              <div>
                <b>
                  {a.attended}
                  {counted > 0 && <span className="stat-of">/{counted}試合</span>}
                </b>
                <small>出席</small>
              </div>
              <div className={rate !== null && rate >= 0.9 ? "good" : rate !== null && rate < 0.8 ? "low" : undefined}>
                <b>{rate === null ? "—" : `${Math.round(rate * 100)}%`}</b>
                <small>出席率</small>
              </div>
            </div>
            <p className={rate === null || rate >= 0.9 ? "record-note good" : "record-note"}>
              {rate === null
                ? "まだ記録がありません。はじめての人は「—」と表示され、不利になりません。"
                : `出席率は、結果が出た${counted}試合(無断欠席・直前キャンセルを含む)のうち出席した割合です。ほかの人にも表示され、承認制の試合ではホストがこの記録を見て承認を決めます。`}
            </p>
          </>
        ) : (
          <Loading />
        )}

        <BioSection bio={user.bio} editable />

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

/** One line on what the player cannot do while held, suspended or banned. */
function RestrictedBanner({ restriction }: { restriction: Restriction }) {
  const text =
    restriction.kind === "HOLD"
      ? "確認中のため、参加とメッセージが制限されています"
      : restriction.ends_at
      ? `${formatDayTime(restriction.ends_at)}まで、参加とメッセージが停止されています`
      : "アカウントの利用が停止されています";
  return (
    <div className="restricted-banner" role="status">
      <Icon name="shield" size={20} />
      {text}
    </div>
  );
}
