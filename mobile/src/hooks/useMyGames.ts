import { useQuery } from "@tanstack/react-query";
import { listMyGames } from "../api/participations";
import { useAuth } from "./useAuth";

export type MyGamesTab = "joined" | "waiting" | "hosting" | "past";

export const myGamesKey = ["my-games"] as const;

/** The player's games for one tab of the マイ試合 screen. */
export function useMyGames(tab: MyGamesTab) {
  const { user } = useAuth();
  const when = tab === "past" ? "past" : "upcoming";
  const games = useQuery({
    queryKey: [...myGamesKey, when, user?.id ?? null],
    queryFn: () => listMyGames(when),
    enabled: !!user,
    // Held seats have a deadline of minutes; keep the list fresh while it is open.
    refetchInterval: 60_000,
  });
  const all = games.data ?? [];
  const items = all.filter((g) => {
    if (tab === "joined") return g.status === "JOINED";
    if (tab === "waiting") return g.status === "WAITLISTED" || g.status === "PENDING";
    if (tab === "hosting") return g.is_host;
    return true;
  });
  // A seat held for the player is the most urgent thing on the screen, whatever the tab.
  const offers = all.filter((g) => g.offer_expires_at);
  return { games, items, offers };
}
