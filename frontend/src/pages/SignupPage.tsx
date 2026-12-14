import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage } from "../api/errors";
import { useAuth } from "../hooks/useAuth";
import { useReferenceData } from "../hooks/useReferenceData";
import { STUDENT_TYPE_LABELS } from "../labels";
import type { StudentType } from "../types/api";

export function SignupPage() {
  const { signup } = useAuth();
  const { areas } = useReferenceData();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    email: "",
    password: "",
    nickname: "",
    birth_date: "",
    student_type: "NONE" as StudentType,
    home_area: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const set = (changes: Partial<typeof form>) => setForm((f) => ({ ...f, ...changes }));

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await signup({ ...form, home_area: form.home_area || null });
      // Next step: choose sports and skill levels, which matching needs.
      navigate("/profile", { replace: true, state: { welcome: true } });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="card">
      <h2>新規登録</h2>
      <form className="form" onSubmit={onSubmit}>
        <label>
          メールアドレス
          <input type="email" autoComplete="email" required value={form.email} onChange={(e) => set({ email: e.target.value })} />
        </label>
        <label>
          パスワード <small>(8文字以上)</small>
          <input
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={form.password}
            onChange={(e) => set({ password: e.target.value })}
          />
        </label>
        <label>
          ニックネーム
          <input required maxLength={50} value={form.nickname} onChange={(e) => set({ nickname: e.target.value })} />
        </label>
        <label>
          生年月日 <small>(公開されません)</small>
          <input type="date" required value={form.birth_date} onChange={(e) => set({ birth_date: e.target.value })} />
        </label>
        <label>
          区分
          <select value={form.student_type} onChange={(e) => set({ student_type: e.target.value as StudentType })}>
            {Object.entries(STUDENT_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          活動エリア <small>(任意)</small>
          <select value={form.home_area} onChange={(e) => set({ home_area: e.target.value })}>
            <option value="">選択しない</option>
            {areas.map((a) => (
              <option key={a}>{a}</option>
            ))}
          </select>
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={submitting}>
          {submitting ? "登録中…" : "登録する"}
        </button>
      </form>
      <p className="muted">
        すでにアカウントをお持ちの方は <Link to="/login">ログイン</Link>
      </p>
    </section>
  );
}
