import { useEffect, useLayoutEffect, useRef, useState, type FormEvent, type MouseEvent as ReactMouseEvent, type PointerEvent as ReactPointerEvent } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { isMinorStudent } from "../components/AttendanceCard";
import { LeaveChatSheet } from "../components/chat/LeaveChat";
import { GameTabs } from "../components/game/GameTabs";
import { Loading, Screen } from "../components/layout/Screen";
import { Avatar } from "../components/ui/Avatar";
import { isAccountRestricted } from "../api/errors";
import { ReportSheet } from "../components/report/ReportSheet";
import { Icon } from "../components/ui/Icon";
import { Sheet } from "../components/ui/Sheet";
import { useToast } from "../components/ui/Toast";
import { useAuth } from "../hooks/useAuth";
import { useChat } from "../hooks/useChat";
import { useGameDetail } from "../hooks/useGameDetail";
import { useGuestCounts } from "../hooks/useGuestCounts";
import { SportCover } from "../components/ui/SportCover";
import { AGE_GROUP_LABELS } from "../labels";
import { formatTime } from "../time";
import type { Message } from "../types/api";

/** A DM (`/messages/:conversationId`) or a game's chat (`/games/:gameId/chat`). */
export function ChatPage() {
  const params = useParams();
  const gameId = params.gameId ? Number(params.gameId) : undefined;
  const { user } = useAuth();
  const chat = useChat({
    conversationId: params.conversationId ? Number(params.conversationId) : undefined,
    gameId,
  });
  const { data: game } = useGameDetail(gameId ?? NaN);
  // Who brought guests, so a name reads 「田中 +3」.
  const guests = useGuestCounts(gameId);
  const [draft, setDraft] = useState("");
  const [leaving, setLeaving] = useState(false);
  // A message held down: copy it, or report it.
  const [held, setHeld] = useState<Message | null>(null);
  const [reporting, setReporting] = useState<Message | null>(null);
  const { toast, show: showToast } = useToast();
  const navigate = useNavigate();
  const bottom = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const count = chat.messages.length;
  // Follow the conversation when a new message comes in at the bottom.
  const newestId = chat.messages.at(-1)?.id;
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [newestId]);
  // Loading older messages adds them above: keep what is on screen where it was.
  const fromBottom = useRef<number | null>(null);
  const oldestId = chat.messages[0]?.id;
  useLayoutEffect(() => {
    const page = document.scrollingElement;
    if (fromBottom.current === null || !page) return;
    page.scrollTop = page.scrollHeight - fromBottom.current;
    fromBottom.current = null;
  }, [oldestId]);
  const loadOlder = () => {
    const page = document.scrollingElement;
    if (page) fromBottom.current = page.scrollHeight - page.scrollTop;
    chat.loadOlder();
  };
  // Grow with the text, up to the max-height in CSS; shrink back once it is sent.
  useEffect(() => {
    const el = field.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight + el.offsetHeight - el.clientHeight}px`;
  }, [draft]);

  const c = chat.conversation;
  const other = c?.other;
  const tabs = gameId !== undefined ? <GameTabs gameId={gameId} active="chat" /> : undefined;

  if (chat.notAllowed) {
    return (
      <Screen title={gameId !== undefined ? "試合チャット" : "メッセージ"} back below={tabs}>
        <p className="empty">
          {chat.left
            ? "このチャットからは退出済みです。"
            : gameId !== undefined
            ? "試合チャットは参加が確定した人だけが見られます。"
            : "このメッセージは表示できません。"}
        </p>
      </Screen>
    );
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = draft.trim();
    if (!body) return;
    chat.send(body, { onSuccess: () => setDraft("") });
  };

  const footer =
    c && !c.can_send ? (
      <p className="muted center">
        {c.type === "GAME" ? "試合が終わったため、閲覧のみできます。" : "友達ではないため、メッセージを送れません。"}
      </p>
    ) : (
      <form className="composer" onSubmit={submit}>
        {/* A textarea, so the keyboard's return key starts a new line; only the button sends. */}
        <textarea
          ref={field}
          className="input composer-input"
          aria-label="メッセージ"
          placeholder="メッセージを入力"
          rows={1}
          enterKeyHint="enter"
          maxLength={2000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <button className="send-btn" aria-label="送信" disabled={chat.sending || !draft.trim()}>
          <Icon name="send" size={20} />
        </button>
      </form>
    );

  const title = other ? (
    <Link to={`/users/${other.id}`} className="plain-link row">
      <Avatar person={other} size="sm" />
      <span className="ellipsis">{other.nickname}</span>
    </Link>
  ) : game ? (
    <span className="row">
      <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="thumb" className="title-thumb" />
      <span className="ellipsis">{c?.title ?? game.title}</span>
    </span>
  ) : (
    (c?.title ?? "チャット")
  );

  return (
    <Screen
      title={title}
      back
      actions={
        c?.can_leave && (
          <button className="text-btn danger small" onClick={() => setLeaving(true)}>
            退出する
          </button>
        )
      }
      below={tabs}
      footer={footer}
      bodyClassName="chat-body"
    >
      {other && isMinorStudent(other.age_group) && (
        <p className="alert info small">
          {other.nickname}さんは{AGE_GROUP_LABELS[other.age_group]}
          です。メッセージは友達同士でのみ送れます。困ったことがあれば、プロフィールからブロックできます。
        </p>
      )}
      {c?.type === "GAME" && <p className="muted small center">参加が確定した人だけが見られるチャットです。</p>}
      {chat.loading && <Loading />}
      {!chat.loading && count === 0 && <p className="empty">最初のメッセージを送ってみましょう。</p>}

      {chat.hasOlder && (
        <button className="text-btn muted small center-self" onClick={loadOlder} disabled={chat.loadingOlder}>
          {chat.loadingOlder ? "読み込み中…" : "以前のメッセージを表示"}
        </button>
      )}
      <ol className="messages">
        {chat.messages.map((m, i) => (
          <Bubble
            key={m.id}
            message={m}
            mine={m.sender.id === user?.id}
            guests={guests.get(m.sender.id) ?? 0}
            showName={c?.type === "GAME" && chat.messages[i - 1]?.sender.id !== m.sender.id}
            showAvatar={c?.type === "GAME" && chat.messages[i + 1]?.sender.id !== m.sender.id}
            onHold={() => setHeld(m)}
          />
        ))}
      </ol>
      {chat.sendFailed && (
        <p className="alert error">
          {isAccountRestricted(chat.sendError) ? "アカウントが制限されているため、送信できません。" : "送信できませんでした。"}
        </p>
      )}
      {held && (
        <Sheet title="メッセージ" onClose={() => setHeld(null)}>
          <button
            className="share-copy"
            onClick={() => {
              navigator.clipboard?.writeText(held.body);
              setHeld(null);
            }}
          >
            <span className="share-icon">
              <Icon name="copy" />
            </span>
            コピー
          </button>
          {held.sender.id !== user?.id && (
            <>
              <div className="share-divider" />
              <button
                className="share-copy danger-text"
                onClick={() => {
                  setReporting(held);
                  setHeld(null);
                }}
              >
                <span className="share-icon">
                  <Icon name="flag" />
                </span>
                通報する
              </button>
            </>
          )}
        </Sheet>
      )}
      {reporting && (
        <ReportSheet
          target={reporting.sender}
          messageId={reporting.id}
          onClose={() => setReporting(null)}
          onReported={() => {
            setReporting(null);
            showToast("通報しました。相手には伝わりません");
          }}
        />
      )}
      {toast}
      <div ref={bottom} />
      {leaving && c && (
        <LeaveChatSheet conversation={c} onClose={() => setLeaving(false)} onLeft={() => navigate("/messages", { replace: true })} />
      )}
    </Screen>
  );
}

function Bubble({
  message,
  mine,
  guests,
  showName,
  showAvatar,
  onHold,
}: {
  message: Message;
  mine: boolean;
  guests: number;
  showName: boolean;
  showAvatar: boolean;
  onHold: () => void;
}) {
  // Messages from someone the viewer blocked stay folded until tapped.
  const [unfolded, setUnfolded] = useState(false);
  const hold = useLongPress(onHold);
  return (
    <li className={mine ? "mine" : undefined}>
      {!mine && showName && (
        <Link to={`/users/${message.sender.id}`} className="sender indent plain-link">
          {message.sender.nickname}
          {guests > 0 && ` +${guests}`}
        </Link>
      )}
      <div className="bubble-row">
        {!mine &&
          (showAvatar ? (
            // Tapping someone's picture opens their profile.
            <Link to={`/users/${message.sender.id}`} className="plain-link" aria-label={`${message.sender.nickname}さんのプロフィール`}>
              <Avatar person={message.sender} size="sm" />
            </Link>
          ) : (
            <span className="avatar-gap" />
          ))}
        {message.sender_blocked && !unfolded ? (
          <button className="bubble folded" onClick={() => setUnfolded(true)}>
            ブロックしたユーザーのメッセージ(タップで表示)
          </button>
        ) : (
          <p className="bubble pre" {...hold}>
            {message.body}
          </p>
        )}
        <time className="sent-at">{formatTime(message.created_at)}</time>
      </div>
    </li>
  );
}

/** Half a second's press on a touch screen, or a right click, opens the message's menu. */
function useLongPress(onHold: () => void) {
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancel = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };
  return {
    onPointerDown: (e: ReactPointerEvent) => {
      if (e.pointerType === "mouse") return;
      cancel();
      timer.current = setTimeout(onHold, 500);
    },
    onPointerUp: cancel,
    onPointerLeave: cancel,
    onPointerCancel: cancel,
    onContextMenu: (e: ReactMouseEvent) => {
      e.preventDefault();
      cancel();
      onHold();
    },
  };
}
