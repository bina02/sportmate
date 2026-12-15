import type { MyGame, Participation, Roster } from "../types/api";
import { apiDelete, apiGet, apiPost } from "./client";

const base = (gameId: number) => `/games/${gameId}/participations`;

export const getRoster = (gameId: number) => apiGet<Roster>(base(gameId));
export const joinGame = (gameId: number, companionIds: number[]) =>
  apiPost<Participation[]>(base(gameId), { companion_ids: companionIds });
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
