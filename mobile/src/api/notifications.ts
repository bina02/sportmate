import type { AppNotification } from "../types/api";
import { apiGet, apiPost } from "./client";

export const listNotifications = () => apiGet<AppNotification[]>("/notifications", { limit: 50 });
export const getUnreadNotificationCount = () => apiGet<{ unread_count: number }>("/notifications/unread-count");
export const markNotificationRead = (id: number) => apiPost<void>(`/notifications/${id}/read`);
export const markAllNotificationsRead = () => apiPost<void>("/notifications/read-all");
