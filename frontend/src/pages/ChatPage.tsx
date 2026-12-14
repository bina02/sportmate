import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router";
import { useAuth } from "../hooks/useAuth";
import { useChat } from "../hooks/useChat";
import { STUDENT_TYPE_LABELS } from "../labels";
import { formatTime } from "../time";
import type { Message } from "../types/api";

/** A DM (`/messages/:conversationId`) or a game's chat (`/games/:gameId/chat`). */
export function ChatPage() {
  const params = useParams();
  const { user } = useAuth();
  const chat = useChat({
    conversationId: params.conversationId ? Number(params.conversationId) : undefined,
    gameId: params.gameId ? Number(params.gameId) : undefined,
  });
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const count = chat.messages.length;
  useEffect(() => bottom.current?.scrollIntoView({ block: "end" }), [count]);

  if (chat.notAllowed) return <p>このチャットは表示できません。</p>;
  const c = chat.conversation;
  const other = c?.other;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = draft.trim();
    if (!body) return;
    chat.send(body, { onSuccess: () => setDraft("") });
  };

  return (
    <section className="card chat">
      <h2>
        {c?.title ?? "チャット"}
        {other && (other.student_type === "JUNIOR_HIGH" || other.student_type === "HIGH_SCHOOL") && (
          <span className="badge">{STUDENT_TYPE_LABELS[other.student_type]}</span>
        )}
      </h2>
      {c?.game_id && <Link to={`/games/${c.game_id}`}>試合のページへ</Link>}
      {chat.loading && <p>読み込み中…</p>}

      <ol className="messages">
        {chat.messages.map((m) => (
          <Bubble key={m.id} message={m} mine={m.sender.id === user?.id} />
        ))}
      </ol>
      <div ref={bottom} />

      {c && !c.can_send ? (
        <p className="muted">
          {c.type === "GAME" ? "このチャットは終了しました(閲覧のみ)。" : "フレンドではないため、メッセージを送れません。"}
        </p>
      ) : (
        <form className="composer" onSubmit={submit}>
          <input
            aria-label="メッセージ"
            placeholder="メッセージを入力"
            maxLength={2000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <button className="primary" disabled={chat.sending || !draft.trim()}>
            送信
          </button>
        </form>
      )}
      {chat.sendFailed && <p className="error">送信できませんでした。</p>}
    </section>
  );
}

function Bubble({ message, mine }: { message: Message; mine: boolean }) {
  // Messages from someone the viewer blocked stay folded until tapped.
  const [unfolded, setUnfolded] = useState(false);
  return (
    <li className={mine ? "mine" : undefined}>
      {!mine && <small>{message.sender.nickname}</small>}
      {message.sender_blocked && !unfolded ? (
        <button className="link" onClick={() => setUnfolded(true)}>
          ブロックしたユーザーのメッセージ(タップで表示)
        </button>
      ) : (
        <p>{message.body}</p>
      )}
      <small>{formatTime(message.created_at)}</small>
    </li>
  );
}
