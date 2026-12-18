import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  answerAttendance,
  reportGuests,
  checkInByCode,
  checkInByPosition,
  getAttendance,
  getCheckInCode,
  leaveEarly,
  type Position,
} from "../api/attendance";
import type { LeaveReason } from "../types/api";
import { gameKey } from "./useGameDetail";
import { useAuth } from "./useAuth";

/** One reading of the device's position. It is sent once and not kept. */
function currentPosition(): Promise<Position> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) return reject(new Error("geolocation unavailable"));
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => resolve({ lat: coords.latitude, lng: coords.longitude, accuracy_m: coords.accuracy }),
      reject,
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 0 },
    );
  });
}

/** Check-in state of a game for one of its seated players; `sheet` is undefined for anyone else. */
export function useAttendance(gameId: number, seated: boolean) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const key = [...gameKey(gameId), "attendance", user?.id ?? null] as const;

  const sheet = useQuery({
    queryKey: key,
    queryFn: () => getAttendance(gameId),
    enabled: seated,
    retry: false,
    // Other players check in while this screen is open.
    refetchInterval: 30_000,
  });
  const refresh = () => queryClient.invalidateQueries({ queryKey: key });

  const checkedIn = !!sheet.data?.me.checked_in;
  const windowOpen = !!sheet.data && new Date() <= new Date(sheet.data.check_in_closes_at);
  // The code is valid for 45 seconds; a new one every 30 keeps the one on screen usable.
  const code = useQuery({
    queryKey: [...key, "code"],
    queryFn: () => getCheckInCode(gameId),
    enabled: checkedIn && windowOpen,
    refetchInterval: 30_000,
    retry: false,
  });

  const byPosition = useMutation({
    mutationFn: async () => checkInByPosition(gameId, await currentPosition()),
    onSuccess: refresh,
  });
  const byCode = useMutation({ mutationFn: (value: string) => checkInByCode(gameId, value), onSuccess: refresh });
  const leave = useMutation({ mutationFn: (reason: LeaveReason) => leaveEarly(gameId, reason), onSuccess: refresh });
  const answer = useMutation({
    mutationFn: ({ userId, attended }: { userId: number; attended: boolean }) =>
      answerAttendance(gameId, userId, attended),
    onSuccess: refresh,
  });

  const guests = useMutation({
    mutationFn: ({ userId, came }: { userId: number; came: boolean }) => reportGuests(gameId, userId, came),
    onSuccess: refresh,
  });

  return {
    sheet: sheet.data,
    code: code.data?.code,
    checkInByPosition: () => byPosition.mutate(),
    checkInByCode: byCode.mutate,
    leaveEarly: leave.mutate,
    answer: (userId: number, attended: boolean) => answer.mutate({ userId, attended }),
    /** Host only: say whether a player's guests came. */
    reportGuests: (userId: number, came: boolean) => guests.mutate({ userId, came }),
    busy: byPosition.isPending || byCode.isPending || leave.isPending || answer.isPending || guests.isPending,
    error: byPosition.error ?? byCode.error ?? leave.error ?? answer.error ?? guests.error,
  };
}
