import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useMyGames } from "../hooks/useMyGames";
import { checkInWindow, formatGameTime, formatTime, untilGame } from "../time";
import type { MyGame } from "../types/api";
import { Icon } from "./ui/Icon";
import { SportCover } from "./ui/SportCover";

/** The clock, ticking every 30 seconds so the check-in button shows up on time. */
function useNow(): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}

/**
 * The top of home for a player with a game coming up: the soonest game they are in
 * (as a player or the host), with check-in right there once it opens.
 * Nothing is shown when they have no game coming up.
 */
export function NextGameCard() {
  const { items } = useMyGames("joined");
  const now = useNow();
  // Seated players only: a friend who was brought along has not said yes yet.
  // A game they left partway through is over for them.
  const next = items.find((g) => !g.confirm_by && !g.left_early && new Date(g.game.ends_at).getTime() >= now);
  if (!next) return null;

  const { game } = next;
  const { opens, closes } = checkInWindow(game.starts_at);
  const live = now >= new Date(game.starts_at).getTime();

  return (
    <section className="card next-game" aria-label="次の試合">
      <div className="row between">
        <span className="next-game-label">次の試合</span>
        <span className={live ? "next-game-until live" : "next-game-until"}>
          {untilGame(game.starts_at, game.ends_at, now)}
        </span>
      </div>
      <Link to={`/games/${game.id}`} className="game-row plain-link">
        <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="thumb" />
        <div className="grow stack tight game-text">
          <span className="when">{formatGameTime(game.starts_at, game.ends_at)}</span>
          <div className="title">{game.title}</div>
          <div className="meta-line">
            <span className="ellipsis">{game.place_name}</span>
            <span className="nowrap">
              {game.current_count}/{game.capacity}人
            </span>
          </div>
          {/* The sport by name: the photo alone can mislead, and the place may be named after another sport. */}
          <div className="row">
            <span className="tag">{game.sport.name}</span>
            {next.is_host && <span className="tag">ホスト</span>}
          </div>
        </div>
      </Link>
      <CheckInRow mine={next} now={now} opens={opens} closes={closes} />
    </section>
  );
}

/** Where check-in stands: a button while it is open, otherwise when it opens or that it is done. */
function CheckInRow({ mine, now, opens, closes }: { mine: MyGame; now: number; opens: number; closes: number }) {
  const to = `/games/${mine.game.id}/check-in`;
  if (mine.checked_in) {
    return (
      <div className="row between next-game-foot">
        <span className="tag success">
          <Icon name="check" size={12} /> チェックイン済み
        </span>
        {now <= closes && (
          <Link to={to} className="btn2 small">
            <Icon name="qr" size={16} />
            コードを見せる
          </Link>
        )}
      </div>
    );
  }
  if (now >= opens && now <= closes) {
    return (
      <Link to={to} className="btn next-game-checkin">
        <Icon name="location" size={18} />
        チェックイン
        <span className="next-game-sub">{formatTime(new Date(closes).toISOString())}まで</span>
      </Link>
    );
  }
  if (now < opens) {
    return (
      <div className="row between next-game-foot">
        <span className="muted small">チェックインは{formatTime(new Date(opens).toISOString())}から会場で</span>
        <Link to={`/games/${mine.game.id}/chat`} className="btn2 small">
          <Icon name="chat" size={16} />
          チャット
        </Link>
      </div>
    );
  }
  return null;
}
