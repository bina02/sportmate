import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "../../api/client";
import { getLoginMethods, linkAccount, unlinkAccount } from "../../api/oauth";
import { PROVIDER_LABELS, runSocialSignIn } from "../../auth/socialFlow";
import type { AuthProviderName } from "../../types/api";
import { Alert, Card, Field, Row, T, TextBtn } from "../../ui/kit";
import { useOAuthProviders } from "../SocialButtons";

const METHODS_KEY = ["login-methods"] as const;

function linkErrorMessage(err: unknown, provider: AuthProviderName): string {
  if (err instanceof ApiError && err.status === 409) {
    return err.detail === "identity_taken"
      ? `この${PROVIDER_LABELS[provider]}アカウントは別のSportMateアカウントで使われています。`
      : `すでに別の${PROVIDER_LABELS[provider]}アカウントが連携されています。`;
  }
  return err instanceof ApiError ? "連携できませんでした。もう一度お試しください。" : "サーバーに接続できませんでした。";
}

/** Profile settings: link or unlink LINE / Google. */
export function LoginMethods() {
  const queryClient = useQueryClient();
  const { data: providers = [] } = useOAuthProviders();
  const methods = useQuery({ queryKey: METHODS_KEY, queryFn: getLoginMethods });
  const [linked, setLinked] = useState<AuthProviderName | null>(null);
  const [linking, setLinking] = useState(false);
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

  // The provider's sign-in page opens in the app; it comes back here when done.
  const link = async (provider: AuthProviderName) => {
    setError(null);
    setLinked(null);
    setLinking(true);
    try {
      const flow = await runSocialSignIn(provider, "link");
      if (!flow) return;
      const result = await linkAccount(provider, { code: flow.code, state: flow.state, flow_token: flow.flowToken });
      queryClient.setQueryData(METHODS_KEY, result);
      setLinked(provider);
    } catch (err) {
      setError(linkErrorMessage(err, provider));
    } finally {
      setLinking(false);
    }
  };

  if (providers.length === 0 || !methods.data) return null;
  const byProvider = new Map(methods.data.identities.map((i) => [i.provider, i]));

  return (
    <Field label="ログイン方法">
      <Card gap={10}>
        {methods.data.has_password && <T>メールアドレスとパスワード</T>}
        {providers.map((p) => {
          const identity = byProvider.get(p);
          return (
            <Row key={p} between>
              <T style={{ flex: 1 }}>
                {PROVIDER_LABELS[p]}
                {identity?.email && <T muted small>{` (${identity.email})`}</T>}
              </T>
              {identity ? (
                <TextBtn
                  muted
                  title="解除"
                  disabled={unlink.isPending}
                  onPress={() => {
                    setError(null);
                    setLinked(null);
                    unlink.mutate(p);
                  }}
                />
              ) : (
                <TextBtn title="連携する" disabled={linking} onPress={() => link(p)} />
              )}
            </Row>
          );
        })}
      </Card>
      {linked && !error && <Alert tone="success">{PROVIDER_LABELS[linked]}を連携しました。</Alert>}
      {error && <Alert>{error}</Alert>}
    </Field>
  );
}
