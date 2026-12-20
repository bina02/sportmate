import type { AuthProviderName, LoginMethods, OAuthResult, SocialSignupInput, TokenResponse } from "../types/api";
import { apiDelete, apiGet, apiPost } from "./client";

export type OAuthPurpose = "login" | "link";
type CallbackBody = { code: string; state: string; flow_token: string };

export const getProviders = () => apiGet<{ providers: AuthProviderName[] }>("/auth/oauth/providers");
/** `appReturn`: the app's link the web callback page hands the code back to. */
export const startOAuth = (provider: AuthProviderName, purpose: OAuthPurpose, appReturn: string) =>
  apiPost<{ authorize_url: string; flow_token: string }>(`/auth/oauth/${provider}/start`, {
    purpose,
    client: "app",
    app_return: appReturn,
  });
export const finishLogin = (provider: AuthProviderName, body: CallbackBody) =>
  apiPost<OAuthResult>(`/auth/oauth/${provider}/callback`, body);
export const socialSignup = (input: SocialSignupInput) => apiPost<TokenResponse>("/auth/oauth/signup", input);
export const linkAccount = (provider: AuthProviderName, body: CallbackBody) =>
  apiPost<LoginMethods>(`/auth/oauth/${provider}/link`, body);
export const getLoginMethods = () => apiGet<LoginMethods>("/auth/identities");
export const unlinkAccount = (provider: AuthProviderName) => apiDelete(`/auth/identities/${provider}`);
