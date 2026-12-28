import { useState } from "react";
import { Link } from "react-router";
import { LeaveChatSheet } from "../components/chat/LeaveChat";
import { Loading, Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { SportCover } from "../components/ui/SportCover";
import { useConversations } from "../hooks/useChat";
import { formatTime } from "../time";
import type { Conversation } from "../types/api";

const KINDS = [
  { value: "GAME", label: "試合" },
  { value: "DM", label: "友達" },
] as const;

const EMPTY = {
  GAME: "参加が確定した試合ごとに、参加者だけのチャットができます。",
  DM: "友達のプロフィールからメッセージを送れます。",
};

export function MessagesPage() {
  const conversations = useConversations();
  const [kind, setKind] = useState<Conversation["type"]>("GAME");
  const [leaving, setLeaving] = useState<Conversation>();
  const all = conversations.data ?? [];
  const shown = all.filter((c) => c.type === kind);
  const unread = (k: Conversation["type"]) => all.filter((c) => c.type === k && c.unread_count > 0).length;

  return (
    <Screen title={<span className="big-title">チャット</span>}>
      <div className="chips">
        {KINDS.map((k) => (
          <button key={k.value} className="chip" aria-pressed={kind === k.value} onClick={() => setKind(k.value)}>
            {k.label}
            {unread(k.value) > 0 && <span className="count-badge inline">{unread(k.value)}</span>}
          </button>
        ))}
      </div>

      {conversations.isPending && <Loading />}
      {conversations.data && shown.length === 0 && (
        <div className="empty">
          <p>{EMPTY[kind]}</p>
          {kind === "DM" && (
            <Link to="/friends" className="btn2 small">
              友達リストへ
            </Link>
          )}
        </div>
      )}

      <ul className="chat-list">
        {shown.map((c) => (
          <li key={c.id} className="chat-item">
            <Link to={c.type === "GAME" ? `/games/${c.game_id}/chat` : `/messages/${c.id}`} className="chat-row">
              {c.other ? (
                <Avatar person={c.other} />
              ) : c.sport && c.game_id ? (
                <SportCover sport={c.sport} seed={c.game_id} photo={c.cover_url} variant="thumb" className="chat-cover" />
              ) : (
                <span className="chat-thumb" aria-hidden="true">
                  <Icon name="users" size={22} />
                </span>
              )}
              <div className="grow">
                <div className="row">
                  <span className="strong ellipsis">{c.title}</span>
                  {(!c.can_send || c.can_leave) && (
                    <span className="tag gray">{c.game_status === "CANCELLED" ? "中止" : "終了"}</span>
                  )}
                </div>
                <p className={c.unread_count > 0 ? "chat-last unread ellipsis" : "chat-last ellipsis"}>
                  {c.last_message ? c.last_message.body : "まだメッセージはありません"}
                </p>
              </div>
              <div className="chat-side">
                {c.last_message && <span>{formatTime(c.last_message.created_at)}</span>}
                {c.unread_count > 0 && <span className="unread-badge">{c.unread_count > 99 ? "99+" : c.unread_count}</span>}
              </div>
            </Link>
            {c.can_leave && (
              <button className="icon-btn small chat-leave" aria-label={`「${c.title}」のチャットから退出する`} onClick={() => setLeaving(c)}>
                <Icon name="exit" size={18} />
              </button>
            )}
          </li>
        ))}
      </ul>
      {leaving && <LeaveChatSheet conversation={leaving} onClose={() => setLeaving(undefined)} />}
    </Screen>
  );
}
