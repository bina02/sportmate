import type { HostTransfer } from "../types/api";
import { apiDelete, apiGet, apiPost } from "./client";

const base = (gameId: number) => `/games/${gameId}/host-transfer`;

export const getHostTransfer = (gameId: number) => apiGet<HostTransfer | null>(base(gameId));
export const requestHostTransfer = (gameId: number, userId: number) =>
  apiPost<HostTransfer>(base(gameId), { user_id: userId });
export const withdrawHostTransfer = (gameId: number) => apiDelete(base(gameId));
export const acceptHostTransfer = (gameId: number) => apiPost<void>(`${base(gameId)}/accept`);
export const declineHostTransfer = (gameId: number) => apiPost<void>(`${base(gameId)}/decline`);
