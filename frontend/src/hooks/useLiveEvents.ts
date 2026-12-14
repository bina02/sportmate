import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { connectLive } from "../api/live";
import { useAuth } from "./useAuth";

export const conversationsKey = ["conversations"] as const;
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
      } else if (event.type === "message") {
        queryClient.invalidateQueries({ queryKey: conversationsKey });
        queryClient.invalidateQueries({ queryKey: messagesKey(event.conversation_id) });
      }
    });
  }, [userId, queryClient]);
}
