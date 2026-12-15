import { startOAuth, type OAuthPurpose } from "../api/oauth";
import type { AuthProviderName } from "../types/api";

/**
 * A LINE/Google sign-in leaves the app for the provider's page and comes back to
 * /auth/callback/:provider. What the callback needs is kept in sessionStorage, which
 * belongs to this tab only: a callback link opened anywhere else finds nothing and fails,
 * which is what stops someone from signing a victim into the attacker's account.
 */
const KEY = "sportmate.oauthFlow";

export type PendingFlow = {
  provider: AuthProviderName;
  purpose: OAuthPurpose;
  flowToken: string;
  /** Where to go once signed in. */
  returnTo: string;
};

export const PROVIDER_LABELS: Record<AuthProviderName, string> = { line: "LINE", google: "Google" };

export async function beginSocialSignIn(provider: AuthProviderName, purpose: OAuthPurpose, returnTo: string) {
  const { authorize_url, flow_token } = await startOAuth(provider, purpose);
  const flow: PendingFlow = { provider, purpose, flowToken: flow_token, returnTo };
  sessionStorage.setItem(KEY, JSON.stringify(flow));
  window.location.assign(authorize_url);
}

/** Read once: a reload of the callback page must not reuse the one-time code. */
export function takePendingFlow(): PendingFlow | null {
  const raw = sessionStorage.getItem(KEY);
  sessionStorage.removeItem(KEY);
  try {
    return raw ? (JSON.parse(raw) as PendingFlow) : null;
  } catch {
    return null;
  }
}
