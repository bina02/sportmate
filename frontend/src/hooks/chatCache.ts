import type { InfiniteData, QueryClient } from "@tanstack/react-query";
import type { Conversation, Message } from "../types/api";

export const conversationsKey = ["conversations"] as const;
export const unreadCountKey = [...conversationsKey, "unread"] as const;
export const messagesKey = (conversationId: number) => ["conversation", conversationId, "messages"] as const;

/** Messages are fetched newest page first; each page is oldest first, like the API returns it. */
export type MessagePages = InfiniteData<Message[], number | undefined>;

/**
 * Put a message that just arrived (pushed, or our own send) at the end of the newest page.
 * Without a cached page there is nothing to keep current: the chat fetches when it opens.
 */
export function appendMessage(queryClient: QueryClient, conversationId: number, message: Message) {
  queryClient.setQueryData<MessagePages>(messagesKey(conversationId), (data) => {
    if (!data || data.pages.some((page) => page.some((m) => m.id === message.id))) return data;
    const [newest = [], ...older] = data.pages;
    return { ...data, pages: [[...newest, message], ...older] };
  });
}

/**
 * Show a new message in the conversation list: as its last message, counted as unread
 * when someone else sent it, and moved to the top (the list is ordered by activity).
 * Returns false when the conversation is not in the cached list, e.g. a brand-new DM.
 */
export function noteMessageInList(
  queryClient: QueryClient,
  conversationId: number,
  message: Message,
  { unread }: { unread: boolean },
): boolean {
  let found = false;
  let added = false;
  queryClient.setQueryData<Conversation[]>(conversationsKey, (list) => {
    const item = list?.find((c) => c.id === conversationId);
    if (!list || !item) return list;
    found = true;
    // Already shown (a repeated event, or a refetch that got there first).
    if (item.last_message && item.last_message.id >= message.id) return list;
    added = true;
    const updated: Conversation = {
      ...item,
      last_message: { id: message.id, sender_id: message.sender.id, body: message.body, created_at: message.created_at },
      unread_count: item.unread_count + (unread ? 1 : 0),
    };
    return [updated, ...list.filter((c) => c !== item)];
  });
  if (added && unread) {
    queryClient.setQueryData<{ unread_count: number }>(unreadCountKey, (count) =>
      count && { unread_count: count.unread_count + 1 },
    );
  }
  return found;
}

/** After the conversation was marked read: zero its count here instead of asking again. */
export function markReadInCache(queryClient: QueryClient, conversationId: number) {
  const item = queryClient.getQueryData<Conversation[]>(conversationsKey)?.find((c) => c.id === conversationId);
  if (!item) {
    queryClient.invalidateQueries({ queryKey: unreadCountKey });
    return;
  }
  if (item.unread_count === 0) return;
  queryClient.setQueryData<Conversation[]>(conversationsKey, (list) =>
    list?.map((c) => (c.id === conversationId ? { ...c, unread_count: 0 } : c)),
  );
  queryClient.setQueryData<{ unread_count: number }>(unreadCountKey, (count) =>
    count && { unread_count: Math.max(0, count.unread_count - item.unread_count) },
  );
}
