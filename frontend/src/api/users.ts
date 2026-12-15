import type { Member, MyProfile, ProfileUpdate, PublicProfile, UserSport } from "../types/api";
import { apiDelete, apiGet, apiPatch, apiPut, apiUpload } from "./client";

export const getMe = () => apiGet<MyProfile>("/users/me");
export const updateMe = (changes: ProfileUpdate) => apiPatch<MyProfile>("/users/me", changes);
export const replaceMySports = (sports: UserSport[]) => apiPut<MyProfile>("/users/me/sports", { sports });
export const getUser = (id: number) => apiGet<PublicProfile>(`/users/${id}`);
export const listMyFriends = () => apiGet<Member[]>("/users/me/friends");

export const uploadAvatar = (file: Blob, name: string) => apiUpload<MyProfile>("/users/me/avatar", file, name);
export const deleteAvatar = () => apiDelete<MyProfile>("/users/me/avatar");
export const addProfilePhoto = (file: Blob, name: string) => apiUpload<MyProfile>("/users/me/photos", file, name);
export const deleteProfilePhoto = (id: number) => apiDelete<MyProfile>(`/users/me/photos/${id}`);
