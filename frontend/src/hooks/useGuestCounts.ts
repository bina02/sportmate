import { useQuery } from "@tanstack/react-query";
import { getRoster } from "../api/participations";
import { useAuth } from "./useAuth";
import { rosterKey } from "./useParticipation";

const NONE = new Map<number, number>();

/** Guests each seated player of a game brings, by user id (only those with guests). */
export function useGuestCounts(gameId: number | undefined): Map<number, number> {
  const { user } = useAuth();
  // The same cache entry as the game page's roster.
  const roster = useQuery({
    queryKey: rosterKey(gameId ?? NaN, user?.id),
    queryFn: () => getRoster(gameId!),
    enabled: gameId !== undefined && Number.isInteger(gameId),
  });
  const joined = roster.data?.joined;
  if (!joined) return NONE;
  return new Map(joined.filter((p) => p.guest_count > 0).map((p) => [p.user.id, p.guest_count]));
}
