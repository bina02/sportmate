import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  acceptHostTransfer,
  declineHostTransfer,
  getHostTransfer,
  requestHostTransfer,
  withdrawHostTransfer,
} from "../api/hostTransfers";
import { gameKey } from "./useGameDetail";
import { useAuth } from "./useAuth";

/** The open request to hand a game over, as its host or the player asked sees it. */
export function useHostTransfer(gameId: number, enabled: boolean) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const pending = useQuery({
    queryKey: [...gameKey(gameId), "host-transfer", user?.id ?? null],
    queryFn: () => getHostTransfer(gameId),
    enabled,
  });
  // Accepting changes the host shown on the game and what the roster returns.
  const refresh = () => queryClient.invalidateQueries({ queryKey: gameKey(gameId) });
  const request = useMutation({ mutationFn: (userId: number) => requestHostTransfer(gameId, userId), onSettled: refresh });
  const withdraw = useMutation({ mutationFn: () => withdrawHostTransfer(gameId), onSettled: refresh });
  const accept = useMutation({ mutationFn: () => acceptHostTransfer(gameId), onSettled: refresh });
  const decline = useMutation({ mutationFn: () => declineHostTransfer(gameId), onSettled: refresh });
  const all = [request, withdraw, accept, decline];

  return {
    pending: pending.data ?? null,
    request: request.mutate,
    withdraw: () => withdraw.mutate(),
    accept: () => accept.mutate(),
    decline: () => decline.mutate(),
    busy: all.some((m) => m.isPending),
    failed: all.some((m) => m.isError),
  };
}
