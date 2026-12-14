import type { GameSummary } from "../types/api";

export function SeatCount({ game }: { game: Pick<GameSummary, "capacity" | "current_count" | "remaining"> }) {
  if (game.remaining === 0) return <span className="seats full">満員</span>;
  return (
    <span className="seats">
      {game.current_count}/{game.capacity}人<small>残り{game.remaining}</small>
    </span>
  );
}
