import { Link } from "react-router";
import { Loading, Screen } from "../components/layout/Screen";
import { useNotifications } from "../hooks/useNotifications";
import { describeNotification } from "../notificationText";
import { formatTime } from "../time";

export function NotificationsPage() {
  const n = useNotifications();
  const items = n.list.data ?? [];
  const anyUnread = items.some((item) => !item.read_at);

  return (
    <Screen
      title="お知らせ"
      back
      actions={
        anyUnread && (
          <button className="text-btn" onClick={n.markAllRead}>
            すべて既読
          </button>
        )
      }
    >
      {n.list.isPending && <Loading />}
      {n.list.data?.length === 0 && <p className="empty">お知らせはまだありません。</p>}
      <ul className="list">
        {items.map((item) => {
          const { text, to } = describeNotification(item);
          const read = () => !item.read_at && n.markRead(item.id);
          const body = (
            <>
              <span className={item.read_at ? "dot read" : "dot"} aria-hidden="true" />
              <span className="grow stack tight">
                <span className={item.read_at ? "muted-text" : "strong-text"}>{text}</span>
                <span className="muted small">{formatTime(item.created_at)}</span>
              </span>
            </>
          );
          return (
            <li key={item.id}>
              {to ? (
                <Link to={to} onClick={read} className="list-row notice">
                  {body}
                </Link>
              ) : (
                <button onClick={read} className="list-row notice plain-button">
                  {body}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </Screen>
  );
}
