import { Link } from "react-router";
import { useConversations } from "../hooks/useChat";
import { formatTime } from "../time";

export function MessagesPage() {
  const conversations = useConversations();

  return (
    <section className="card">
      <h2>メッセージ</h2>
      {conversations.isPending && <p>読み込み中…</p>}
      {conversations.data?.length === 0 && (
        <p className="muted">
          まだメッセージはありません。フレンドのプロフィールや、参加中の試合のページから始められます。
        </p>
      )}
      <ul className="games">
        {conversations.data?.map((c) => (
          <li key={c.id}>
            <Link to={`/messages/${c.id}`}>
              <div>
                <strong>
                  {c.title}
                  {c.type === "GAME" && <span className="badge">試合</span>}
                </strong>
                <span>{c.last_message ? c.last_message.body : "メッセージはまだありません"}</span>
              </div>
              <div className="seats">
                {c.unread_count > 0 && <span className="unread">{c.unread_count}</span>}
                {c.last_message && <small>{formatTime(c.last_message.created_at)}</small>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
