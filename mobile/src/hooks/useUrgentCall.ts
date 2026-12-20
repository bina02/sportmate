import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { acceptUrgentCall, closeUrgentCall, getUrgentCall, openUrgentCall } from "../api/urgentCall";
import type { GameDetail } from "../types/api";
import { gameKey } from "./useGameDetail";
import { useNow } from "./useNow";
import { useAuth } from "./useAuth";
import { myGamesKey } from "./useMyGames";

/**
 * The game's call for substitutes (急募). Only asked for while the game is being
 * played: before the start people join the usual way, and after the end nobody can.
 */
export function useUrgentCall(game: GameDetail) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const key = [...gameKey(game.id), "urgent-call", user?.id ?? null] as const;
  const now = useNow(15_000);
  const underWay =
    (game.status === "OPEN" || game.status === "CONFIRMED") &&
    now >= new Date(game.starts_at).getTime() &&
    now <= new Date(game.ends_at).getTime();

  const state = useQuery({
    queryKey: key,
    queryFn: () => getUrgentCall(game.id),
    enabled: underWay,
    // Seats go to whoever is first, and players check in or leave meanwhile.
    refetchInterval: 15_000,
  });
  // The roster and the check-in screen show the substitute too.
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: gameKey(game.id) });
    queryClient.invalidateQueries({ queryKey: myGamesKey });
  };

  const open = useMutation({ mutationFn: (seats: number) => openUrgentCall(game.id, seats), onSettled: refresh });
  const close = useMutation({ mutationFn: () => closeUrgentCall(game.id), onSettled: refresh });
  const accept = useMutation({ mutationFn: () => acceptUrgentCall(game.id), onSettled: refresh });

  return {
    state: underWay ? state.data : undefined,
    open: open.mutate,
    close: () => close.mutate(),
    accept: (then: () => void) => accept.mutate(undefined, { onSuccess: then }),
    busy: open.isPending || close.isPending || accept.isPending,
    error: open.error ?? close.error ?? accept.error,
  };
}
