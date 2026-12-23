import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo } from "react";
import {
  getGameConversation,
  getUnreadCount,
  listConversations,
  listMessages,
  markConversationRead,
  sendMessage,
} from "../api/chat";
import { ApiError } from "../api/client";
import {
  appendMessage,
  conversationsKey,
  markReadInCache,
  messagesKey,
  noteMessageInList,
  unreadCountKey,
} from "./chatCache";
import { useAuth } from "./useAuth";

/** Messages per request; a shorter page means there is nothing older. */
const PAGE_SIZE = 50;

export function useConversations() {
  return useQuery({ queryKey: conversationsKey, queryFn: listConversations });
}

export function useUnreadCount() {
  const { user } = useAuth();
  const count = useQuery({
    queryKey: unreadCountKey,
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
  const { user } = useAuth();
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

  // Newest page first; "next" pages go back in time with the `before` cursor.
  const messages = useInfiniteQuery({
    queryKey: messagesKey(id ?? 0),
    queryFn: ({ pageParam }) => listMessages(id!, pageParam, PAGE_SIZE),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page) => (page.length < PAGE_SIZE ? undefined : page[0]?.id),
    enabled: id !== undefined,
    retry: false,
  });
  const pages = messages.data?.pages;
  const loaded = useMemo(() => (pages ? [...pages].reverse().flat() : []), [pages]);

  // Whatever is on screen has been read. Our own message needs no marker: sending marks it.
  const newest = loaded.at(-1);
  const newestId = newest?.id;
  const newestIsMine = newest?.sender.id === user?.id;
  useEffect(() => {
    if (id === undefined || newestId === undefined || newestIsMine) return;
    markConversationRead(id).then(() => markReadInCache(queryClient, id));
  }, [id, newestId, newestIsMine, queryClient]);

  const send = useMutation({
    mutationFn: (body: string) => sendMessage(id!, body),
    onSuccess: (message) => {
      appendMessage(queryClient, id!, message);
      if (!noteMessageInList(queryClient, id!, message, { unread: false })) {
        queryClient.invalidateQueries({ queryKey: conversationsKey });
      }
    },
  });

  return {
    conversation,
    messages: loaded,
    /** Older messages exist beyond what is loaded. */
    hasOlder: messages.hasNextPage,
    loadOlder: () => void messages.fetchNextPage(),
    loadingOlder: messages.isFetchingNextPage,
    loading: messages.isPending && id !== undefined,
    // A failed "load older" is not a reason to hide the chat.
    notAllowed: gameChat.isError || (messages.isError && !messages.isFetchNextPageError),
    /** The player left this game's chat after the game was over. */
    left: [gameChat.error, messages.error].some((e) => e instanceof ApiError && e.detail === "You left this chat"),
    send: send.mutate,
    sending: send.isPending,
    sendFailed: send.isError,
    sendError: send.error,
  };
}
