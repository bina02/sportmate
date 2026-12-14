import type { ReactNode } from "react";
import { Link } from "react-router";
import { GAME_STATUS_LABELS, JOIN_POLICY_SHORT, SKILL_LEVEL_LABELS } from "../labels";
import { formatGameTime } from "../time";
import type { GameSummary } from "../types/api";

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
      <span className="tag gray">{SKILL_LEVEL_LABELS[game.skill_level]}</span>
      {game.status === "CANCELLED" || game.status === "FINISHED" ? (
        <span className="tag danger">{GAME_STATUS_LABELS[game.status]}</span>
      ) : (
        game.remaining === 0 && <span className="tag warn">満員</span>
      )}
    </div>
  );
}

/** A game in a list. `tags` replaces the default tags; `children` adds a footer row. */
export function GameCard({ game, tags, children }: { game: GameSummary; tags?: ReactNode; children?: ReactNode }) {
  const seats = seatSummary(game);
  const body = (
    <>
      {tags ?? <GameTags game={game} />}
      <div className="title">{game.title}</div>
      <div className="muted">
        {formatGameTime(game.starts_at, game.ends_at)}・{game.place_name}
      </div>
      {!children && (
        <div className="row between">
          <span className="count">{seats.count}</span>
          {seats.left && <span className={seats.full ? "seats full" : "seats"}>{seats.left}</span>}
        </div>
      )}
    </>
  );
  if (children) {
    return (
      <div className="card game-card">
        <Link to={`/games/${game.id}`} className="card-link">
          {body}
        </Link>
        {children}
      </div>
    );
  }
  return (
    <Link to={`/games/${game.id}`} className="card game-card">
      {body}
    </Link>
  );
}
