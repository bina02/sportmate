import { NavLink } from "react-router";
import { useUnreadCount } from "../../hooks/useChat";
import { Icon, type IconName } from "../ui/Icon";

const TABS: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: "/", label: "ホーム", icon: "home", end: true },
  { to: "/my-games", label: "マイ試合", icon: "calendar" },
  { to: "/messages", label: "メッセージ", icon: "chat" },
  { to: "/profile", label: "プロフィール", icon: "user" },
];

export function BottomNav() {
  const unread = useUnreadCount();
  return (
    <nav className="bottom-nav" aria-label="メインメニュー">
      {TABS.map((tab) => (
        <NavLink key={tab.to} to={tab.to} end={tab.end}>
          <Icon name={tab.icon} />
          {tab.label}
          {tab.to === "/messages" && unread > 0 && (
            <span className="count-badge" aria-label={`未読${unread}件`}>
              {unread > 99 ? "99+" : unread}
            </span>
          )}
        </NavLink>
      ))}
    </nav>
  );
}
