import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  getUnreadNotificationCount,
  listNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../api/notifications";
import { useAuth } from "./useAuth";
import { notificationsKey } from "./useLiveEvents";

export function useNotifications() {
  const queryClient = useQueryClient();
  const list = useQuery({ queryKey: notificationsKey, queryFn: listNotifications });
  const refresh = () => queryClient.invalidateQueries({ queryKey: notificationsKey });
  const read = useMutation({ mutationFn: markNotificationRead, onSuccess: refresh });
  const readAll = useMutation({ mutationFn: markAllNotificationsRead, onSuccess: refresh });
  return { list, markRead: read.mutate, markAllRead: () => readAll.mutate() };
}

export function useUnreadNotificationCount() {
  const { user } = useAuth();
  const count = useQuery({
    queryKey: [...notificationsKey, "unread"],
    queryFn: getUnreadNotificationCount,
    enabled: !!user,
    // The live connection refreshes this at once; polling covers a dropped connection.
    refetchInterval: 60_000,
  });
  return user ? (count.data?.unread_count ?? 0) : 0;
}
