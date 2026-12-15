import { useMutation, useQuery } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router";
import { ApiError } from "../api/client";
import { getLoginMethods } from "../api/oauth";
import { deleteMe } from "../api/users";
import { useAuth } from "../hooks/useAuth";
import { Sheet } from "./ui/Sheet";

// Typed by accounts made with LINE or Google and no password, in place of a password.
const CONFIRM_WORD = "退会する";

/** The way out (退会), at the bottom of the profile screen. */
export function DeleteAccount() {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="text-btn danger self-start" onClick={() => setOpen(true)}>
        退会する
      </button>
      {open && <DeleteAccountSheet onClose={() => setOpen(false)} />}
    </>
  );
}

function DeleteAccountSheet({ onClose }: { onClose: () => void }) {
  const { logout } = useAuth();
  const navigate = useNavigate();
  // Same key as the login methods on the edit screen, so it is usually cached already.
  const methods = useQuery({ queryKey: ["login-methods"], queryFn: getLoginMethods });
  const hasPassword = methods.data?.has_password;
  const [password, setPassword] = useState("");
  const [typed, setTyped] = useState("");

  const remove = useMutation({
    mutationFn: () => deleteMe(hasPassword ? password : null),
    onSuccess: () => {
      logout({ accountDeleted: true });
      navigate("/login", { replace: true });
    },
  });

  const ready = hasPassword === undefined ? false : hasPassword ? password.length > 0 : typed.trim() === CONFIRM_WORD;
  const error =
    remove.error instanceof ApiError && remove.error.status === 403
      ? "パスワードが正しくありません。"
      : remove.error
        ? "退会できませんでした。時間をおいてもう一度お試しください。"
        : null;

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (ready && !remove.isPending) remove.mutate();
  };

  return (
    <Sheet title="退会する" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <ul className="notes">
          <li>参加予定・キャンセル待ちの試合はすべてキャンセルされます。</li>
          <li>ホストをしている開催前の試合は中止になり、参加者に通知されます。</li>
          <li>プロフィール、友達、ブロック、LINE・Googleとの連携、通知の設定は削除されます。</li>
          <li>送ったメッセージと過去の試合の記録は「退会したユーザー」として残ります。</li>
          <li>退会は取り消せません。同じメールアドレスやLINE・Googleで、新しいアカウントとして登録し直すことはできます。</li>
        </ul>

        {hasPassword === true && (
          <label className="field">
            確認のため、パスワードを入力してください
            <input
              className="input"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </label>
        )}
        {hasPassword === false && (
          <label className="field">
            確認のため「{CONFIRM_WORD}」と入力してください
            <input className="input" value={typed} onChange={(e) => setTyped(e.target.value)} />
          </label>
        )}

        {error && (
          <p className="alert error" role="alert">
            {error}
          </p>
        )}
        <button className="btn danger" type="submit" disabled={!ready || remove.isPending}>
          {remove.isPending ? "退会しています…" : "退会する"}
        </button>
        <button className="btn2" type="button" onClick={onClose}>
          やめる
        </button>
      </form>
    </Sheet>
  );
}
