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
  const verifier = new authModule.RecaptchaVerifier(auth, container, { size: "invisible" });
  let confirmation: ConfirmationResult;
  try {
    confirmation = await authModule.signInWithPhoneNumber(auth, phone, verifier);
  } catch (error) {
    verifier.clear();
    throw error;
  }
  return async (code: string) => {
    const credential = await confirmation.confirm(code);
    const token = await credential.user.getIdToken();
    return token;
  };
}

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

/** What to tell the user for an error from Firebase. */
export function firebaseErrorMessage(error: unknown): string {
  const code = (error as { code?: string } | null)?.code ?? "";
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
    default:
      return "SMSを送信できませんでした。時間をおいてもう一度お試しください。";
  }
}
