import type { FriendRequests, FriendshipState, Member, UserProfile } from "../types/api";
import { apiDelete, apiGet, apiPost, apiPut } from "./client";

export const listFriends = () => apiGet<Member[]>("/friends");
export const removeFriend = (userId: number) => apiDelete(`/friends/${userId}`);
export const listFriendRequests = () => apiGet<FriendRequests>("/friends/requests");
export const sendFriendRequest = (userId: number) =>
  apiPost<{ state: FriendshipState }>("/friends/requests", { user_id: userId });
export const acceptFriendRequest = (userId: number) => apiPost<void>(`/friends/requests/${userId}/accept`);
export const removeFriendRequest = (userId: number) => apiDelete(`/friends/requests/${userId}`);

export const listBlocks = () => apiGet<Member[]>("/blocks");
export const blockUser = (userId: number) => apiPut<void>(`/blocks/${userId}`, undefined);
export const unblockUser = (userId: number) => apiDelete(`/blocks/${userId}`);

export const searchUsers = (nickname: string) => apiGet<Member[]>("/users", { nickname });
export const getUserProfile = (id: number) => apiGet<UserProfile>(`/users/${id}`);
