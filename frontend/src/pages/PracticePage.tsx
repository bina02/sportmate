import { AppLogo } from "../components/ui/AppLogo";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { Screen } from "../components/layout/Screen";
import { Icon } from "../components/ui/Icon";
import { useAuth } from "../hooks/useAuth";
import { finishPractice } from "../tutorial";
import { useCoachGame } from "../components/practice/PracticeGameView";

type Line = { from: "coach" | "me" | "system"; text: string };

const QUICK_REPLIES = ["よろしくお願いします!", "初心者です🔰", "何を持っていけば?"];
const TYPING_MS = 900;

/**
 * Step 3 of the practice, the chat of the coach's game the player just joined: a scripted
 * coach explains the game chat, the player says hello, and the practice ends.
 * Nothing here is sent to the server.
 */
export function PracticePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const game = useCoachGame();
  const name = user?.nickname ?? "あなた";
  const [lines, setLines] = useState<Line[]>([{ from: "system", text: `${name}さんが参加しました🎉` }]);
  const [typing, setTyping] = useState(false);
  const [greeted, setGreeted] = useState(false);
  const [cleared, setCleared] = useState(false);
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const timers = useRef<number[]>([]);

  // The coach "types" each message, one after the other.
  const coachSays = (texts: string[], then?: () => void) => {
    texts.forEach((text, i) => {
      timers.current.push(window.setTimeout(() => setTyping(true), i * (TYPING_MS + 400)));
      timers.current.push(
        window.setTimeout(() => {
          setTyping(false);
          setLines((l) => [...l, { from: "coach", text }]);
          if (i === texts.length - 1) then?.();
        }, i * (TYPING_MS + 400) + TYPING_MS),
      );
    });
  };

  useEffect(() => {
    coachSays([
      `${name}さん、参加ありがとう!\n試合に参加すると、このチャットで主催者や仲間と話せます。`,
      "集合場所や持ち物の相談はここで。\n試しに一言あいさつしてみましょう👇",
    ]);
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
    // Runs once: the script starts when the page opens.
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [lines, typing]);

  const send = (text: string) => {
    const body = text.trim();
    if (!body || greeted) return;
    setDraft("");
    setGreeted(true);
    setLines((l) => [...l, { from: "me", text: body }]);
    coachSays(["ばっちりです👍\n試合を作る・参加する・チャット、これで全部体験できました。\n次は本番の試合を探しましょう!"], () => {
      timers.current.push(window.setTimeout(() => setCleared(true), 1400));
    });
  };

  if (cleared) {
    return (
      <PracticeClear
        onDone={() => {
          finishPractice();
          navigate("/search", { replace: true });
        }}
      />
    );
  }

  const title = (
    <span className="row">
      <AppLogo size={28} />
      <span className="practice-title">
        <span className="ellipsis">{game.title}</span>
        <small className="muted">参加者 {game.current_count + 1}人</small>
      </span>
    </span>
  );

  const footer = (
    <>
      {!greeted && (
        <div className="quick-replies">
          {QUICK_REPLIES.map((q) => (
            <button key={q} className="quick-reply" onClick={() => send(q)}>
              {q}
            </button>
          ))}
        </div>
      )}
      <form
        className="composer"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          send(draft);
        }}
      >
        <input
          className="input"
          aria-label="メッセージ"
          placeholder="メッセージを入力"
          maxLength={200}
          disabled={greeted}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        <button className="send-btn" aria-label="送信" disabled={greeted || !draft.trim()}>
          <Icon name="send" size={20} />
        </button>
      </form>
    </>
  );

  return (
    <Screen title={title} back="/" actions={<span className="tag practice-badge">練習</span>} footer={footer} bodyClassName="chat-body">
      <ol className="messages">
        {lines.map((line, i) =>
          line.from === "system" ? (
            <li key={i} className="system-line">
              {line.text}
            </li>
          ) : (
            <li key={i} className={line.from === "me" ? "mine" : undefined}>
              <div className="bubble-row">
                {line.from === "coach" &&
                  (lines[i + 1]?.from !== "coach" ? <AppLogo size={28} /> : <span className="avatar-gap" />)}
                <p className="bubble pre">{line.text}</p>
              </div>
            </li>
          ),
        )}
        {typing && (
          <li>
            <div className="bubble-row">
              <AppLogo size={28} />
              <p className="bubble typing" aria-label="入力中">
                <i />
                <i />
                <i />
              </p>
            </div>
          </li>
        )}
      </ol>
      <div ref={bottom} />
    </Screen>
  );
}

function PracticeClear({ onDone }: { onDone: () => void }) {
  return (
    <div className="screen practice-clear">
      <div className="confetti" aria-hidden="true">
        {Array.from({ length: 28 }, (_, i) => (
          <i key={i} style={{ left: `${(i * 37) % 100}%`, animationDelay: `${(i % 7) * 0.18}s`, background: CONFETTI[i % CONFETTI.length] }} />
        ))}
      </div>
      <div className="body practice-clear-body">
        <div className="clear-medal" aria-hidden="true">
          🎯
        </div>
        <div className="clear-kicker">TUTORIAL CLEAR</div>
        <h1 className="clear-title">
          練習クリア!
          <br />
          準備はばっちり
        </h1>
        <p className="clear-sub">
          これでSportMateの使い方はばっちり。
          <br />
          練習試合はホームから消えます。
        </p>
        <ul className="clear-list">
          {["試合を作る", "試合に参加する", "チャットであいさつ"].map((t) => (
            <li key={t}>
              <span className="clear-check">
                <Icon name="check" size={14} />
              </span>
              {t}
            </li>
          ))}
        </ul>
      </div>
      <div className="footer">
        <button className="btn" onClick={onDone}>
          本番の試合を探す
        </button>
      </div>
    </div>
  );
}

const CONFETTI = ["#ff5fa2", "#2ab3ff", "#14c38e", "#f5b82e", "#ffffff", "#1d5bff"];
