import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";
import { ApiError } from "../api/client";
import { finishLogin, linkAccount } from "../api/oauth";
import { PROVIDER_LABELS, retryHere, takePendingFlow } from "../auth/socialFlow";
import { Loading, Screen } from "../components/layout/Screen";
import { useAuth } from "../hooks/useAuth";
import type { AuthProviderName } from "../types/api";

/** Marks the state of a sign-in the mobile app started (backend OAuthService.start). */
const APP_STATE_PREFIX = "app.";
const APP_RETURN_DEFAULT = "sportmate://auth/callback";
const APP_RETURN_PATTERN = /^(sportmate|exps?):\/\/[^\s?#]+$/;

/**
 * The app's link for a sign-in it started: "app.<base64url link>.<random>" carries the
 * link (an exp:// one in Expo Go); an older "app.<random>" means the installed app.
 */
function appReturnLink(state: string, provider: string, search: string): string {
  const parts = state.slice(APP_STATE_PREFIX.length).split(".");
  let base = APP_RETURN_DEFAULT;
  if (parts.length === 2) {
    try {
      const decoded = atob(parts[0].replace(/-/g, "+").replace(/_/g, "/"));
      if (APP_RETURN_PATTERN.test(decoded)) base = decoded;
    } catch {
      // not base64: keep the default
    }
  }
  return `${base}/${provider}${search}`;
}

/** Where LINE/Google send the browser back with `?code=…&state=…`. */
export function OAuthCallbackPage() {
  const { provider } = useParams() as { provider: AuthProviderName };
  const [params] = useSearchParams();
  const { acceptSession } = useAuth();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const [backTo, setBackTo] = useState("/login");
  // The sign-in came back to a browser that did not start it: offer to start it here.
  const [canRetry, setCanRetry] = useState(false);
  const [retrying, setRetrying] = useState(false);
  // A sign-in the app started: the link that takes the code back to the app.
  const [appLink, setAppLink] = useState<string | null>(null);
  // The code works once; React's development double effect must not send it twice.
  const handled = useRef(false);

  useEffect(() => {
    if (handled.current) return;
    handled.current = true;
    const code = params.get("code");
    const state = params.get("state");
    if (state?.startsWith(APP_STATE_PREFIX)) {
      // The mobile app started this sign-in: give the code back to it. The app checks
      // the state and finishes the sign-in itself. This also runs in Safari when LINE's
      // app came back there instead of to the app's sign-in browser.
      const link = appReturnLink(state, provider, window.location.search);
      setAppLink(link);
      window.location.replace(link);
      return;
    }
    const flow = takePendingFlow(state);
    if (flow?.purpose === "link") setBackTo("/profile/edit");

    if (params.get("error")) {
      // The user pressed cancel on the provider's screen.
      navigate(flow?.purpose === "link" ? "/profile/edit" : "/login", { replace: true });
      return;
    }
    if (!flow || flow.provider !== provider || !code || !state) {
      // Usually not an expired flow: on iPhone the LINE app returns to Safari even
      // when the sign-in started in the home-screen app or in LINE's own browser.
      setError(
        `ログインを始めた画面とは別のブラウザに戻ってきたため、ログインを完了できませんでした。このブラウザで${PROVIDER_LABELS[provider] ?? ""}ログインをやり直してください。`,
      );
      setCanRetry(provider in PROVIDER_LABELS);
      return;
    }
    const body = { code, state, flow_token: flow.flowToken };

    if (flow.purpose === "link") {
      linkAccount(provider, body)
        .then((methods) => {
          queryClient.setQueryData(["login-methods"], methods);
          navigate("/profile/edit", { replace: true, state: { linked: provider } });
        })
        .catch((err) => setError(linkErrorMessage(err, provider)));
      return;
    }

    finishLogin(provider, body)
      .then((result) => {
        if (result.result === "signed_in") {
          acceptSession(result.session);
          navigate(flow.returnTo, { replace: true });
        } else {
          navigate("/signup/social", { replace: true, state: { ...result, provider, returnTo: flow.returnTo } });
        }
      })
      .catch((err) => setError(loginErrorMessage(err, provider)));
  }, [provider, params, acceptSession, navigate, queryClient]);

  if (appLink) {
    return (
      <Screen title={`${PROVIDER_LABELS[provider] ?? ""}ログイン`}>
        <div className="stack">
          <p className="muted">アプリに戻っています。開かないときは、下のボタンを押してください。</p>
          <a className="btn" href={appLink}>
            アプリに戻る
          </a>
        </div>
      </Screen>
    );
  }
  if (!error) return <Loading />;
  return (
    <Screen title={`${PROVIDER_LABELS[provider] ?? ""}ログイン`} back={backTo}>
      <div className="stack">
        <p className="alert error" role="alert">
          {error}
        </p>
        {canRetry && (
          <button
            type="button"
            className="btn"
            disabled={retrying}
            onClick={() => {
              setRetrying(true);
              retryHere(provider).catch(() => {
                setRetrying(false);
                setError("サーバーに接続できませんでした。");
              });
            }}
          >
            {retrying ? "移動中…" : `このブラウザで${PROVIDER_LABELS[provider]}ログインする`}
          </button>
        )}
        <Link className={canRetry ? "btn2" : "btn"} to={backTo} replace>
          戻る
        </Link>
      </div>
    </Screen>
  );
}

function loginErrorMessage(err: unknown, provider: AuthProviderName): string {
  if (err instanceof ApiError && err.detail === "email_in_use") {
    return `この${PROVIDER_LABELS[provider]}アカウントのメールアドレスで登録済みのアカウントがあります。ログイン画面の「メールアドレスでログイン」から入ってから、プロフィール編集の「ログイン方法」で${PROVIDER_LABELS[provider]}を連携してください。`;
  }
  if (err instanceof ApiError && err.status === 404) return "このログイン方法は現在利用できません。";
  return "ログインできませんでした。もう一度お試しください。";
}

function linkErrorMessage(err: unknown, provider: AuthProviderName): string {
  if (err instanceof ApiError && err.status === 409) {
    return err.detail === "identity_taken"
      ? `この${PROVIDER_LABELS[provider]}アカウントは別のSportMateアカウントで使われています。`
      : `すでに別の${PROVIDER_LABELS[provider]}アカウントが連携されています。`;
  }
  return "連携できませんでした。もう一度お試しください。";
}
