import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { errorMessage } from "../api/errors";
import { SocialButtons } from "../components/SocialButtons";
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
        <p className="muted center">
          はじめての方は <Link to="/signup">新規登録</Link>
        </p>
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
            ニックネーム、生年月日、活動エリア。LINE・Googleで登録した場合も、最初にこの3つを入力します。中学生・高校生の表示は生年月日から自動で付き、毎年4月に更新されます。生年月日は公開されません。
          </p>
        </div>
      </form>
    </div>
  );
}
