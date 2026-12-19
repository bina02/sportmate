import type { AttendanceSheet, CheckIn, CheckInCode, LeaveReason } from "../types/api";
import { apiGet, apiPost } from "./client";

const base = (gameId: number) => `/games/${gameId}`;

export type Position = { lat: number; lng: number; accuracy_m: number };

export const getAttendance = (gameId: number) => apiGet<AttendanceSheet>(`${base(gameId)}/attendance`);
export const checkInByPosition = (gameId: number, position: Position) =>
  apiPost<CheckIn>(`${base(gameId)}/check-in`, { position });
export const checkInByCode = (gameId: number, code: string) => apiPost<CheckIn>(`${base(gameId)}/check-in`, { code });
export const getCheckInCode = (gameId: number) => apiGet<CheckInCode>(`${base(gameId)}/check-in/code`);
export const leaveEarly = (gameId: number, reason: LeaveReason) =>
  apiPost<void>(`${base(gameId)}/check-in/leave`, { reason });
/** Host only: a checked-in player left during the game. `null` takes it back. */
export const recordLeave = (gameId: number, userId: number, reason: LeaveReason | null) =>
  apiPost<void>(`${base(gameId)}/early-leaves`, { user_id: userId, reason });
/** Host only: whether the guests a player brought came. `false` counts as the player's no-show. */
export const reportGuests = (gameId: number, userId: number, came: boolean) =>
  apiPost<void>(`${base(gameId)}/guest-attendance`, { user_id: userId, came });
export const answerAttendance = (gameId: number, userId: number, attended: boolean) =>
  apiPost<void>(`${base(gameId)}/attendance-confirmations`, { user_id: userId, attended });
