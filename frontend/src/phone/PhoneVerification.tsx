import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, useRef, useState, type FormEvent, type ReactNode } from "react";
import { ApiError } from "../api/client";
import { verifyPhone } from "../api/users";
import { ME_KEY } from "../auth/AuthProvider";
import { Sheet } from "../components/ui/Sheet";
import { useAuth } from "../hooks/useAuth";
import { firebaseConfigured, firebaseErrorMessage, forgetFirebaseUser, sendCode, toE164, type Country } from "./firebase";

type PhoneGate = {
  /** Run `then` now if the user may join and host, or after they verify a phone number. */
  requireVerifiedPhone: (then: () => void) => void;
};

const PhoneGateContext = createContext<PhoneGate>({ requireVerifiedPhone: (then) => then() });

export const usePhoneGate = () => useContext(PhoneGateContext);

/**
 * Asks for a phone number once, before the first game a user joins or hosts. Accounts
 * made with LINE never see it. See docs/phone-verification.md.
 */
export function PhoneVerificationProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [pending, setPending] = useState<(() => void) | null>(null);
  const required = user?.phone_verification_required ?? false;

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
  const recaptcha = useRef<HTMLDivElement>(null);

  const send = async (e: FormEvent) => {
    e.preventDefault();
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
      setConfirmCode(() => null);
      const confirm = await sendCode(e164, recaptcha.current!);
      setConfirmCode(() => confirm);
    } catch (err) {
      setError(firebaseErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const check = async (e: FormEvent) => {
    e.preventDefault();
    if (!confirmCode) return;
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
    } catch (err) {
      setError(verifyErrorMessage(err));
    } finally {
      setBusy(false);
      forgetFirebaseUser().catch(() => undefined);
    }
  };

  return (
    <Sheet title="電話番号の確認" onClose={onClose}>
      {!firebaseConfigured ? (
        <p className="alert error">現在、電話番号の確認を利用できません。時間をおいてお試しください。</p>
      ) : !confirmCode ? (
        <form className="stack" onSubmit={send}>
          <p className="muted">
            試合への参加・作成の前に、一度だけSMSで電話番号を確認します。ドタキャンや無断欠席の記録を守り、安心して遊べる場にするためです。
          </p>
          {country === "US" && (
            <p className="muted">We text you a code once before your first game, to keep no-show records honest. Your number is never shown to others.</p>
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
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            />
          </label>
          {error && (
            <p className="alert error" role="alert">
              {error}
            </p>
          )}
          <button className="btn" type="submit" disabled={busy || code.length !== 6}>
            {busy ? "確認しています…" : "確認する"}
          </button>
          <button
            className="text-btn self-start"
            type="button"
            disabled={busy}
            onClick={() => {
              setConfirmCode(null);
              setCode("");
              setError(null);
            }}
          >
            電話番号を入力し直す
          </button>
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
