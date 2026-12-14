import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router";
import { errorMessage } from "../api/errors";
import { Screen } from "../components/layout/Screen";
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
    <Screen title="新規登録" back="/login">
      <form className="stack auth" onSubmit={onSubmit}>
        <label className="field">
          メールアドレス
          <input
            className="input"
            type="email"
            autoComplete="email"
            required
            value={form.email}
            onChange={(e) => set({ email: e.target.value })}
          />
        </label>
        <label className="field">
          パスワード(8文字以上)
          <input
            className="input"
            type="password"
            autoComplete="new-password"
            required
            minLength={8}
            maxLength={128}
            value={form.password}
            onChange={(e) => set({ password: e.target.value })}
          />
        </label>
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
        <label className="field">
          生年月日(公開されません)
          <input
            className="input"
            type="date"
            required
            value={form.birth_date}
            onChange={(e) => set({ birth_date: e.target.value })}
          />
        </label>
        <label className="field">
          区分
          <select
            className="select"
            value={form.student_type}
            onChange={(e) => set({ student_type: e.target.value as StudentType })}
          >
            {Object.entries(STUDENT_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <span className="hint">中学生・高校生はプロフィールに学生表示が付きます。</span>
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
          {submitting ? "登録中…" : "登録する"}
        </button>
        <p className="muted center">
          すでにアカウントをお持ちの方は <Link to="/login">ログイン</Link>
        </p>
      </form>
    </Screen>
  );
}
