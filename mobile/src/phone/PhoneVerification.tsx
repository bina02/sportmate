import { useQueryClient } from "@tanstack/react-query";
import { router, usePathname, type Href } from "expo-router";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Pressable, StyleSheet, Text, TextInput, View, type TextInputInstance } from "react-native";
import { ApiError } from "../api/client";
import { mergeIntoPhoneAccount, verifyPhone } from "../api/users";
import { ME_KEY } from "../auth/AuthProvider";
import { useAuth } from "../hooks/useAuth";
import type { Member, MyProfile } from "../types/api";
import { Alert, Avatar, Btn2, Button, Row, Select, T, TextBtn } from "../ui/kit";
import { Sheet } from "../ui/Sheet";
import { C } from "../ui/theme";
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

// Screens that are part of signing in: the ask waits until the user is through them.
const SIGN_IN_PATHS = ["/login", "/signup", "/auth/callback"];

/** The screen of its own that asks for the number right after sign-in. */
export const VERIFY_PHONE_PATH = "/verify-phone";

/**
 * Asks for a phone number right after sign-in, on a screen of its own with no way to
 * put it off. Someone who leaves that screen anyway is asked again before the first game
 * they join or host: that ask is a sheet over the game screen, so the game being made or
 * joined is not lost. See docs/phone-verification.md.
 */
export function PhoneVerificationProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const pathname = usePathname();
  const [pending, setPending] = useState<(() => void) | null>(null);
  const required = user?.phone_verification_required ?? false;

  // Once per signed-in user and app launch, as soon as sign-in is over.
  const askedFor = useRef<number | null>(null);
  const signingIn = SIGN_IN_PATHS.some((p) => pathname.startsWith(p));
  const onPhoneScreen = pathname.startsWith(VERIFY_PHONE_PATH);
  useEffect(() => {
    if (required && user && !signingIn && askedFor.current !== user.id) {
      askedFor.current = user.id;
      if (!onPhoneScreen) router.push({ pathname: VERIFY_PHONE_PATH, params: { returnTo: pathname } } as Href);
    }
  }, [required, user, signingIn, onPhoneScreen, pathname]);

  const requireVerifiedPhone = useCallback((then: () => void) => (required ? setPending(() => then) : then()), [required]);
  const value = useMemo(() => ({ requireVerifiedPhone }), [requireVerifiedPhone]);

  return (
    <PhoneGateContext.Provider value={value}>
      {children}
      {pending && (
        <Sheet title="電話番号の確認" onClose={() => setPending(null)}>
          <PhoneVerificationForm
            onCancel={() => setPending(null)}
            onSwitched={() => setPending(null)}
            onVerified={() => {
              setPending(null);
              pending();
            }}
          />
        </Sheet>
      )}
    </PhoneGateContext.Provider>
  );
}

/**
 * Where the phone screen goes next. Home is not the end of sign-up for an account with no
 * sports yet (an older account this login just moved to, or one made before the welcome
 * steps): it goes through them first. Any other place it was opened from is kept.
 */
export function afterPhoneScreen(me: MyProfile, returnTo: string): string {
  return returnTo === "/" && me.sports.length === 0 ? "/welcome/sports" : returnTo;
}

type FormProps = {
  onVerified: (me: MyProfile) => void;
  /** The user moved their login to the older account that already has the number. */
  onSwitched: (me: MyProfile) => void;
  /** 「やめる」 on the offer to switch accounts. Without it the form goes back to the number. */
  onCancel?: () => void;
};

const COUNTRIES = [
  { value: "JP" as Country, label: "🇯🇵 +81" },
  { value: "US" as Country, label: "🇺🇸 +1" },
];

/** The SMS check itself, shown on the phone screen and in the sheet before a game. */
export function PhoneVerificationForm({ onVerified, onSwitched, onCancel }: FormProps) {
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

  const elapsed = sentAt === null ? 0 : Math.floor((now - sentAt) / 1000);
  const remaining = Math.max(0, CODE_LIFETIME_SECONDS - elapsed);
  const expired = sentAt !== null && remaining === 0;
  const canResend = elapsed >= RESEND_AFTER_SECONDS || expired;

  const send = async () => {
    const e164 = toE164(phone, country);
    if (!e164) {
      setError(country === "JP" ? "日本の携帯電話番号(070・080・090など)を入力してください。" : "アメリカの電話番号(10桁)を入力してください。 Enter a 10-digit US number.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const confirm = await sendCode(e164);
      setConfirmCode(() => confirm);
      setCode("");
      setSentAt(Date.now());
    } catch (err) {
      setError(firebaseErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  // Runs as soon as the sixth digit is in: typed, pasted or filled in from the SMS.
  const check = async (entered: string) => {
    if (!confirmCode || expired || busy) return;
    setBusy(true);
    setError(null);
    let token: string;
    try {
      token = await confirmCode(entered);
    } catch (err) {
      setError(firebaseErrorMessage(err));
      setCode(""); // a wrong code: start over in the first cell
      setBusy(false);
      return;
    }
    try {
      const me = await verifyPhone(token);
      queryClient.setQueryData(ME_KEY, me);
      onVerified(me);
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
      const session = await mergeIntoPhoneAccount(existing.token);
      acceptSession(session);
      onSwitched(session.user);
    } catch (err) {
      setError(verifyErrorMessage(err));
    } finally {
      setBusy(false);
      forgetFirebaseUser().catch(() => undefined);
    }
  };

  if (existing) {
    return (
      <View style={{ gap: 8 }}>
        <T>この電話番号は、すでに次のアカウントで使われています。</T>
        <Row>
          <Avatar person={existing.account} />
          <T strong style={{ flex: 1 }}>
            {existing.account.nickname}
          </T>
        </Row>
        <T muted>同じ人が複数のアカウントを持つことはできません。今のログイン方法をこのアカウントに追加して、こちらでログインします。今作ったばかりのアカウントは削除されます。</T>
        {error && <Alert>{error}</Alert>}
        <Button title={busy ? "切り替えています…" : "このアカウントでログインする"} disabled={busy} onPress={moveToExisting} />
        <Btn2
          title="やめる"
          disabled={busy}
          onPress={() => {
            forgetFirebaseUser().catch(() => undefined);
            setExisting(null);
            setConfirmCode(null);
            setSentAt(null);
            setCode("");
            setError(null);
            onCancel?.();
          }}
        />
      </View>
    );
  }
  if (!firebaseConfigured()) return <Alert>現在、電話番号の確認を利用できません。時間をおいてお試しください。</Alert>;

  if (!confirmCode) {
    return (
      <View style={s.step}>
        <T style={s.title}>電話番号</T>
        <T muted>SMSで確認コードを送ります{country === "US" && " / We text you a code"}</T>
        <View style={s.phoneCard}>
          <View style={{ width: 104 }}>
            <Select compact title="国・地域 / Country" value={country} options={COUNTRIES} onChange={setCountry} />
          </View>
          <TextInput
            style={s.phoneNumber}
            accessibilityLabel={country === "JP" ? "携帯電話番号" : "電話番号 / Phone number"}
            keyboardType="phone-pad"
            autoComplete="tel"
            textContentType="telephoneNumber"
            autoFocus
            placeholder={country === "JP" ? "090 1234 5678" : "202 555 0123"}
            placeholderTextColor={C.input}
            keyboardAppearance="dark"
            value={phone}
            onChangeText={setPhone}
            onSubmitEditing={send}
          />
        </View>
        {error && <Alert style={{ alignSelf: "stretch" }}>{error}</Alert>}
        <Button title={busy ? "送信しています…" : "コードを送信"} disabled={busy || phone.trim() === ""} onPress={send} />
        <T muted small center>
          番号はほかの人に表示されません。1つの番号は1つのアカウントでのみ使えます。
        </T>
      </View>
    );
  }

  return (
    <View style={s.step}>
      <T style={s.title}>確認コード</T>
      <T muted>{phone}</T>
      <CodeCells
        value={code}
        disabled={expired}
        checking={busy}
        onChange={(next) => {
          setCode(next);
          if (next.length === CODE_LENGTH) check(next);
        }}
      />
      <T style={{ fontSize: 14, color: expired ? C.danger : C.muted, fontVariant: ["tabular-nums"] }} accessibilityLiveRegion="polite">
        {busy ? "確認しています…" : expired ? "有効期限が切れました" : `残り ${formatSeconds(remaining)}`}
      </T>
      {error && <Alert style={{ alignSelf: "stretch" }}>{error}</Alert>}
      <TextBtn small disabled={busy || !canResend} title={canResend ? "コードを再送信" : `コードを再送信（${RESEND_AFTER_SECONDS - elapsed}秒後）`} onPress={send} />
      <TextBtn
        small
        muted
        disabled={busy}
        title="電話番号を入力し直す"
        onPress={() => {
          setConfirmCode(null);
          setSentAt(null);
          setCode("");
          setError(null);
        }}
      />
    </View>
  );
}

const CODE_LENGTH = 6;

/**
 * The code as six cells. One real input lies over them, so the keyboard, paste and the
 * SMS code the keyboard offers all work as in a plain field.
 */
function CodeCells({ value, disabled, checking, onChange }: { value: string; disabled: boolean; checking: boolean; onChange: (value: string) => void }) {
  const input = useRef<TextInputInstance>(null);
  return (
    <Pressable style={s.cells} onPress={() => input.current?.focus()}>
      {Array.from({ length: CODE_LENGTH }, (_, i) => (
        <View key={i} style={[s.cell, i === value.length && { borderColor: C.primary }, (disabled || checking) && { opacity: 0.5 }]}>
          <Text style={s.cellText}>{value[i] ?? ""}</Text>
        </View>
      ))}
      <TextInput
        ref={input}
        style={s.codeInput}
        accessibilityLabel="確認コード"
        keyboardType="number-pad"
        autoComplete="sms-otp"
        textContentType="oneTimeCode"
        maxLength={CODE_LENGTH}
        autoFocus
        editable={!disabled && !checking}
        caretHidden
        value={value}
        onChangeText={(t) => onChange(t.replace(/\D/g, "").slice(0, CODE_LENGTH))}
      />
    </Pressable>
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
    const tick = () => setNow(Date.now());
    const first = setTimeout(tick, 0);
    const timer = setInterval(tick, 1000);
    return () => {
      clearTimeout(first);
      clearInterval(timer);
    };
  }, [running]);
  return now;
}

function formatSeconds(total: number): string {
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

/** The account that already has the number, when this one can move its login there. */
function existingAccount(error: unknown): Member | null {
  if (!(error instanceof ApiError) || error.status !== 409) return null;
  const detail = (error.body as { detail?: unknown } | null)?.detail as { code?: string; account?: Member } | undefined;
  return detail?.code === "PHONE_ON_ANOTHER_ACCOUNT" && detail.account ? detail.account : null;
}

const s = StyleSheet.create({
  step: { alignItems: "center", gap: 8, paddingTop: 16, alignSelf: "stretch" },
  title: { fontSize: 25, fontWeight: "900" },
  phoneCard: {
    alignSelf: "stretch",
    flexDirection: "row",
    alignItems: "center",
    height: 68,
    marginTop: 28,
    marginBottom: 14,
    paddingLeft: 4,
    paddingRight: 6,
    borderRadius: 16,
    backgroundColor: C.elevated,
    borderWidth: 1,
    borderColor: C.line,
  },
  phoneNumber: { flex: 1, minWidth: 0, height: "100%", paddingHorizontal: 12, fontSize: 24, fontWeight: "900", color: C.text },
  cells: { flexDirection: "row", justifyContent: "center", gap: 7, marginTop: 28, marginBottom: 14 },
  cell: { width: 46, height: 68, borderRadius: 16, backgroundColor: C.elevated, borderWidth: 1, borderColor: C.line, alignItems: "center", justifyContent: "center" },
  cellText: { fontSize: 32, fontWeight: "900", color: C.text },
  codeInput: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0, opacity: 0.02, color: "transparent", fontSize: 16 },
});
