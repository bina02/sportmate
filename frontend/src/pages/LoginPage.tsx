import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { errorMessage } from "../api/errors";
import { SocialButtons, useOAuthProviders } from "../components/SocialButtons";
import { useAuth } from "../hooks/useAuth";
import { isStandalone } from "../pwa";

export function LoginPage() {
  const { login, accountDeleted } = useAuth();
  const navigate = useNavigate();
  const from = (useLocation().state as { from?: string } | null)?.from ?? "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const { data: providers, isPending: providersPending } = useOAuthProviders();
  // Email login is only for accounts made before sign-up became LINE/Google only,
  // so it stays folded away. A server with no LINE/Google keys (local dev) shows it.
  const [showEmail, setShowEmail] = useState(false);
  const emailOpen = showEmail || (!providersPending && (providers?.length ?? 0) === 0);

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
    <div className="screen">
      <form className="body centered auth" onSubmit={onSubmit}>
        <h1 className="brand">SportMate</h1>
        <p className="tagline">沖縄で一緒にプレーする仲間を探そう</p>
        {accountDeleted && (
          <p className="alert success" role="status">
            退会しました。ご利用ありがとうございました。
          </p>
        )}
        <SocialButtons returnTo={from} />
        <p className="muted center small">はじめての方も、上のボタンからそのまま登録できます。</p>
        {emailOpen ? (
          <>
            <div className="divider">
              <span>以前メールアドレスで登録した方</span>
            </div>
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
          </>
        ) : (
          <p className="center">
            <button type="button" className="text-btn muted" onClick={() => setShowEmail(true)}>
              メールアドレスでログイン（以前に登録した方）
            </button>
          </p>
        )}
        {/* Browsing without an account is for the website; the installed app starts here. */}
        {!isStandalone() && (
          <p className="center">
            <Link to="/" className="text-btn muted">
              ログインせずに試合を見る
            </Link>
          </p>
        )}
        <div className="card soft">
          <div className="card-title small">登録時に入力する項目</div>
          <p className="muted">
            LINE・Googleで続けたあと、ニックネーム、生年月日、活動エリアの3つを入力します。中学生・高校生の表示は生年月日から自動で付き、毎年4月に更新されます。生年月日は公開されません。
          </p>
        </div>
      </form>
    </div>
  );
}
