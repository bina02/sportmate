import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { getProviders } from "../api/oauth";
import { beginSocialSignIn } from "../auth/socialFlow";
import type { AuthProviderName } from "../types/api";

const ORDER: AuthProviderName[] = ["line", "google"];
const LABELS: Record<AuthProviderName, string> = { line: "LINEで続ける", google: "Googleで続ける" };

export const useOAuthProviders = () =>
  useQuery({ queryKey: ["oauth-providers"], queryFn: getProviders, staleTime: Infinity, select: (d) => d.providers });

/** "Continue with LINE / Google". Shows only the providers the server has keys for. */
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
            {p === "line" ? "LINE" : "G"}
          </span>
          {pending === p ? "移動中…" : LABELS[p]}
        </button>
      ))}
      {error && (
        <p className="alert error" role="alert">
          サーバーに接続できませんでした。
        </p>
      )}
      <div className="divider">
        <span>またはメールアドレスで</span>
      </div>
    </div>
  );
}
