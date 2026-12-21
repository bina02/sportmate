import type { MonthRecord, MyGame, OverlappingGame, Participation, Roster } from "../types/api";
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";

const base = (gameId: number) => `/games/${gameId}/participations`;

export const getRoster = (gameId: number) => apiGet<Roster>(base(gameId));
/** `guests`: friends without an account coming along; the player answers for them. */
export const joinGame = (gameId: number, guests = 0) => apiPost<Participation[]>(base(gameId), { guests });
/** Bring fewer guests; their seats go to the waitlist. The host may also set more for their own game. */
export const reduceGuests = (gameId: number, guests: number) => apiPatch<void>(`${base(gameId)}/me`, { guests });
export const leaveGame = (gameId: number) => apiDelete(`${base(gameId)}/me`);
export const confirmInvitation = (gameId: number) => apiPost<void>(`${base(gameId)}/me/confirm`);
export const removePlayer = (gameId: number, participationId: number) =>
  apiPost<void>(`${base(gameId)}/${participationId}/remove`);
export const acceptSeatOffer = (gameId: number) => apiPost<void>(`${base(gameId)}/me/offer/accept`);
export const approveRequest = (gameId: number, participationId: number) =>
  apiPost<void>(`${base(gameId)}/${participationId}/approve`);
export const rejectRequest = (gameId: number, participationId: number) =>
  apiPost<void>(`${base(gameId)}/${participationId}/reject`);

export const listMyGames = (when: "upcoming" | "past") => apiGet<MyGame[]>("/users/me/games", { when, limit: 100 });
/** The player's own live games that overlap a slot (ISO instants). */
export const getOverlappingGames = (startsAt: string, endsAt: string) =>
  apiGet<OverlappingGame[]>("/users/me/games/overlapping", { starts_at: startsAt, ends_at: endsAt });
/** 〇月の記録 on home, counted on the server. */
export const getMonthRecord = () => apiGet<MonthRecord>("/users/me/games/record");
