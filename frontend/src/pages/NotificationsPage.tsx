import { Link } from "react-router";
import { useNotifications } from "../hooks/useNotifications";
import { describeNotification } from "../notificationText";
import { formatTime } from "../time";

export function NotificationsPage() {
  const n = useNotifications();
  const items = n.list.data ?? [];

  return (
    <section className="card">
      <div className="roster">
        <h2>お知らせ</h2>
        {items.some((item) => !item.read_at) && (
          <button className="link" onClick={n.markAllRead}>
            すべて既読にする
          </button>
        )}
      </div>
      {n.list.isPending && <p>読み込み中…</p>}
      {n.list.data?.length === 0 && <p className="muted">お知らせはまだありません。</p>}
      <ul className="notifications">
        {items.map((item) => {
          const { text, to } = describeNotification(item);
          const body = (
            <>
              <span>{text}</span>
              <small>{formatTime(item.created_at)}</small>
            </>
          );
          return (
            <li key={item.id} className={item.read_at ? undefined : "unread-item"}>
              {to ? (
                <Link to={to} onClick={() => !item.read_at && n.markRead(item.id)}>
                  {body}
                </Link>
              ) : (
                <button className="link" onClick={() => !item.read_at && n.markRead(item.id)}>
                  {body}
                </button>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
