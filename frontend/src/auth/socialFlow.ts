import { startOAuth, type OAuthPurpose } from "../api/oauth";
import type { AuthProviderName } from "../types/api";

/**
 * A LINE/Google sign-in leaves the app for the provider's page and comes back to
 * /auth/callback/:provider. What the callback needs is kept in localStorage, not
 * sessionStorage: on iPhone, LINE hands the sign-in to the LINE app, which sends the
 * browser back in a new tab, and sessionStorage belongs to the tab that started.
 *
 * A callback link opened by someone who did not start this sign-in still fails: the
 * `state` in the link must equal the one saved here (and the server checks it against
 * the signed flow token), which stops someone from signing a victim into the
 * attacker's account.
 */
const KEY = "sportmate.oauthFlow";
/** The server's flow token lasts 10 minutes; a saved flow is no use after that. */
const LIFETIME_MS = 10 * 60 * 1000;
/** Set when the callback page starts the sign-in again in its own browser. */
const RETRY_KEY = "sportmate.oauthRetry";

export type PendingFlow = {
  provider: AuthProviderName;
  purpose: OAuthPurpose;
  flowToken: string;
  /** The `state` in the authorize URL, which the provider sends back. */
  state: string;
  /** Where to go once signed in. */
  returnTo: string;
  startedAt: number;
};

export const PROVIDER_LABELS: Record<AuthProviderName, string> = { line: "LINE", google: "Google" };

export async function beginSocialSignIn(
  provider: AuthProviderName,
  purpose: OAuthPurpose,
  returnTo: string,
  { disableAutoLogin = false } = {},
) {
  const { authorize_url, flow_token } = await startOAuth(provider, purpose);
  const url = new URL(authorize_url);
  const state = url.searchParams.get("state") ?? "";
  if (provider === "line" && disableAutoLogin) {
    // Log in on LINE's web page instead of handing over to the LINE app.
    url.searchParams.set("disable_auto_login", "true");
  }
  const flow: PendingFlow = { provider, purpose, flowToken: flow_token, state, returnTo, startedAt: Date.now() };
  try {
    localStorage.setItem(KEY, JSON.stringify(flow));
  } catch {
    // Storage full or blocked: the tab's own storage still covers the usual case.
  }
  sessionStorage.setItem(KEY, JSON.stringify(flow));
  window.location.assign(url.toString());
}

/**
 * The callback opened in a browser that did not start the sign-in. On iPhone the LINE
 * app sends the user back to the browser it chooses (Safari), not to the one they
 * started in (the home-screen app, LINE's own browser, Chrome), whose saved flow this
 * browser cannot read. Starting again here works: the LINE app sends this new sign-in
 * back to this same browser. If a retry from here already came back without its flow
 * (private browsing, where LINE says its auto login fails), the next one asks LINE not
 * to use its app, as LINE recommends, so the user does not go round the same loop.
 */
export async function retryHere(provider: AuthProviderName) {
  const disableAutoLogin = retriedRecently();
  try {
    localStorage.setItem(RETRY_KEY, String(Date.now()));
  } catch {
    // Without storage every retry uses auto login.
  }
  await beginSocialSignIn(provider, "login", "/", { disableAutoLogin });
}

function retriedRecently(): boolean {
  try {
    const at = Number(localStorage.getItem(RETRY_KEY));
    return at > 0 && Date.now() - at < LIFETIME_MS;
  } catch {
    return false;
  }
}

/**
 * The flow that sent the browser to the provider with `state`, or null. Read once: a
 * reload of the callback page must not reuse the one-time code.
 */
export function takePendingFlow(state: string | null): PendingFlow | null {
  const saved = [read(sessionStorage), read(localStorage)];
  if (state) {
    // Only this flow is used up; another one started meanwhile in another tab stays.
    if (saved[0]?.state === state) sessionStorage.removeItem(KEY);
    if (saved[1]?.state === state) safeRemove(localStorage);
  }
  const flow = saved.find((f) => f && f.state === state) ?? null;
  if (!flow || !state || Date.now() - flow.startedAt > LIFETIME_MS) return null;
  safeRemove(localStorage, RETRY_KEY);
  return flow;
}

function read(storage: Storage): PendingFlow | null {
  try {
    const raw = storage.getItem(KEY);
    const flow = raw ? (JSON.parse(raw) as PendingFlow) : null;
    return flow && typeof flow.state === "string" && typeof flow.startedAt === "number" ? flow : null;
  } catch {
    return null;
  }
}

function safeRemove(storage: Storage, key = KEY) {
  try {
    storage.removeItem(key);
  } catch {
    // Blocked storage has nothing to remove.
  }
}
