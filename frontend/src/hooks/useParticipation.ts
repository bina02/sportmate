import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { scheduleConflictIds } from "../api/errors";
import { acceptSeatOffer, approveRequest, getRoster, joinGame, leaveGame, rejectRequest } from "../api/participations";
import { listMyFriends } from "../api/users";
import { gameKey } from "./useGameDetail";
import { useAuth } from "./useAuth";

export const MAX_COMPANIONS = 3;

// Under the game's key, so refreshing the game refreshes its roster too. The viewer is
// part of the key because the response depends on who is asking.
export const rosterKey = (gameId: number, viewerId: number | undefined) =>
  [...gameKey(gameId), "roster", viewerId ?? null] as const;

export function useParticipation(gameId: number) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [companionIds, setCompanionIds] = useState<number[]>([]);

  const roster = useQuery({
    queryKey: rosterKey(gameId, user?.id),
    queryFn: () => getRoster(gameId),
    enabled: Number.isInteger(gameId),
    // A seat held for a waiting player has a deadline of a few minutes, and the roster
    // changes without the viewer doing anything, so keep it fresh while it is on screen.
    refetchInterval: 30_000,
  });
  const friends = useQuery({ queryKey: ["friends"], queryFn: listMyFriends, enabled: !!user });

  // Seat counts change on the detail page and in the list.
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: gameKey(gameId) });
    queryClient.invalidateQueries({ queryKey: ["games"] });
  };

  const join = useMutation({
    mutationFn: (ids: number[]) => joinGame(gameId, ids),
    onSuccess: () => {
      setCompanionIds([]);
      refresh();
    },
  });
  const leave = useMutation({ mutationFn: () => leaveGame(gameId), onSuccess: refresh });
  // On failure too: the offer has run out and the roster no longer shows it.
  const accept = useMutation({ mutationFn: () => acceptSeatOffer(gameId), onSettled: refresh });
  const answer = useMutation({
    mutationFn: ({ participationId, approve }: { participationId: number; approve: boolean }) =>
      approve ? approveRequest(gameId, participationId) : rejectRequest(gameId, participationId),
    onSuccess: refresh,
  });

  const toggleCompanion = (id: number) => {
    join.reset();
    setCompanionIds((ids) =>
      ids.includes(id) ? ids.filter((x) => x !== id) : ids.length < MAX_COMPANIONS ? [...ids, id] : ids,
    );
  };

  // Friends in the last request who already have a game at this time. When it is only
  // friends (not the player), the request can be sent again without them.
  const conflictIds = scheduleConflictIds(join.error);
  const busyFriends = (friends.data ?? []).filter((f) => conflictIds.includes(f.id));
  const selfBusy = !!user && conflictIds.includes(user.id);
  const joinWithoutBusyFriends = () => {
    const rest = companionIds.filter((id) => !conflictIds.includes(id));
    setCompanionIds(rest);
    join.mutate(rest);
  };

  return {
    roster,
    friends: friends.data ?? [],
    companionIds,
    toggleCompanion,
    join: () => join.mutate(companionIds),
    busyFriends: selfBusy ? [] : busyFriends,
    joinWithoutBusyFriends,
    leave: () => leave.mutate(),
    acceptOffer: () => accept.mutate(),
    approve: (participationId: number) => answer.mutate({ participationId, approve: true }),
    reject: (participationId: number) => answer.mutate({ participationId, approve: false }),
    busy: join.isPending || leave.isPending || answer.isPending || accept.isPending,
    error: join.error ?? leave.error ?? answer.error ?? accept.error,
  };
}
