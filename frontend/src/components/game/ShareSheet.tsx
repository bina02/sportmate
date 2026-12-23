import { useState, type ReactNode } from "react";
import { formatGameTime } from "../../time";
import type { GameDetail } from "../../types/api";
import { Icon } from "../ui/Icon";
import { LineMark } from "../ui/LineMark";
import { Sheet } from "../ui/Sheet";
import { XMark } from "../ui/XMark";

/** The game's link, the text for LINE, mail and messages, and the post for X. */
export function shareTexts(game: GameDetail) {
  const url = `${window.location.origin}/games/${game.id}`;
  const when = `${formatGameTime(game.starts_at, game.ends_at)}・${game.place_name}`;
  // X reaches people the host doesn't know yet, so the post carries a hashtag
  // like 「#フットサル募集」 that players search for.
  const hashtag = `#${game.sport.name.replace(/[\s\p{P}\p{S}]/gu, "")}募集`;
  return { url, about: `${game.title}\n${when}`, text: `${game.title}\n${when}\n${url}`, post: `${game.title}\n${when}\n${hashtag}` };
}

/** Share the game: a row of round app icons, and below a line, copying the link. */
export function ShareSheet({ game, onClose }: { game: GameDetail; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const { url, about, text, post } = shareTexts(game);
  const native = typeof navigator.share === "function";
  const body = encodeURIComponent(text);
  return (
    <Sheet title="共有" onClose={onClose}>
      <div className="share-targets">
        <Target label="LINE" tone="line" href={`https://line.me/R/share?text=${body}`}>
          <LineMark size={30} />
        </Target>
        <Target label="X" tone="x" href={`https://x.com/intent/post?text=${encodeURIComponent(post)}&url=${encodeURIComponent(url)}`}>
          <XMark size={22} />
        </Target>
        <Target label="メール" tone="mail" href={`mailto:?subject=${encodeURIComponent(game.title)}&body=${body}`}>
          <Icon name="mail" size={24} />
        </Target>
        {/* "sms:?&body=" opens the message app with the text on both iPhone and Android. */}
        <Target label="メッセージ" tone="sms" href={`sms:?&body=${body}`}>
          <Icon name="chat" size={24} />
        </Target>
        {native && (
          <Target label="その他" onClick={() => navigator.share({ title: game.title, text: about, url }).catch(() => {})}>
            <Icon name="more" size={24} />
          </Target>
        )}
      </div>
      <div className="share-divider" />
      <button className="share-copy" onClick={() => navigator.clipboard?.writeText(url).then(() => setCopied(true))}>
        <span className="share-icon">
          <Icon name={copied ? "check" : "copy"} />
        </span>
        {copied ? "リンクをコピーしました" : "リンクをコピー"}
      </button>
    </Sheet>
  );
}

function Target({ label, tone, href, onClick, children }: { label: string; tone?: string; href?: string; onClick?: () => void; children: ReactNode }) {
  const icon = <span className={tone ? `share-icon ${tone}` : "share-icon"}>{children}</span>;
  return href ? (
    <a className="share-target" href={href} target={href.startsWith("http") ? "_blank" : undefined} rel="noreferrer">
      {icon}
      {label}
    </a>
  ) : (
    <button className="share-target" onClick={onClick}>
      {icon}
      {label}
    </button>
  );
}
