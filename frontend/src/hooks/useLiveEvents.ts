import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { connectLive } from "../api/live";
import type { LiveEvent } from "../types/api";
import { appendMessage, conversationsKey, noteMessageInList } from "./chatCache";
import { useAuth } from "./useAuth";
import { myGamesKey } from "./useMyGames";

export { conversationsKey, messagesKey } from "./chatCache";
export const notificationsKey = ["notifications"] as const;

/**
 * While signed in, listens for pushed events and refreshes what they touch. Most events
 * are only a hint and the data is read again from the API; a chat message carries the
 * whole message, so it goes straight into the cache. After a reconnect everything is
 * read again, which covers whatever was missed while offline.
 */
export function useLiveEvents(
  onNotification?: (notification: Extract<LiveEvent, { type: "notification" }>["notification"]) => void,
) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const userId = user?.id;
  // Kept in a ref so a new callback does not reopen the socket.
  const onNotificationRef = useRef(onNotification);
  onNotificationRef.current = onNotification;

  useEffect(() => {
    if (userId === undefined) return;
    return connectLive((event) => {
      if (event.type === "ready") {
        // (Re)connected: anything may have happened while offline.
        queryClient.invalidateQueries({ queryKey: conversationsKey });
        queryClient.invalidateQueries({ queryKey: ["conversation"] });
        queryClient.invalidateQueries({ queryKey: notificationsKey });
      } else if (event.type === "notification") {
        queryClient.invalidateQueries({ queryKey: notificationsKey });
        // Most notifications report a change to a game or to the friends list.
        const gameId = event.notification.game_id;
        if (gameId) {
          queryClient.invalidateQueries({ queryKey: ["game", gameId] });
          queryClient.invalidateQueries({ queryKey: myGamesKey });
        }
        else queryClient.invalidateQueries({ queryKey: ["friend-requests"] });
        onNotificationRef.current?.(event.notification);
      } else if (event.type === "message") {
        // Pushed messages always come from someone else.
        appendMessage(queryClient, event.conversation_id, event.message);
        if (!noteMessageInList(queryClient, event.conversation_id, event.message, { unread: true })) {
          // A conversation the list does not have yet (e.g. a new DM): read the list again.
          queryClient.invalidateQueries({ queryKey: conversationsKey });
        }
      }
    });
  }, [userId, queryClient]);
}
