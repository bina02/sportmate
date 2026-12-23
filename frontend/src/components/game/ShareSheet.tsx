import { useState } from "react";
import { formatGameTime } from "../../time";
import type { GameDetail } from "../../types/api";
import { Icon } from "../ui/Icon";
import { LineMark } from "../ui/LineMark";
import { Sheet } from "../ui/Sheet";
import { XMark } from "../ui/XMark";

/** The game's link, the text for LINE and the post for X. */
export function shareTexts(game: GameDetail) {
  const url = `${window.location.origin}/games/${game.id}`;
  const when = `${formatGameTime(game.starts_at, game.ends_at)}・${game.place_name}`;
  // X reaches people the host doesn't know yet, so the post carries a hashtag
  // like 「#フットサル募集」 that players search for.
  const hashtag = `#${game.sport.name.replace(/[\s\p{P}\p{S}]/gu, "")}募集`;
  return { url, about: `${game.title}\n${when}`, text: `${game.title}\n${when}\n${url}`, post: `${game.title}\n${when}\n${hashtag}` };
}

/** Share the game: LINE, X and the link side by side, and the phone's own share menu where there is one. */
export function ShareSheet({ game, onClose }: { game: GameDetail; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  const { url, about, text, post } = shareTexts(game);
  const native = typeof navigator.share === "function";
  return (
    <Sheet title="試合を共有" onClose={onClose}>
      <div className="share-targets">
        <a className="share-target" href={`https://line.me/R/share?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">
          <span className="share-icon line">
            <LineMark size={28} />
          </span>
          LINE
        </a>
        <a
          className="share-target"
          href={`https://x.com/intent/post?text=${encodeURIComponent(post)}&url=${encodeURIComponent(url)}`}
          target="_blank"
          rel="noreferrer"
        >
          <span className="share-icon x">
            <XMark size={20} />
          </span>
          X
        </a>
        <button className="share-target" onClick={() => navigator.clipboard?.writeText(url).then(() => setCopied(true))}>
          <span className="share-icon">{copied ? <Icon name="check" /> : <Icon name="link" />}</span>
          {copied ? "コピー済み" : "リンク"}
        </button>
        {native && (
          <button className="share-target" onClick={() => navigator.share({ title: game.title, text: about, url }).catch(() => {})}>
            <span className="share-icon">
              <Icon name="more" />
            </span>
            その他
          </button>
        )}
      </div>
    </Sheet>
  );
}
