import { Link } from "react-router";

/** 情報 / チャット, shown to the players seated in a game. */
export function GameTabs({ gameId, active }: { gameId: number; active: "info" | "chat" }) {
  return (
    <nav className="tabs" aria-label="試合">
      <Link to={`/games/${gameId}`} replace aria-current={active === "info" ? "page" : undefined}>
        情報
      </Link>
      <Link to={`/games/${gameId}/chat`} replace aria-current={active === "chat" ? "page" : undefined}>
        チャット
      </Link>
    </nav>
  );
}
