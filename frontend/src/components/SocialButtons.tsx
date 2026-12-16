import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getProviders } from "../api/oauth";
import { beginSocialSignIn } from "../auth/socialFlow";
import type { AuthProviderName } from "../types/api";
import { LineMark } from "./ui/LineMark";

const ORDER: AuthProviderName[] = ["line", "google"];
const LABELS: Record<AuthProviderName, string> = { line: "LINEで続ける", google: "Googleで続ける" };

export const useOAuthProviders = () =>
  useQuery({
    queryKey: ["oauth-providers"],
    queryFn: getProviders,
    staleTime: Infinity,
    select: (d) => d.providers,
    // Keep asking while the API is unreachable (e.g. restarting during a deploy).
    retry: true,
    retryDelay: (attempt) => Math.min(1000 * 2 ** attempt, 10_000),
  });

/**
 * "Continue with LINE / Google": the way to sign up and log in. Shows only the
 * providers the server has keys for.
 */
export function SocialButtons({ returnTo }: { returnTo: string }) {
  const { data: providers = [] } = useOAuthProviders();
  const [pending, setPending] = useState<AuthProviderName | null>(null);
  const [error, setError] = useState(false);
  if (providers.length === 0) return null;

  const go = async (provider: AuthProviderName) => {
    setPending(provider);
    setError(false);
    try {
      await beginSocialSignIn(provider, "login", returnTo);
    } catch {
      setError(true);
      setPending(null);
    }
  };

  return (
    <div className="stack social">
      {ORDER.filter((p) => providers.includes(p)).map((p) => (
        <button key={p} type="button" className={`btn social-btn ${p}`} disabled={pending !== null} onClick={() => go(p)}>
          <span className="social-mark" aria-hidden="true">
            {p === "line" ? <LineMark size={24} /> : <GoogleG />}
          </span>
          {pending === p ? "移動中…" : LABELS[p]}
        </button>
      ))}
      {error && (
        <p className="alert error" role="alert">
          サーバーに接続できませんでした。
        </p>
      )}
    </div>
  );
}

/** Google's standard multicolor "G", as its sign-in branding guidelines require. */
function GoogleG() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48">
      <path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z" />
      <path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z" />
      <path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z" />
    </svg>
  );
}
