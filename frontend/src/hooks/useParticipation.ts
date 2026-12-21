import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  acceptSeatOffer,
  approveGuests,
  approveRequest,
  confirmInvitation,
  getRoster,
  joinGame,
  leaveGame,
  reduceGuests,
  rejectGuests,
  rejectRequest,
  removePlayer,
} from "../api/participations";
import { showConfirmBanner } from "../confirmBanner";
import { gameKey } from "./useGameDetail";
import { useAuth } from "./useAuth";
import { myGamesKey } from "./useMyGames";

// Under the game's key, so refreshing the game refreshes its roster too. The viewer is
// part of the key because the response depends on who is asking.
export const rosterKey = (gameId: number, viewerId: number | undefined) =>
  [...gameKey(gameId), "roster", viewerId ?? null] as const;

export function useParticipation(gameId: number) {
  const { user } = useAuth();
  const queryClient = useQueryClient();

  const roster = useQuery({
    queryKey: rosterKey(gameId, user?.id),
    queryFn: () => getRoster(gameId),
    enabled: Number.isInteger(gameId),
    // A seat held for a waiting player has a deadline of a few minutes, and the roster
    // changes without the viewer doing anything, so keep it fresh while it is on screen.
    refetchInterval: 30_000,
  });

  // Seat counts change on the detail page and in the list.
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: gameKey(gameId) });
    queryClient.invalidateQueries({ queryKey: ["games"] });
    queryClient.invalidateQueries({ queryKey: myGamesKey });
  };

  const seated = () => showConfirmBanner({ gameId, title: "参加が確定しました" });

  const join = useMutation({
    mutationFn: (guests: number) => joinGame(gameId, guests),
    onSuccess: (entries) => {
      refresh();
      // A 自由参加 game seats the player at once and sends them no notification.
      if (entries.some((e) => e.user.id === user?.id && e.status === "JOINED")) seated();
    },
  });
  const fewerGuests = useMutation({
    mutationFn: (guests: number) => reduceGuests(gameId, guests),
    onSuccess: refresh,
  });
  const leave = useMutation({ mutationFn: () => leaveGame(gameId), onSuccess: refresh });
  // On failure too: the offer has run out and the roster no longer shows it.
  const accept = useMutation({ mutationFn: () => acceptSeatOffer(gameId), onSettled: refresh, onSuccess: () => seated() });
  const confirm = useMutation({ mutationFn: () => confirmInvitation(gameId), onSettled: refresh, onSuccess: () => seated() });
  const remove = useMutation({
    mutationFn: (participationId: number) => removePlayer(gameId, participationId),
    onSuccess: refresh,
  });
  const answer = useMutation({
    mutationFn: ({ participationId, approve }: { participationId: number; approve: boolean }) =>
      approve ? approveRequest(gameId, participationId) : rejectRequest(gameId, participationId),
    onSuccess: refresh,
  });
  const guestAnswer = useMutation({
    mutationFn: ({ participationId, approve }: { participationId: number; approve: boolean }) =>
      approve ? approveGuests(gameId, participationId) : rejectGuests(gameId, participationId),
    onSuccess: refresh,
  });

  return {
    roster,
    /** Apply for a seat, plus one per guest; `onDone` runs once the application is in. */
    join: (guests: number, onDone?: () => void) => join.mutate(guests, { onSuccess: onDone }),
    /** Bring fewer guests (at once), or ask the host for more; the number brought now withdraws the ask. */
    reduceGuests: (guests: number, onDone?: () => void) => fewerGuests.mutate(guests, { onSuccess: onDone }),
    /** Host only: bring more or fewer guests to their own game. More take free seats at once. */
    setGuests: (guests: number) => fewerGuests.mutate(guests),
    resetJoin: () => join.reset(),
    leave: (onDone?: () => void) => leave.mutate(undefined, { onSuccess: onDone }),
    acceptOffer: () => accept.mutate(),
    /** Say yes to a friend who applied with the viewer. */
    confirm: () => confirm.mutate(),
    /** Host only: take a player out of the game. */
    remove: (participationId: number, onDone?: () => void) => remove.mutate(participationId, { onSuccess: onDone }),
    approve: (participationId: number) => answer.mutate({ participationId, approve: true }),
    reject: (participationId: number) => answer.mutate({ participationId, approve: false }),
    /** Host only: answer a player who asks to bring more guests. */
    approveGuests: (participationId: number) => guestAnswer.mutate({ participationId, approve: true }),
    rejectGuests: (participationId: number) => guestAnswer.mutate({ participationId, approve: false }),
    busy: join.isPending || fewerGuests.isPending || leave.isPending || answer.isPending || guestAnswer.isPending || accept.isPending || confirm.isPending || remove.isPending,
    error: join.error ?? fewerGuests.error ?? leave.error ?? answer.error ?? guestAnswer.error ?? accept.error ?? confirm.error ?? remove.error,
  };
}
