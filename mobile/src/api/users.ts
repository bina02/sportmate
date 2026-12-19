import type { Member, MyProfile, TokenResponse, ProfileUpdate, PublicProfile, UserSport } from "../types/api";
import { apiDelete, apiGet, apiPatch, apiPost, apiPut, apiUpload, type UploadFile } from "./client";

export const getMe = () => apiGet<MyProfile>("/users/me");
export const updateMe = (changes: ProfileUpdate) => apiPatch<MyProfile>("/users/me", changes);
export const replaceMySports = (sports: UserSport[]) => apiPut<MyProfile>("/users/me/sports", { sports });
/** Whether a new account, or a change of ID, could take this handle. */
export const checkHandle = (handle: string) =>
  apiGet<{ handle: string; available: boolean }>(`/auth/handles/${encodeURIComponent(handle)}`);
export const getUser = (id: number) => apiGet<PublicProfile>(`/users/${id}`);
export const listMyFriends = () => apiGet<Member[]>("/users/me/friends");

export const uploadAvatar = (file: UploadFile) => apiUpload<MyProfile>("/users/me/avatar", file);
export const deleteAvatar = () => apiDelete<MyProfile>("/users/me/avatar");
/** 退会. `password` is required when the account has one. */
export const deleteMe = (password: string | null) => apiDelete("/users/me", { password });
/** Tie the phone number verified by Firebase (its ID token) to the account. */
export const verifyPhone = (idToken: string) => apiPost<MyProfile>("/users/me/phone", { id_token: idToken });
/** Move this new account's LINE/Google login to the account that has the phone; signs in there. */
export const mergeIntoPhoneAccount = (idToken: string) => apiPost<TokenResponse>("/users/me/phone/merge", { id_token: idToken });
