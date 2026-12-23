import type { ReactNode } from "react";
import { GAME_LEVEL_LABELS, JOIN_POLICY_SHORT } from "../../labels";
import type { GameSummary } from "../../types/api";
import { SportCover } from "../ui/SportCover";

/** The top of a game's page: its picture with the title, and what kind of game it is in one line. */
export function GameHero({ game, badge, children }: { game: GameSummary; badge?: ReactNode; children?: ReactNode }) {
  return (
    <SportCover sport={game.sport} seed={game.id} photo={game.cover_url} variant="hero">
      {children}
      <div className="hero-text">
        {badge && <div className="row">{badge}</div>}
        <h2 className="hero-title">{game.title}</h2>
        {game.tagline && <p className="hero-tagline">{game.tagline}</p>}
        <p className="hero-sub">{[game.sport.name, GAME_LEVEL_LABELS[game.skill_level], JOIN_POLICY_SHORT[game.join_policy]].join("・")}</p>
      </div>
    </SportCover>
  );
}
