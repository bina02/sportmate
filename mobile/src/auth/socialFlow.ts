import * as Linking from "expo-linking";
import * as WebBrowser from "expo-web-browser";
import { startOAuth, type OAuthPurpose } from "../api/oauth";
import type { AuthProviderName } from "../types/api";

/**
 * LINE/Google sign-in from the app. The provider's page opens in the system's sign-in
 * browser (ASWebAuthenticationSession on iOS, Custom Tabs on Android). The provider can
 * only send the browser back to the web app's callback page, which sees the "app." state
 * the server gave this flow and forwards the code to the app's link: sportmate://… in an
 * installed app, exp://… in Expo Go (the server carries the link in the state).
 *
 * Usually the sign-in browser closes on that link and hands it back here. When LINE's
 * own app does the sign-in, it comes back to Safari instead, and the link opens the app
 * from there: it is caught as an incoming link and the sign-in browser is closed.
 *
 * The flow token never leaves this function, and the returned state must equal the one
 * this flow started with, as on the web: a link from someone else's sign-in is refused.
 */
export type FinishedFlow = { code: string; state: string; flowToken: string };

export const PROVIDER_LABELS: Record<AuthProviderName, string> = { line: "LINE", google: "Google" };

/** The link the callback page hands the code back to: sportmate://auth/callback, or exp://…/--/auth/callback in Expo Go. */
const appReturn = () => Linking.createURL("auth/callback");

export class SocialFlowError extends Error {}

/** Resolves to the code to send to the API, or null when the user closed or cancelled the page. */
export async function runSocialSignIn(provider: AuthProviderName, purpose: OAuthPurpose): Promise<FinishedFlow | null> {
  const base = appReturn();
  const { authorize_url, flow_token } = await startOAuth(provider, purpose, base);
  const expected = queryParams(authorize_url).state ?? "";
  const callback = `${base}/${provider}`;

  // The link may come back as an incoming link (LINE app → Safari → this app).
  let fromLink: string | null = null;
  const subscription = Linking.addEventListener("url", ({ url }) => {
    if (!url.includes(`auth/callback/${provider}`) || queryParams(url).state !== expected) return;
    fromLink = url;
    WebBrowser.dismissAuthSession();
  });
  let url: string | null;
  try {
    const result = await WebBrowser.openAuthSessionAsync(authorize_url, callback);
    url = result.type === "success" ? result.url : fromLink;
  } finally {
    subscription.remove();
  }
  if (!url) return null;

  const back = queryParams(url);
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
