import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useLocation } from "react-router";
import { ApiError } from "../api/client";
import { getLoginMethods, unlinkAccount } from "../api/oauth";
import { beginSocialSignIn, PROVIDER_LABELS } from "../auth/socialFlow";
import type { AuthProviderName } from "../types/api";
import { useOAuthProviders } from "./SocialButtons";

const METHODS_KEY = ["login-methods"] as const;

/** Profile settings: link or unlink LINE / Google. */
export function LoginMethods() {
  const queryClient = useQueryClient();
  const { data: providers = [] } = useOAuthProviders();
  const methods = useQuery({ queryKey: METHODS_KEY, queryFn: getLoginMethods });
  const linked = (useLocation().state as { linked?: AuthProviderName } | null)?.linked;
  const [error, setError] = useState<string | null>(null);

  const unlink = useMutation({
    mutationFn: unlinkAccount,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: METHODS_KEY }),
    onError: (err) =>
      setError(
        err instanceof ApiError && err.status === 409
          ? "ほかにログイン方法がないため解除できません。先に別のアカウントを連携してください。"
          : "解除できませんでした。",
      ),
  });

  const link = async (provider: AuthProviderName) => {
    setError(null);
    try {
      await beginSocialSignIn(provider, "link", "/profile/edit");
    } catch {
      setError("サーバーに接続できませんでした。");
    }
  };

  if (providers.length === 0 || !methods.data) return null;
  const byProvider = new Map(methods.data.identities.map((i) => [i.provider, i]));

  return (
    <fieldset className="field">
      <legend>ログイン方法</legend>
      <div className="card stack">
        {methods.data.has_password && <div className="row between">メールアドレスとパスワード</div>}
        {providers.map((p) => {
          const identity = byProvider.get(p);
          return (
            <div key={p} className="row between">
              <span>
                {PROVIDER_LABELS[p]}
                {identity?.email && <span className="muted small"> ({identity.email})</span>}
              </span>
              {identity ? (
                <button
                  type="button"
                  className="text-btn muted"
                  disabled={unlink.isPending}
                  onClick={() => {
                    setError(null);
                    unlink.mutate(p);
                  }}
                >
                  解除
                </button>
              ) : (
                <button type="button" className="text-btn" onClick={() => link(p)}>
                  連携する
                </button>
              )}
            </div>
          );
        })}
      </div>
      {linked && !error && <p className="alert success">{PROVIDER_LABELS[linked]}を連携しました。</p>}
      {error && (
        <p className="alert error" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  );
}
