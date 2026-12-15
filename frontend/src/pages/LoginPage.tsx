import { useEffect, useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router";
import { errorMessage } from "../api/errors";
import { SocialButtons, useOAuthProviders } from "../components/SocialButtons";
import { useAuth } from "../hooks/useAuth";

// One photo per sport, shown in this order. Credits: public/login/CREDITS.md
const SLIDES = ["soccer", "surfing", "tennis", "basketball", "volleyball", "baseball", "badminton", "running", "golf"];
const SLIDE_MS = 4500;

export function LoginPage() {
  const { accountDeleted } = useAuth();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const { data: providers, isPending: providersPending } = useOAuthProviders();
  // LINE and Google are the only way in. A server without their keys (local development)
  // falls back to the email form so the app can still be tried.
  const noProviders = !providersPending && (providers?.length ?? 0) === 0;
  const slide = useSlideshow(SLIDES.length);

  return (
    <div className="login-screen">
      <div className="login-slides" aria-hidden="true">
        {SLIDES.map((name, i) => (
          <img key={name} src={`/login/${name}.jpg`} alt="" className={i === slide ? "on" : ""} decoding="async" />
        ))}
      </div>
      <div className="login-shade" />
      <div className="login-bars" aria-hidden="true">
        {SLIDES.map((name, i) => (
          <i key={name} className={i < slide ? "done" : i === slide ? "now" : ""}>
            <b key={i === slide ? `run-${slide}` : "idle"} />
          </i>
        ))}
      </div>

      <div className="login-bottom">
        <div className="login-logo">
          <span>S</span>SportMate
        </div>
        <h1 className="login-tagline">
          一緒に
          <br />
          スポーツしよう。
        </h1>
        <p className="login-sub">近くの試合を見つけて、すぐ参加。</p>
        {accountDeleted && (
          <p className="alert success" role="status">
            退会しました。ご利用ありがとうございました。
          </p>
        )}
        <SocialButtons returnTo={from} />
        {noProviders && <EmailLogin from={from} />}
      </div>
    </div>
  );
}

/** The index of the photo on screen; moves on by itself, and stays put for reduced motion. */
function useSlideshow(count: number) {
  const [index, setIndex] = useState(0);
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => setIndex((i) => (i + 1) % count), SLIDE_MS);
    return () => clearInterval(timer);
  }, [count]);
  return index;
}

function EmailLogin({ from }: { from: string }) {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await login(email, password);
      navigate(from, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="stack" onSubmit={onSubmit}>
      <label className="field">
        メールアドレス
        <input
          className="input"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
      </label>
      <label className="field">
        パスワード
        <input
          className="input"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {error && (
        <p className="alert error" role="alert">
          {error}
        </p>
      )}
      <button className="btn" disabled={submitting}>
        {submitting ? "ログイン中…" : "ログイン"}
      </button>
    </form>
  );
}
