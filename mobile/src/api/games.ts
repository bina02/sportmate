import type { GameCreate, GameDetail, GameSummary } from "../types/api";
import { apiDelete, apiGet, apiPatch, apiPost, apiUpload, type UploadFile } from "./client";

export type GameQuery = {
  sport?: string;
  /** Comma-separated sport codes: games of any of them. */
  sports?: string;
  area?: string;
  date_from?: string;
  date_to?: string;
  /** Only games starting in the next N hours. */
  within_hours?: number;
  has_seats?: boolean;
  friends?: boolean;
  /** Leave out games the viewer hosts or has applied to. */
  exclude_mine?: boolean;
  /** "near" needs lat and lng. */
  sort?: "soon" | "near";
  lat?: number;
  lng?: number;
  radius_km?: number;
  limit?: number;
};

export const searchGames = ({ has_seats, friends, exclude_mine, sort, limit = 100, ...query }: GameQuery) =>
  apiGet<GameSummary[]>("/games", {
    ...query,
    sort: sort === "near" ? "near" : undefined,
    has_seats: has_seats ? "true" : undefined,
    friends: friends ? "true" : undefined,
    exclude_mine: exclude_mine ? "true" : undefined,
    limit,
  });
export const getGame = (id: number) => apiGet<GameDetail>(`/games/${id}`);
export const createGame = (body: GameCreate) => apiPost<GameDetail>("/games", body);
/** Host only. Calls the game off; `note` is shown to everyone in it. */
/**
 * Host only. Changes that cannot hurt the players already in: the words, more seats, a
 * lower minimum. Fields left out stay; "" clears an optional text.
 */
export type GameEdit = {
  title?: string;
  tagline?: string;
  court_no?: string;
  notes?: string;
  capacity?: number;
  min_players?: number;
};
export const editGame = (id: number, changes: GameEdit) => apiPatch<GameDetail>(`/games/${id}`, changes);
export const cancelGame = (id: number, note: string) => apiPost<void>(`/games/${id}/cancel`, { note: note.trim() || null });
/** Host only. The venue is booked (予約完了); `courtNo` replaces the court number when given. */
export const markBooked = (id: number, courtNo: string) =>
  apiPost<GameDetail>(`/games/${id}/booked`, { court_no: courtNo.trim() || null });
/** Host only. The photo at the top of the game, in place of the sport's preset picture. */
export const uploadCover = (id: number, file: UploadFile) =>
  apiUpload<GameDetail>(`/games/${id}/cover`, file, "PUT");
/** Host only. Back to the sport's preset picture. */
export const deleteCover = (id: number) => apiDelete<GameDetail>(`/games/${id}/cover`);
