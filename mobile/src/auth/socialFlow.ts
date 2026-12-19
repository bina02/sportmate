import * as WebBrowser from "expo-web-browser";
import { startOAuth, type OAuthPurpose } from "../api/oauth";
import type { AuthProviderName } from "../types/api";

/**
 * LINE/Google sign-in from the app. The provider's page opens in the system's sign-in
 * browser (ASWebAuthenticationSession on iOS, Custom Tabs on Android). The provider can
 * only send the browser back to the web app's callback page, which sees the "app." state
 * the server gave this flow and forwards the code to sportmate://auth/callback/:provider;
 * the sign-in browser closes on that link and hands it back here.
 *
 * The flow token never leaves this function, and the returned state must equal the one
 * this flow started with, as on the web: a link from someone else's sign-in is refused.
 */
export type FinishedFlow = { code: string; state: string; flowToken: string };

export const PROVIDER_LABELS: Record<AuthProviderName, string> = { line: "LINE", google: "Google" };

export const APP_CALLBACK = (provider: AuthProviderName) => `sportmate://auth/callback/${provider}`;

export class SocialFlowError extends Error {}

/** Resolves to the code to send to the API, or null when the user closed or cancelled the page. */
export async function runSocialSignIn(provider: AuthProviderName, purpose: OAuthPurpose): Promise<FinishedFlow | null> {
  const { authorize_url, flow_token } = await startOAuth(provider, purpose);
  const expected = queryParams(authorize_url).state ?? "";
  const result = await WebBrowser.openAuthSessionAsync(authorize_url, APP_CALLBACK(provider));
  if (result.type !== "success") return null;

  const back = queryParams(result.url);
  if (back.error) return null; // cancelled on the provider's page
  const { code, state } = back;
  if (!code || !state || state !== expected) throw new SocialFlowError("state does not match");
  return { code, state, flowToken: flow_token };
}

/** The query of a URL as an object (React Native's URL has no full searchParams). */
function queryParams(url: string): Record<string, string | undefined> {
  const query = url.split("#")[0].split("?")[1] ?? "";
  const out: Record<string, string> = {};
  for (const part of query.split("&")) {
    if (!part) continue;
    const [k, v = ""] = part.split("=");
    out[decodeURIComponent(k)] = decodeURIComponent(v.replace(/\+/g, " "));
  }
  return out;
}
