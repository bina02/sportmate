import type { UrgentCallState } from "../types/api";
import { apiDelete, apiGet, apiPost } from "./client";

const base = (gameId: number) => `/games/${gameId}/urgent-call`;

/** Whether the game is calling for substitutes (急募), and what the viewer can do about it. */
export const getUrgentCall = (gameId: number) => apiGet<UrgentCallState>(base(gameId));
/** Host only: ask for `seats` substitutes while the game is on. */
export const openUrgentCall = (gameId: number, seats: number) => apiPost<UrgentCallState>(base(gameId), { seats });
/** Host only: stop taking substitutes. */
export const closeUrgentCall = (gameId: number) => apiDelete(base(gameId));
/** Take a seat from the open call. First come, first served. */
export const acceptUrgentCall = (gameId: number) => apiPost<void>(`${base(gameId)}/accept`);
