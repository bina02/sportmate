// SMS codes are sent by Firebase Authentication (docs/phone-verification.md). The SDK is
// loaded only when the verification sheet opens, so it costs nothing on other screens.
import type { ConfirmationResult } from "firebase/auth";

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY ?? "",
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN ?? "",
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID ?? "",
};

export const firebaseConfigured = Boolean(config.apiKey && config.projectId);

async function firebaseAuth() {
  const [{ initializeApp, getApps }, authModule] = await Promise.all([import("firebase/app"), import("firebase/auth")]);
  const app = getApps()[0] ?? initializeApp(config);
  const auth = authModule.getAuth(app);
  auth.languageCode = "ja"; // the SMS and reCAPTCHA in Japanese
  return { auth, authModule };
}

/**
 * Text a code to `phone` (E.164). Firebase runs an invisible reCAPTCHA in `container`
 * first. Returns a function that takes the typed code and gives the Firebase ID token.
 */
export async function sendCode(phone: string, container: HTMLElement): Promise<(code: string) => Promise<string>> {
  const { auth, authModule } = await firebaseAuth();
  // A fresh element each time: a reCAPTCHA cannot be rendered twice in one element, so
  // resending (or a second try) would fail if the old one were reused.
  container.replaceChildren();
  const slot = document.createElement("div");
  container.append(slot);
  const verifier = new authModule.RecaptchaVerifier(auth, slot, { size: "invisible" });
  try {
    const confirmation: ConfirmationResult = await authModule.signInWithPhoneNumber(auth, phone, verifier);
    return async (code: string) => {
      const credential = await confirmation.confirm(code);
      return credential.user.getIdToken();
    };
  } finally {
    verifier.clear();
  }
}

/** How long a sent code is accepted in the app. Firebase's own limit is a few minutes too. */
export const CODE_LIFETIME_SECONDS = 180;
/** A new code can be asked for this long after the last one, so SMS are not sent in a burst. */
export const RESEND_AFTER_SECONDS = 30;

/**
 * Remove the Firebase user the sign-in created, so the number is not kept at Firebase
 * as well. SportMate keeps only its hash. Best effort: sign out if it cannot.
 */
export async function forgetFirebaseUser(): Promise<void> {
  const { auth, authModule } = await firebaseAuth();
  const user = auth.currentUser;
  if (!user) return;
  await authModule.deleteUser(user).catch(() => authModule.signOut(auth));
}

export type Country = "JP" | "US";

/**
 * E.164 form of what the user typed, or null if it is not a number of that country.
 * JP: `090-1234-5678` or `+81 90 1234 5678` -> `+819012345678` (mobile only; the leading
 * 0 is dropped). US: `(202) 555-0123`, `1 202 555 0123` or `+1 202-555-0123` -> `+12025550123`.
 * The same rules as the API (app/domain/account_keys.py).
 */
export function toE164(raw: string, country: Country): string | null {
  const digits = raw.replace(/[\s\-().]/g, "");
  if (country === "US") {
    const national = digits.replace(/^\+?1(?=\d{10}$)/, "");
    return /^[2-9]\d{2}[2-9]\d{6}$/.test(national) ? `+1${national}` : null;
  }
  let national: string;
  if (digits.startsWith("+81")) national = digits.slice(3);
  else if (digits.startsWith("0")) national = digits;
  else return null;
  const e164 = `+81${national.replace(/^0/, "")}`;
  return /^\+81[6-9]0\d{8}$/.test(e164) ? e164 : null;
}

/** What to tell the user for an error from Firebase. The code is added, to tell causes apart. */
export function firebaseErrorMessage(error: unknown): string {
  const code = (error as { code?: string } | null)?.code ?? "";
  const message = (() => {
    switch (code) {
      case "auth/invalid-phone-number":
        return "電話番号を確認してください。";
      case "auth/invalid-verification-code":
        return "確認コードが正しくありません。";
      case "auth/code-expired":
        return "確認コードの有効期限が切れました。もう一度送信してください。";
      case "auth/too-many-requests":
      case "auth/quota-exceeded":
        return "送信回数が多すぎます。しばらくしてからお試しください。";
      case "auth/operation-not-allowed":
      case "auth/admin-restricted-operation":
        return "この地域の電話番号にはSMSを送信できません。";
      case "auth/captcha-check-failed":
        return "ロボットでないことの確認に失敗しました。ページを再読み込みしてお試しください。";
      default:
        return "SMSを送信できませんでした。時間をおいてもう一度お試しください。";
    }
  })();
  return code ? `${message} (${code})` : message;
}
