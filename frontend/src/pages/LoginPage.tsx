import { useEffect, useState, type FormEvent } from "react";
import { preload } from "react-dom";
import { useLocation, useNavigate } from "react-router";
import { errorMessage } from "../api/errors";
import { AppLogo } from "../components/ui/AppLogo";
import { SocialButtons, useOAuthProviders } from "../components/SocialButtons";
import { useAuth } from "../hooks/useAuth";

// One photo per sport, shown in this order. Credits: public/login/CREDITS.md
const SLIDES = ["soccer", "surfing", "tennis", "basketball", "volleyball", "baseball", "badminton", "running", "golf"];
const SLIDE_MS = 4500;
const slideSrc = (name: string) => `/login/${name}.webp`;

export function LoginPage() {
  const { accountDeleted } = useAuth();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const { data: providers, isSuccess: providersLoaded } = useOAuthProviders();
  // LINE and Google are the only way in. A server that answers with no providers (local
  // development without keys) falls back to the email form so the app can still be tried.
  // A failed request (the API restarting during a deploy) is not "no providers": the
  // query keeps retrying and the buttons appear once the API answers.
  const noProviders = providersLoaded && providers.length === 0;
  const shown = useSlideshow();
  const slide = shown % SLIDES.length;
  // The first photo is the page's largest paint: ask for it before anything else.
  preload(slideSrc(SLIDES[0]), { as: "image", fetchPriority: "high" });
  // Only the photo on screen, the one fading out and the next one are in the page, so
  // each photo is downloaded a slide ahead instead of all nine at once.
  const near = (i: number) => {
    const d = (i - slide + SLIDES.length) % SLIDES.length;
    return d <= 1 || (d === SLIDES.length - 1 && shown > 0);
  };

  return (
    <div className="login-screen">
      <div className="login-slides" aria-hidden="true">
        {SLIDES.map(
          (name, i) =>
            near(i) && (
              <img
                key={name}
                src={slideSrc(name)}
                alt=""
                className={i === slide ? "on" : ""}
                decoding="async"
                fetchPriority={i === 0 ? "high" : "low"}
              />
            ),
        )}
      </div>
      <div className="login-shade" />
      <div className="login-bottom">
        <div className="login-logo">
          <AppLogo size={42} />
          SportMate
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

/** How many times the photo has changed; moves on by itself, and stays put for reduced motion. */
function useSlideshow() {
  const [shown, setShown] = useState(0);
  useEffect(() => {
    if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const timer = setInterval(() => setShown((n) => n + 1), SLIDE_MS);
    return () => clearInterval(timer);
  }, []);
  return shown;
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
