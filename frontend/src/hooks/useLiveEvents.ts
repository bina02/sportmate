import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { connectLive } from "../api/live";
import { useAuth } from "./useAuth";
import { myGamesKey } from "./useMyGames";

export const conversationsKey = ["conversations"] as const;
export const notificationsKey = ["notifications"] as const;
export const messagesKey = (conversationId: number) => ["conversation", conversationId, "messages"] as const;

/**
 * While signed in, listens for pushed events and refreshes what they touch. An event
 * is only a hint: the data itself is always read from the API.
 */
export function useLiveEvents() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const userId = user?.id;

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
      } else if (event.type === "message") {
        queryClient.invalidateQueries({ queryKey: conversationsKey });
        queryClient.invalidateQueries({ queryKey: messagesKey(event.conversation_id) });
      }
    });
  }, [userId, queryClient]);
}
