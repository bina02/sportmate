import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { ApiError } from "../api/client";
import { errorMessage, isHandleTaken } from "../api/errors";
import { socialSignup } from "../api/oauth";
import { PROVIDER_LABELS } from "../auth/socialFlow";
import { Screen } from "../components/layout/Screen";
import { HandleField } from "../components/profile/HandleField";
import { BirthDateInput } from "../components/ui/BirthDateInput";
import { useAuth } from "../hooks/useAuth";
import { useReferenceData } from "../hooks/useReferenceData";
import type { AuthProviderName } from "../types/api";

type SignupState = {
  provider: AuthProviderName;
  signup_token: string;
  email: string | null;
  nickname: string | null;
};

/**
 * Second half of signing up with LINE/Google: the provider proved who the user is, and
 * this form asks for what it does not tell us (birth date for the age check) or what the
 * user may want to change (the nickname, prefilled from the provider's name).
 */
export function SocialSignupPage() {
  const state = useLocation().state as SignupState | null;
  if (!state?.signup_token) return <Navigate to="/login" replace />;
  return <SocialSignupForm pending={state} />;
}

function SocialSignupForm({ pending }: { pending: SignupState }) {
  const { acceptSession } = useAuth();
  const { areas } = useReferenceData();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    nickname: pending.nickname ?? "",
    handle: "",
    birth_date: "",
    home_area: "",
  });
  const [error, setError] = useState<string | null>(null);
  // The ID the server refused because someone took it first.
  const [takenHandle, setTakenHandle] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const set = (changes: Partial<typeof form>) => setForm((f) => ({ ...f, ...changes }));

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const session = await socialSignup({
        ...form,
        home_area: form.home_area || null,
        signup_token: pending.signup_token,
      });
      acceptSession(session);
      // Next: the sports they are into, then a short profile, then the practice game.
      navigate("/welcome/sports", { replace: true });
    } catch (err) {
      if (isHandleTaken(err)) {
        setTakenHandle(form.handle);
      } else if (err instanceof ApiError && err.status === 400) {
        setError("登録の有効期限(30分)が切れました。ログイン画面からもう一度お試しください。");
      } else if (err instanceof ApiError && err.status === 409) {
        setError("このアカウントはすでに登録されています。ログイン画面からログインしてください。");
      } else {
        setError(errorMessage(err));
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Screen title="プロフィールを入力" back="/login">
      <form className="stack auth" onSubmit={onSubmit}>
        <p className="alert info">
          {PROVIDER_LABELS[pending.provider]}アカウントで登録します。
          {pending.email ? `メールアドレス: ${pending.email}` : ""}
        </p>
        <label className="field">
          ニックネーム
          <input
            className="input"
            required
            maxLength={50}
            value={form.nickname}
            onChange={(e) => set({ nickname: e.target.value })}
          />
        </label>
        <HandleField value={form.handle} onChange={(handle) => set({ handle })} taken={takenHandle === form.handle} />
        <label className="field">
          生年月日(公開されません)
          <BirthDateInput value={form.birth_date} onChange={(birth_date) => set({ birth_date })} />
          <span className="hint">13歳以上の方が登録できます。</span>
        </label>
        <label className="field">
          活動エリア(任意)
          <select className="select" value={form.home_area} onChange={(e) => set({ home_area: e.target.value })}>
            <option value="">選択しない</option>
            {areas.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </label>
        {error && (
          <p className="alert error" role="alert">
            {error}
          </p>
        )}
        <button className="btn" disabled={submitting}>
          {submitting ? "登録中…" : "登録してはじめる"}
        </button>
      </form>
    </Screen>
  );
}
