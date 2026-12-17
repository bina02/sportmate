import type { Conversation, Message } from "../types/api";
import { apiGet, apiPost } from "./client";

export const listConversations = () => apiGet<Conversation[]>("/conversations");
export const getUnreadCount = () => apiGet<{ unread_count: number }>("/conversations/unread-count");
export const openDm = (userId: number) => apiPost<Conversation>("/conversations/dm", { user_id: userId });
export const getGameConversation = (gameId: number) => apiGet<Conversation>(`/games/${gameId}/conversation`);
/** One page, oldest first; `before` (a message id) pages back in time. */
export const listMessages = (conversationId: number, before?: number, limit = 50) =>
  apiGet<Message[]>(`/conversations/${conversationId}/messages`, { before, limit });
export const sendMessage = (conversationId: number, body: string) =>
  apiPost<Message>(`/conversations/${conversationId}/messages`, { body });
export const markConversationRead = (conversationId: number) =>
  apiPost<void>(`/conversations/${conversationId}/read`, {});
export const leaveConversation = (conversationId: number) =>
  apiPost<void>(`/conversations/${conversationId}/leave`);
