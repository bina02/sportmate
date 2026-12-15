import { NavLink } from "react-router";
import { useUnreadCount } from "../../hooks/useChat";
import { Icon, type IconName } from "../ui/Icon";

const TABS: { to: string; label: string; icon: IconName; end?: boolean; create?: boolean }[] = [
  { to: "/", label: "ホーム", icon: "home", end: true },
  { to: "/search", label: "さがす", icon: "search" },
  { to: "/games/new", label: "試合を作る", icon: "plus", create: true },
  { to: "/messages", label: "チャット", icon: "chat" },
  { to: "/profile", label: "マイページ", icon: "user" },
];

export function BottomNav() {
  const unread = useUnreadCount();
  return (
    <nav className="bottom-nav" aria-label="メインメニュー">
      {TABS.map((tab) =>
        tab.create ? (
          <NavLink key={tab.to} to={tab.to} className="create-tab" aria-label={tab.label}>
            <span className="create-btn">
              <Icon name="plus" size={24} />
            </span>
          </NavLink>
        ) : (
          <NavLink key={tab.to} to={tab.to} end={tab.end}>
            <Icon name={tab.icon} />
            {tab.label}
            {tab.to === "/messages" && unread > 0 && (
              <span className="count-badge" aria-label={`未読${unread}件`}>
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </NavLink>
        ),
      )}
    </nav>
  );
}
