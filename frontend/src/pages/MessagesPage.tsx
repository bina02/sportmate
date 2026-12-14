import { useState } from "react";
import { Link } from "react-router";
import { Loading, Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { Icon } from "../components/ui/Icon";
import { useConversations } from "../hooks/useChat";
import { formatTime } from "../time";
import type { Conversation } from "../types/api";

const KINDS = [
  { value: "GAME", label: "試合チャット" },
  { value: "DM", label: "友達DM" },
] as const;

const EMPTY = {
  GAME: "参加が確定した試合ごとに、参加者だけのチャットができます。",
  DM: "友達のプロフィールからメッセージを送れます。",
};

export function MessagesPage() {
  const conversations = useConversations();
  const [kind, setKind] = useState<Conversation["type"]>("GAME");
  const all = conversations.data ?? [];
  const shown = all.filter((c) => c.type === kind);
  const unread = (k: Conversation["type"]) => all.filter((c) => c.type === k && c.unread_count > 0).length;

  return (
    <Screen title="メッセージ">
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

      <ul className="list">
        {shown.map((c) => (
          <li key={c.id}>
            <Link to={c.type === "GAME" ? `/games/${c.game_id}/chat` : `/messages/${c.id}`} className="list-row">
              {c.other ? (
                <Avatar person={c.other} />
              ) : (
                <span className="avatar game" aria-hidden="true">
                  <Icon name="users" size={20} />
                </span>
              )}
              <div className="grow">
                <div className="row between">
                  <span className="strong ellipsis">{c.title}</span>
                  {c.last_message && (
                    <span className="muted small nowrap">{formatTime(c.last_message.created_at)}</span>
                  )}
                </div>
                <div className="row between">
                  <span className={c.unread_count > 0 ? "ellipsis" : "muted ellipsis"}>
                    {c.last_message ? c.last_message.body : "まだメッセージはありません"}
                  </span>
                  {c.unread_count > 0 ? (
                    <span className="tag">未読{c.unread_count}</span>
                  ) : (
                    !c.can_send && <span className="tag gray">終了</span>
                  )}
                </div>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </Screen>
  );
}
