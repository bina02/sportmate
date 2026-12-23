import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { openDm } from "../api/chat";
import { AttendanceCard, isMinorStudent } from "../components/AttendanceCard";
import { Loading, Screen } from "../components/layout/Screen";
import { BioSection } from "../components/profile/BioSection";
import { Avatar } from "../components/ui/Avatar";
import { ReportSheet, UserMenuSheet } from "../components/report/ReportSheet";
import { Icon } from "../components/ui/Icon";
import { Sheet } from "../components/ui/Sheet";
import { useToast } from "../components/ui/Toast";
import { useAuth } from "../hooks/useAuth";
import { useUserProfile } from "../hooks/useFriends";
import { useReferenceData } from "../hooks/useReferenceData";
import { SKILL_LEVEL_LABELS, AGE_GROUP_LABELS } from "../labels";

export const REPORTED = "通報しました。相手には伝わりません";

/** Another player's profile, with the friend actions, and reporting and blocking in ⋯. */
export function UserPage() {
  const id = Number(useParams().id);
  const { user: me } = useAuth();
  const { sports } = useReferenceData();
  const u = useUserProfile(id);
  const navigate = useNavigate();
  const [blocking, setBlocking] = useState(false);
  const [menu, setMenu] = useState(false);
  const [reporting, setReporting] = useState(false);
  const { toast, show: showToast } = useToast();
  const profile = u.profile.data;

  if (u.profile.isError) {
    return (
      <Screen title="プロフィール" back>
        <p className="empty">ユーザーが見つかりませんでした。</p>
      </Screen>
    );
  }
  if (!profile) {
    return (
      <Screen title="プロフィール" back>
        <Loading />
      </Screen>
    );
  }
  const isMe = me?.id === profile.id;
  const sportName = (code: string) => sports.find((s) => s.code === code)?.name ?? code;
  const message = async () => navigate(`/messages/${(await openDm(id)).id}`);

  let action = null;
  if (isMe) {
    action = (
      <Link to="/profile/edit" className="btn2 block">
        プロフィールを編集
      </Link>
    );
  } else if (profile.friendship === "FRIENDS") {
    action = (
      <>
        <button className="btn" onClick={message}>
          メッセージを送る
        </button>
        <button className="text-btn muted" disabled={u.busy} onClick={() => u.unfriend(id)}>
          フレンドを解除
        </button>
      </>
    );
  } else if (profile.friendship === "REQUEST_RECEIVED") {
    action = (
      <div className="row">
        <button className="btn2 primary grow" disabled={u.busy} onClick={() => u.accept(id)}>
          フレンド申請を承認
        </button>
        <button className="btn2 grow" disabled={u.busy} onClick={() => u.removeRequest(id)}>
          見送る
        </button>
      </div>
    );
  } else if (profile.friendship === "REQUEST_SENT") {
    action = (
      <>
        <button className="btn" disabled>
          フレンド申請中
        </button>
        <button className="text-btn muted" disabled={u.busy} onClick={() => u.removeRequest(id)}>
          申請を取り消す
        </button>
      </>
    );
  } else {
    action = (
      <button className="btn" disabled={u.busy} onClick={() => u.request(id)}>
        フレンド申請
      </button>
    );
  }

  return (
    <Screen
      title="プロフィール"
      back
      actions={
        !isMe && (
          <button className="icon-btn" aria-label="メニュー" onClick={() => setMenu(true)}>
            <Icon name="more" />
          </button>
        )
      }
      footer={action}
    >
      <div className="row profile-head">
        <Avatar person={profile} size="lg" />
        <div>
          <div className="row">
            <span className="profile-name">{profile.nickname}</span>
            {isMinorStudent(profile.age_group) && (
              <span className="tag gray">{AGE_GROUP_LABELS[profile.age_group]}</span>
            )}
            {profile.friendship === "FRIENDS" && <span className="tag">フレンド</span>}
          </div>
          <div className="muted">@{profile.handle}</div>
          <div className="muted">{profile.home_area ?? "エリア未設定"}</div>
        </div>
      </div>
      <BioSection bio={profile.bio} editable={isMe} />
      {profile.sports.length > 0 && (
        <div className="field">
          種目別レベル
          <div className="row wrap">
            {profile.sports.map((s) => (
              <span key={s.sport} className="chip">
                {sportName(s.sport)}・{SKILL_LEVEL_LABELS[s.skill_level]}
              </span>
            ))}
          </div>
        </div>
      )}
      <AttendanceCard title="信頼度" attendance={profile.attendance} />
      <p className="muted">承認制の試合では、ホストがこの記録を見て承認するか決めます。</p>
      {u.error && <p className="alert error">操作できませんでした。もう一度お試しください。</p>}

      {menu && (
        <UserMenuSheet
          nickname={profile.nickname}
          onClose={() => setMenu(false)}
          onReport={() => {
            setMenu(false);
            setReporting(true);
          }}
          onBlock={() => {
            setMenu(false);
            setBlocking(true);
          }}
        />
      )}
      {reporting && (
        <ReportSheet
          target={profile}
          onClose={() => setReporting(false)}
          onReported={(blocked) => {
            setReporting(false);
            // A blocked profile is hidden: go back to the friends list, as blocking does.
            if (blocked) navigate("/friends", { replace: true, state: { toast: REPORTED } });
            else showToast(REPORTED);
          }}
        />
      )}
      {toast}
      {blocking && (
        <Sheet title={`${profile.nickname}さんをブロック`} onClose={() => setBlocking(false)}>
          <p className="muted">
            ブロックすると、お互いのプロフィールが見えなくなり、フレンドは解除されます。この人がホストの試合は一覧に表示されず、メッセージは折りたたんで表示されます。相手には通知されません。
          </p>
          <button
            className="btn warn"
            disabled={u.busy}
            onClick={() => {
              u.block(id);
              navigate("/friends", { replace: true });
            }}
          >
            ブロックする
          </button>
          <button className="btn2 block" onClick={() => setBlocking(false)}>
            やめる
          </button>
        </Sheet>
      )}
    </Screen>
  );
}
