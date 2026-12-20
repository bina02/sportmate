import { useQuery } from "@tanstack/react-query";
import { router, type Href } from "expo-router";
import { useState } from "react";
import { StyleSheet, View } from "react-native";
import { ApiError } from "../api/client";
import { finishLogin, getProviders } from "../api/oauth";
import { PROVIDER_LABELS, runSocialSignIn } from "../auth/socialFlow";
import { useAuth } from "../hooks/useAuth";
import type { AuthProviderName } from "../types/api";
import { Alert, Button } from "../ui/kit";
import { GoogleG, LineMark } from "../ui/marks";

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
 * providers the server has keys for. Signs in here, or moves on to the sign-up form
 * for a new LINE/Google account.
 */
export function SocialButtons({ returnTo, compact }: { returnTo: string; compact?: boolean }) {
  const { data: providers = [] } = useOAuthProviders();
  const { acceptSession } = useAuth();
  const [pending, setPending] = useState<AuthProviderName | null>(null);
  const [error, setError] = useState<string | null>(null);
  if (providers.length === 0) return null;

  const go = async (provider: AuthProviderName) => {
    setPending(provider);
    setError(null);
    try {
      const flow = await runSocialSignIn(provider, "login");
      if (!flow) return; // closed the sign-in page
      const result = await finishLogin(provider, { code: flow.code, state: flow.state, flow_token: flow.flowToken });
      if (result.result === "signed_in") {
        acceptSession(result.session);
        router.replace(returnTo as Href);
      } else {
        router.push({
          pathname: "/signup/social",
          params: {
            provider,
            signup_token: result.signup_token,
            email: result.email ?? "",
            nickname: result.nickname ?? "",
          },
        });
      }
    } catch (err) {
      setError(loginErrorMessage(err, provider));
    } finally {
      setPending(null);
    }
  };

  return (
    <View style={{ gap: compact ? 8 : 10 }}>
      {ORDER.filter((p) => providers.includes(p)).map((p) => (
        <Button
          key={p}
          title={pending === p ? "移動中…" : LABELS[p]}
          disabled={pending !== null}
          onPress={() => go(p)}
          style={[p === "line" ? s.line : s.google, compact && s.compact, pending !== null && { opacity: 0.6 }]}
          textStyle={[p === "google" && { color: "#1f1f1f" }, compact && { fontSize: 15 }]}
          left={<View style={s.mark}>{p === "line" ? <LineMark size={24} /> : <GoogleG />}</View>}
        />
      ))}
      {error && <Alert>{error}</Alert>}
    </View>
  );
}

export function loginErrorMessage(err: unknown, provider: AuthProviderName): string {
  if (err instanceof ApiError && err.detail === "email_in_use") {
    return `この${PROVIDER_LABELS[provider]}アカウントのメールアドレスで登録済みのアカウントがあります。ログイン画面の「メールアドレスでログイン」から入ってから、プロフィール編集の「ログイン方法」で${PROVIDER_LABELS[provider]}を連携してください。`;
  }
  if (err instanceof ApiError && err.status === 404) return "このログイン方法は現在利用できません。";
  if (err instanceof ApiError || err instanceof TypeError) return "サーバーに接続できませんでした。";
  return "ログインできませんでした。もう一度お試しください。";
}

const s = StyleSheet.create({
  line: { backgroundColor: "#06c755" },
  google: { backgroundColor: "#fff", borderWidth: 1, borderColor: "#fff" },
  compact: { height: 46, borderRadius: 13 },
  mark: { position: "absolute", left: 16 },
});
