import { Link } from "react-router";
import { AppSettings } from "../components/AppSettings";
import { DeleteAccount } from "../components/DeleteAccount";
import { Screen } from "../components/layout/Screen";
import { useAuth } from "../hooks/useAuth";

/** 設定: notifications and the app, the friends list, signing out and leaving. */
export function SettingsPage() {
  const { logout, user } = useAuth();
  return (
    <Screen title="設定" back="/profile">
      <Link to="/profile/edit" className="setting-link">
        プロフィール編集<span>›</span>
      </Link>
      <Link to="/friends" className="setting-link">
        友達リスト・リクエスト<span>›</span>
      </Link>
      {user?.is_admin && (
        <Link to="/admin/reports" className="setting-link">
          通報の確認(運営)<span>›</span>
        </Link>
      )}
      <AppSettings />
      <div className="stack settings">
        <button className="text-btn danger self-start" onClick={() => logout()}>
          ログアウト
        </button>
        <DeleteAccount />
      </div>
    </Screen>
  );
}
