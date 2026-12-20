import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  acceptFriendRequest,
  blockUser,
  getUserProfile,
  listBlocks,
  listFriendRequests,
  listFriends,
  removeFriend,
  removeFriendRequest,
  searchUsers,
  sendFriendRequest,
  unblockUser,
} from "../api/social";

/** Every change between two users can move rows between these lists, so refresh them all. */
function useSocialActions() {
  const queryClient = useQueryClient();
  const refresh = () => {
    for (const key of ["friends", "friend-requests", "blocks", "user", "games", "game"]) {
      queryClient.invalidateQueries({ queryKey: [key] });
    }
  };
  const useAction = (fn: (userId: number) => Promise<unknown>) => useMutation({ mutationFn: fn, onSettled: refresh });

  const request = useAction(sendFriendRequest);
  const accept = useAction(acceptFriendRequest);
  const removeRequest = useAction(removeFriendRequest);
  const unfriend = useAction(removeFriend);
  const block = useAction(blockUser);
  const unblock = useAction(unblockUser);
  const all = [request, accept, removeRequest, unfriend, block, unblock];

  return {
    request: request.mutate,
    accept: accept.mutate,
    removeRequest: removeRequest.mutate,
    unfriend: unfriend.mutate,
    block: block.mutate,
    unblock: unblock.mutate,
    busy: all.some((m) => m.isPending),
    error: all.find((m) => m.error)?.error ?? null,
  };
}

export function useFriends() {
  const [search, setSearch] = useState("");
  const friends = useQuery({ queryKey: ["friends"], queryFn: listFriends });
  const requests = useQuery({ queryKey: ["friend-requests"], queryFn: listFriendRequests });
  const blocks = useQuery({ queryKey: ["blocks"], queryFn: listBlocks });
  const term = search.trim();
  const found = useQuery({
    queryKey: ["user", "search", term],
    queryFn: () => searchUsers(term),
    enabled: term.replace(/^@/, "").length > 0,
  });
  return { friends, requests, blocks, search, setSearch, found, ...useSocialActions() };
}

export function useUserProfile(id: number) {
  const profile = useQuery({
    queryKey: ["user", id],
    queryFn: () => getUserProfile(id),
    enabled: Number.isInteger(id),
    retry: false,
  });
  return { profile, ...useSocialActions() };
}
