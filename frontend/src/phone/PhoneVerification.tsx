import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { useLocation } from "react-router";
import { ApiError } from "../api/client";
import { mergeIntoPhoneAccount, verifyPhone } from "../api/users";
import { ME_KEY } from "../auth/AuthProvider";
import { Avatar } from "../components/ui/Avatar";
import { Sheet } from "../components/ui/Sheet";
import { useAuth } from "../hooks/useAuth";
import type { Member } from "../types/api";
import {
  CODE_LIFETIME_SECONDS,
  RESEND_AFTER_SECONDS,
  firebaseConfigured,
  firebaseErrorMessage,
  forgetFirebaseUser,
  sendCode,
  toE164,
  type Country,
} from "./firebase";

type PhoneGate = {
  /** Run `then` now if the user may join and host, or after they verify a phone number. */
  requireVerifiedPhone: (then: () => void) => void;
};

const PhoneGateContext = createContext<PhoneGate>({ requireVerifiedPhone: (then) => then() });

export const usePhoneGate = () => useContext(PhoneGateContext);

// Screens that are part of signing in: the sheet waits until the user is through them.
const SIGN_IN_PATHS = ["/login", "/signup", "/auth/callback"];

/**
 * Asks for a phone number right after a Google (or email) sign-in, and again before the
 * first game the user joins or hosts if they put it off. Accounts made with LINE never
 * see it. See docs/phone-verification.md.
 */
export function PhoneVerificationProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const [pending, setPending] = useState<(() => void) | null>(null);
  const required = user?.phone_verification_required ?? false;

  // Once per signed-in user and page load, as soon as sign-in is over.
  const askedFor = useRef<number | null>(null);
  const signingIn = SIGN_IN_PATHS.some((p) => pathname.startsWith(p));
  useEffect(() => {
    if (required && user && !signingIn && askedFor.current !== user.id) {
      askedFor.current = user.id;
      setPending(() => () => undefined);
    }
  }, [required, user, signingIn]);

  const requireVerifiedPhone = useCallback(
    (then: () => void) => (required ? setPending(() => then) : then()),
    [required],
  );
  const value = useMemo(() => ({ requireVerifiedPhone }), [requireVerifiedPhone]);

  return (
    <PhoneGateContext.Provider value={value}>
      {children}
      {pending && (
        <PhoneVerificationSheet
          onClose={() => setPending(null)}
          onVerified={() => {
            setPending(null);
            pending();
          }}
        />
      )}
    </PhoneGateContext.Provider>
  );
}

function PhoneVerificationSheet({ onClose, onVerified }: { onClose: () => void; onVerified: () => void }) {
  const queryClient = useQueryClient();
  const [country, setCountry] = useState<Country>("JP");
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const [confirmCode, setConfirmCode] = useState<((code: string) => Promise<string>) | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The number already belongs to another (older) account: offer to log in there.
  const [existing, setExisting] = useState<{ account: Member; token: string } | null>(null);
  const { acceptSession } = useAuth();
  const [sentAt, setSentAt] = useState<number | null>(null);
  const now = useNow(sentAt !== null);
  const recaptcha = useRef<HTMLDivElement>(null);

  const elapsed = sentAt === null ? 0 : Math.floor((now - sentAt) / 1000);
  const remaining = Math.max(0, CODE_LIFETIME_SECONDS - elapsed);
  const expired = sentAt !== null && remaining === 0;
  const canResend = elapsed >= RESEND_AFTER_SECONDS || expired;

  const send = async (e?: FormEvent) => {
    e?.preventDefault();
    const e164 = toE164(phone, country);
    if (!e164) {
      setError(
        country === "JP"
          ? "日本の携帯電話番号(070・080・090など)を入力してください。"
          : "アメリカの電話番号(10桁)を入力してください。 Enter a 10-digit US number.",
      );
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const confirm = await sendCode(e164, recaptcha.current!);
      setConfirmCode(() => confirm);
      setCode("");
      setSentAt(Date.now());
    } catch (err) {
      setError(firebaseErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const check = async (e: FormEvent) => {
    e.preventDefault();
    if (!confirmCode || expired) return;
    setBusy(true);
    setError(null);
    let token: string;
    try {
      token = await confirmCode(code.trim());
    } catch (err) {
      setError(firebaseErrorMessage(err));
      setBusy(false);
      return;
    }
    try {
      queryClient.setQueryData(ME_KEY, await verifyPhone(token));
      onVerified();
      forgetFirebaseUser().catch(() => undefined);
    } catch (err) {
      const account = existingAccount(err);
      if (account) setExisting({ account, token });
      else {
        setError(verifyErrorMessage(err));
        forgetFirebaseUser().catch(() => undefined);
      }
    } finally {
      setBusy(false);
    }
  };

  const moveToExisting = async () => {
    if (!existing) return;
    setBusy(true);
    setError(null);
    try {
      acceptSession(await mergeIntoPhoneAccount(existing.token));
      onClose();
    } catch (err) {
      setError(verifyErrorMessage(err));
    } finally {
      setBusy(false);
      forgetFirebaseUser().catch(() => undefined);
    }
  };

  return (
    <Sheet title="電話番号の確認" onClose={onClose}>
      {existing ? (
        <div className="stack">
          <p>この電話番号は、すでに次のアカウントで使われています。</p>
          <div className="row">
            <Avatar person={existing.account} />
            <strong className="grow">{existing.account.nickname}</strong>
          </div>
          <p className="muted">
            同じ人が複数のアカウントを持つことはできません。今のログイン方法をこのアカウントに追加して、こちらでログインします。今作ったばかりのアカウントは削除されます。
          </p>
          {error && (
            <p className="alert error" role="alert">
              {error}
            </p>
          )}
          <button className="btn" type="button" disabled={busy} onClick={moveToExisting}>
            {busy ? "切り替えています…" : "このアカウントでログインする"}
          </button>
          <button className="btn2" type="button" disabled={busy} onClick={onClose}>
            やめる
          </button>
        </div>
      ) : !firebaseConfigured ? (
        <p className="alert error">現在、電話番号の確認を利用できません。時間をおいてお試しください。</p>
      ) : !confirmCode ? (
        <form className="stack" onSubmit={send}>
          <p className="muted">
            はじめに一度だけ、SMSで電話番号を確認します。確認が済むと試合に参加・作成できます。ドタキャンや無断欠席の記録を守り、安心して遊べる場にするためです。
          </p>
          {country === "US" && (
            <p className="muted">We text you a code once, to keep no-show records honest. You need it to join or host games. Your number is never shown to others.</p>
          )}
          <ul className="notes">
            <li>電話番号はほかの人には表示されません。SportMateには番号そのものではなく、復元できない形(ハッシュ)だけを保存します。</li>
            <li>1つの番号は1つのアカウントでのみ使えます。</li>
          </ul>
          <label className="field">
            国・地域 / Country
            <select className="select" value={country} onChange={(e) => setCountry(e.target.value as Country)}>
              <option value="JP">日本 (+81)</option>
              <option value="US">アメリカ / United States (+1)</option>
            </select>
          </label>
          <label className="field">
            {country === "JP" ? "携帯電話番号" : "電話番号 / Phone number"}
            <input
              className="input"
              type="tel"
              inputMode="tel"
              autoComplete="tel-national"
              placeholder={country === "JP" ? "090-1234-5678" : "(202) 555-0123"}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
            />
          </label>
          {error && (
            <p className="alert error" role="alert">
              {error}
            </p>
          )}
          <button className="btn" type="submit" disabled={busy || phone.trim() === ""}>
            {busy ? "送信しています…" : "確認コードを送信"}
          </button>
        </form>
      ) : (
        <form className="stack" onSubmit={check}>
          <p className="muted">{phone} にSMSで届いた6桁の確認コードを入力してください。{country === "US" && " Enter the 6-digit code we texted you."}</p>
          <label className="field">
            確認コード
            <input
              className="input"
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="[0-9]{6}"
              maxLength={6}
              disabled={expired}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            />
          </label>
          <p className={expired ? "alert error" : "muted"} role="timer" aria-live="polite">
            {expired
              ? "確認コードの有効期限が切れました。もう一度送信してください。"
              : `有効期限 残り ${formatSeconds(remaining)}`}
          </p>
          {error && (
            <p className="alert error" role="alert">
              {error}
            </p>
          )}
          <button className="btn" type="submit" disabled={busy || expired || code.length !== 6}>
            {busy ? "確認しています…" : "確認する"}
          </button>
          <div className="row">
            <button className="text-btn" type="button" disabled={busy || !canResend} onClick={() => send()}>
              {canResend ? "コードを再送信" : `再送信まで ${RESEND_AFTER_SECONDS - elapsed}秒`}
            </button>
            <button
              className="text-btn"
              type="button"
              disabled={busy}
              onClick={() => {
                setConfirmCode(null);
                setSentAt(null);
                setCode("");
                setError(null);
              }}
            >
              電話番号を入力し直す
            </button>
          </div>
        </form>
      )}
      {/* Firebase's invisible reCAPTCHA lives here. */}
      <div ref={recaptcha} />
    </Sheet>
  );
}

function verifyErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.detail === "Phone number in use") return "この電話番号はすでに別のアカウントで使われています。";
    if (error.detail === "Another phone number is already verified") return "このアカウントは別の電話番号で確認済みです。";
    if (error.status === 422) return "日本の携帯電話番号かアメリカの電話番号のみ利用できます。";
    if (error.status === 429) return "試行回数が多すぎます。しばらくしてからお試しください。";
    if (error.status === 401) return "確認に時間がかかりすぎました。もう一度コードを送信してください。";
  }
  return "確認できませんでした。時間をおいてもう一度お試しください。";
}

/** The current time, ticking every second while `running`. */
function useNow(running: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!running) return;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [running]);
  return now;
}

function formatSeconds(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** The account that already has the number, when this one can move its login there. */
function existingAccount(error: unknown): Member | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null;
  const detail = (error.body as { detail?: unknown } | null)?.detail as
    | { code?: string; account?: Member }
    | undefined;
  return detail?.code === "PHONE_ON_ANOTHER_ACCOUNT" && detail.account ? detail.account : null;
}
