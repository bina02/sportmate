import { useQueries } from "@tanstack/react-query";
import { Link } from "react-router";
import { getRoster } from "../api/participations";
import { useAuth } from "../hooks/useAuth";
import { useMyGames } from "../hooks/useMyGames";
import { rosterKey } from "../hooks/useParticipation";
import { formatTime } from "../time";
import { Icon, type IconName } from "./ui/Icon";

type Todo = { key: string; to: string; icon: IconName; tone: "warn" | "blue" | "green"; title: string; sub: string; action: string };

/**
 * やること: what the player has to act on now, soonest deadline first —
 * a freed seat held for them, a friend's invitation to answer, join requests to approve as host.
 * Nothing is shown when there is nothing to do.
 */
export function HomeTodos() {
  const { user } = useAuth();
  const { games, offers } = useMyGames("joined");
  const upcoming = games.data ?? [];
  // Requests only wait in games the player hosts with approval on.
  const approving = upcoming.filter(
    (g) => g.is_host && g.game.join_policy === "APPROVAL" && g.game.status !== "CANCELLED" && g.game.status !== "FINISHED",
  );
  const rosters = useQueries({
    queries: approving.map((g) => ({
      queryKey: rosterKey(g.game.id, user?.id),
      queryFn: () => getRoster(g.game.id),
      refetchInterval: 60_000,
    })),
  });

  const todos: Todo[] = [
    ...offers.map((g) => ({
      key: `offer-${g.game.id}`,
      to: `/games/${g.game.id}/offer`,
      icon: "star" as const,
      tone: "warn" as const,
      title: "空きが出ました",
      sub: `${formatTime(g.offer_expires_at!)}までに承諾・${g.game.title}`,
      action: "承諾",
    })),
    ...upcoming
      .filter((g) => g.confirm_by)
      .map((g) => ({
        key: `invite-${g.game.id}`,
        to: `/games/${g.game.id}`,
        icon: "users" as const,
        tone: "blue" as const,
        title: "試合に誘われています",
        sub: `${formatTime(g.confirm_by!)}までに回答・${g.game.title}`,
        action: "回答",
      })),
    ...approving.flatMap((g, i) => {
      const count = rosters[i]?.data?.pending_count ?? 0;
      if (count === 0) return [];
      return [
        {
          key: `requests-${g.game.id}`,
          to: `/games/${g.game.id}`,
          icon: "check" as const,
          tone: "green" as const,
          title: `参加申請 ${count}件が承認待ち`,
          sub: `${g.game.title}(あなたがホスト)`,
          action: "確認",
        },
      ];
    }),
  ];
  if (todos.length === 0) return null;

  return (
    <section className="stack" aria-label="やること">
      <div className="section-head">
        <h2 className="section-title">
          やること<span className="count-pill">{todos.length}</span>
        </h2>
      </div>
      <div className="todo-list">
        {todos.map((t) => (
          <Link key={t.key} to={t.to} className="todo-row plain-link">
            <span className={`todo-icon ${t.tone}`}>
              <Icon name={t.icon} size={18} />
            </span>
            <span className="grow stack tight todo-text">
              <span className="todo-title">{t.title}</span>
              <span className="muted small ellipsis">{t.sub}</span>
            </span>
            <span className="todo-action">{t.action}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}
