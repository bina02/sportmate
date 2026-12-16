import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import {
  getGameConversation,
  getUnreadCount,
  listConversations,
  listMessages,
  markConversationRead,
  sendMessage,
} from "../api/chat";
import { ApiError } from "../api/client";
import { useAuth } from "./useAuth";
import { conversationsKey, messagesKey } from "./useLiveEvents";

export function useConversations() {
  return useQuery({ queryKey: conversationsKey, queryFn: listConversations });
}

export function useUnreadCount() {
  const { user } = useAuth();
  const count = useQuery({
    queryKey: [...conversationsKey, "unread"],
    queryFn: getUnreadCount,
    enabled: !!user,
    // The live connection refreshes this at once; polling covers a dropped connection.
    refetchInterval: 60_000,
  });
  return user ? (count.data?.unread_count ?? 0) : 0;
}

/** One conversation, addressed by its id or by the game it belongs to. */
export function useChat(target: { conversationId?: number; gameId?: number }) {
  const queryClient = useQueryClient();
  const list = useConversations();
  const gameChat = useQuery({
    queryKey: ["conversation", "game", target.gameId],
    queryFn: () => getGameConversation(target.gameId!),
    enabled: target.gameId !== undefined,
    retry: false,
  });
  const conversation =
    target.gameId !== undefined ? gameChat.data : list.data?.find((c) => c.id === target.conversationId);
  const id = conversation?.id ?? target.conversationId;

  const messages = useQuery({
    queryKey: messagesKey(id ?? 0),
    queryFn: () => listMessages(id!),
    enabled: id !== undefined,
    retry: false,
  });

  // Whatever is on screen has been read.
  const newestId = messages.data?.at(-1)?.id;
  useEffect(() => {
    if (id === undefined || newestId === undefined) return;
    markConversationRead(id).then(() => queryClient.invalidateQueries({ queryKey: conversationsKey }));
  }, [id, newestId, queryClient]);

  const send = useMutation({
    mutationFn: (body: string) => sendMessage(id!, body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: messagesKey(id!) });
      queryClient.invalidateQueries({ queryKey: conversationsKey });
    },
  });

  return {
    conversation,
    messages: messages.data ?? [],
    loading: messages.isPending && id !== undefined,
    notAllowed: gameChat.isError || messages.isError,
    /** The player left this game's chat after the game was over. */
    left: [gameChat.error, messages.error].some((e) => e instanceof ApiError && e.detail === "You left this chat"),
    send: send.mutate,
    sending: send.isPending,
    sendFailed: send.isError,
  };
}
