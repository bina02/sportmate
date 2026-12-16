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

export async function beginSocialSignIn(provider: AuthProviderName, purpose: OAuthPurpose, returnTo: string) {
  const { authorize_url, flow_token } = await startOAuth(provider, purpose);
  const state = new URL(authorize_url).searchParams.get("state") ?? "";
  const flow: PendingFlow = { provider, purpose, flowToken: flow_token, state, returnTo, startedAt: Date.now() };
  try {
    localStorage.setItem(KEY, JSON.stringify(flow));
  } catch {
    // Storage full or blocked: the tab's own storage still covers the usual case.
  }
  sessionStorage.setItem(KEY, JSON.stringify(flow));
  window.location.assign(authorize_url);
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

function safeRemove(storage: Storage) {
  try {
    storage.removeItem(KEY);
  } catch {
    // Blocked storage has nothing to remove.
  }
}
