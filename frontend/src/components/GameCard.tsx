import type { ReactNode } from "react";
import { Link } from "react-router";
import { GAME_LEVEL_LABELS, GAME_STATUS_LABELS, JOIN_POLICY_SHORT } from "../labels";
import { formatGameTime } from "../time";
import type { GameSummary } from "../types/api";
import { SportCover } from "./ui/SportCover";

/** "850m", "2.3km", "14km". */
export function formatDistance(metres: number) {
  if (metres < 1000) return `${Math.max(10, Math.round(metres / 10) * 10)}m`;
  if (metres < 10_000) return `${(metres / 1000).toFixed(1)}km`;
  return `${Math.round(metres / 1000)}km`;
}

/** "10人中7人参加" and what is left, as shown on lists and the detail page. */
export function seatSummary(game: Pick<GameSummary, "capacity" | "current_count" | "remaining" | "status">) {
  const count = `${game.capacity}人中${game.current_count}人参加`;
  if (game.status === "CANCELLED" || game.status === "FINISHED") return { count, left: null, full: false };
  if (game.remaining === 0) return { count, left: "満員・キャンセル待ちで申込可", full: true };
  return { count, left: `残り${game.remaining}枠`, full: false };
}

export function GameTags({ game, extra }: { game: GameSummary; extra?: ReactNode }) {
  return (
    <div className="row wrap">
      {extra}
      <span className="tag">{game.sport.name}</span>
      <span className="tag gray">{JOIN_POLICY_SHORT[game.join_policy]}</span>
      <span className="tag gray">{GAME_LEVEL_LABELS[game.skill_level]}</span>
      {game.status === "CANCELLED" || game.status === "FINISHED" ? (
        <span className="tag danger">{GAME_STATUS_LABELS[game.status]}</span>
      ) : (
        <>
          {game.remaining === 0 && <span className="tag warn">満員</span>}
          {game.booking_status === "PENDING" && <span className="tag warn">会場予約前</span>}
        </>
      )}
    </div>
  );
}

/** "急募・あと1人": the game is on and its host is calling for substitutes right now. */
export function UrgentTag({ game }: { game: GameSummary }) {
  if (game.urgent_seats == null) return null;
  return <span className="tag urgent">急募・あと{game.urgent_seats}人</span>;
}

/** On a list only what is out of the ordinary: a call for substitutes, full, cancelled,
 * needs approval, venue not booked. */
function ListTags({ game }: { game: GameSummary }) {
  if (game.urgent_seats != null) {
    return (
      <div className="row wrap">
        <UrgentTag game={game} />
        <span className="tag gray">開催中・今から参加できます</span>
      </div>
    );
  }
  const ended = game.status === "CANCELLED" || game.status === "FINISHED";
  const unbooked = !ended && game.booking_status === "PENDING";
  if (!ended && game.remaining > 0 && game.join_policy === "FREE" && !unbooked) return null;
  return (
    <div className="row wrap">
      {ended ? (
        <span className="tag danger">{GAME_STATUS_LABELS[game.status]}</span>
      ) : (
        game.remaining === 0 && <span className="tag warn">満員・キャンセル待ち</span>
      )}
      {!ended && game.join_policy === "APPROVAL" && <span className="tag gray">{JOIN_POLICY_SHORT[game.join_policy]}</span>}
      {unbooked && <span className="tag warn">会場予約前</span>}
    </div>
  );
}

/** How full the game is, as a thin bar. */
export function SeatBar({ game }: { game: Pick<GameSummary, "capacity" | "current_count" | "remaining"> }) {
  const pct = Math.min(100, Math.round((game.current_count / Math.max(1, game.capacity)) * 100));
  return (
    <div className={game.remaining === 0 ? "seat-bar full" : "seat-bar"} aria-hidden>
      <i style={{ width: `${pct}%` }} />
    </div>
  );
}

/** A game in a list: its picture, then time, title and seats. `tags` replaces the
 * default tags; `children` adds a footer row; `to` replaces the link to the game's page. */
export function GameCard({ game, tags, children, to = `/games/${game.id}` }: { game: GameSummary; tags?: ReactNode; children?: ReactNode; to?: string }) {
  const body = (
    <div className="game-row">
      <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="thumb" />
      <div className="grow stack tight game-text">
        <span className="when">{formatGameTime(game.starts_at, game.ends_at)}</span>
        <div className="title">{game.title}</div>
        {game.tagline && <div className="tagline ellipsis">{game.tagline}</div>}
        <div className="meta-line">
          {game.distance_m != null && <span className="nowrap distance">{formatDistance(game.distance_m)}</span>}
          <span className="ellipsis">{game.place_name}</span>
          <span className="nowrap">{GAME_LEVEL_LABELS[game.skill_level]}</span>
          <span className="nowrap">
            {game.current_count}/{game.capacity}人
          </span>
        </div>
        {tags ?? <ListTags game={game} />}
        {!children && <SeatBar game={game} />}
      </div>
    </div>
  );
  if (children) {
    return (
      <div className="card game-card">
        <Link to={to} className="card-link">
          {body}
        </Link>
        {children}
      </div>
    );
  }
  return (
    <Link to={to} className="card game-card">
      {body}
    </Link>
  );
}

/** A big picture card for the top of home. */
export function FeaturedGameCard({ game }: { game: GameSummary }) {
  const seats = seatSummary(game);
  return (
    <Link to={`/games/${game.id}`} className="featured-card">
      <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="card">
        <div className="featured-text">
          <div className="row wrap">
            <UrgentTag game={game} />
            <span className="tag on-photo strong-tag">{game.sport.name}</span>
            <span className="tag on-photo">{GAME_LEVEL_LABELS[game.skill_level]}</span>
          </div>
          <div className="featured-title">{game.title}</div>
          {game.tagline && <div className="featured-tagline ellipsis">{game.tagline}</div>}
          <div className="featured-meta">
            {formatGameTime(game.starts_at, game.ends_at)}・{game.place_name}
          </div>
          <div className="row between">
            <span className="featured-seats">{seats.count}</span>
            {game.urgent_seats != null ? (
              <span className="featured-left">開催中・今から参加できます</span>
            ) : (
              seats.left && <span className="featured-left">{seats.left}</span>
            )}
          </div>
        </div>
      </SportCover>
    </Link>
  );
}
