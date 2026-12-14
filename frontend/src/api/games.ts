import type { GameCreate, GameDetail, GameSummary } from "../types/api";
import { apiGet, apiPost } from "./client";

export type GameQuery = { sport?: string; area?: string; date_from?: string; date_to?: string; has_seats?: boolean };

export const searchGames = ({ has_seats, ...query }: GameQuery) =>
  apiGet<GameSummary[]>("/games", { ...query, has_seats: has_seats ? "true" : undefined, limit: 100 });
export const getGame = (id: number) => apiGet<GameDetail>(`/games/${id}`);
export const createGame = (body: GameCreate) => apiPost<GameDetail>("/games", body);
