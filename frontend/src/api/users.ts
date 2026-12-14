import type { Member, MyProfile, ProfileUpdate, PublicProfile, UserSport } from "../types/api";
import { apiGet, apiPatch, apiPut } from "./client";

export const getMe = () => apiGet<MyProfile>("/users/me");
export const updateMe = (changes: ProfileUpdate) => apiPatch<MyProfile>("/users/me", changes);
export const replaceMySports = (sports: UserSport[]) => apiPut<MyProfile>("/users/me/sports", { sports });
export const getUser = (id: number) => apiGet<PublicProfile>(`/users/${id}`);
export const listMyFriends = () => apiGet<Member[]>("/users/me/friends");
