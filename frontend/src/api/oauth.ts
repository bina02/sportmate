import type { AuthProviderName, LoginMethods, OAuthResult, SocialSignupInput, TokenResponse } from "../types/api";
import { apiDelete, apiGet, apiPost } from "./client";

export type OAuthPurpose = "login" | "link";
type CallbackBody = { code: string; state: string; flow_token: string };

export const getProviders = () => apiGet<{ providers: AuthProviderName[] }>("/auth/oauth/providers");
export const startOAuth = (provider: AuthProviderName, purpose: OAuthPurpose) =>
  apiPost<{ authorize_url: string; flow_token: string }>(`/auth/oauth/${provider}/start`, { purpose });
export const finishLogin = (provider: AuthProviderName, body: CallbackBody) =>
  apiPost<OAuthResult>(`/auth/oauth/${provider}/callback`, body);
export const socialSignup = (input: SocialSignupInput) => apiPost<TokenResponse>("/auth/oauth/signup", input);
export const linkAccount = (provider: AuthProviderName, body: CallbackBody) =>
  apiPost<LoginMethods>(`/auth/oauth/${provider}/link`, body);
export const getLoginMethods = () => apiGet<LoginMethods>("/auth/identities");
export const unlinkAccount = (provider: AuthProviderName) => apiDelete(`/auth/identities/${provider}`);
