// SMS codes are sent by Firebase Authentication (docs/phone-verification.md), through
// React Native Firebase: the native SDK checks the app with APNs / Play Integrity instead
// of the web's reCAPTCHA. It needs the Firebase config files in the build (see
// mobile/README.md); without them the native module has no app and verification is
// reported as unavailable.

import { TurboModuleRegistry } from "react-native";

type FirebaseAuthModule = typeof import("@react-native-firebase/auth");
type FirebaseAppModule = typeof import("@react-native-firebase/app");

let loaded: FirebaseAuthModule | null | undefined;

/** The auth module, or null when this build has no Firebase (Expo Go, no config files). */
function firebase(): FirebaseAuthModule | null {
  if (loaded !== undefined) return loaded;
  // Ask first whether the native part is in this build: requiring the package without it
  // (Expo Go) throws while the module loads, which the app's error handler reports as a
  // crash even though the require is in a try.
  if (!TurboModuleRegistry.get("NativeRNFBTurboApp")) {
    loaded = null;
    return loaded;
  }
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const app = require("@react-native-firebase/app") as FirebaseAppModule;
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    loaded = app.getApps().length > 0 ? (require("@react-native-firebase/auth") as FirebaseAuthModule) : null;
  } catch {
    loaded = null;
  }
  return loaded;
}

export const firebaseConfigured = () => firebase() !== null;

/**
 * Text a code to `phone` (E.164). Returns a function that takes the typed code and
 * gives the Firebase ID token.
 */
export async function sendCode(phone: string): Promise<(code: string) => Promise<string>> {
  const fb = firebase();
  if (!fb) throw Object.assign(new Error("firebase unavailable"), { code: "auth/operation-not-allowed" });
  const auth = fb.getAuth();
  auth.languageCode = "ja"; // the SMS in Japanese
  const confirmation = await fb.signInWithPhoneNumber(auth, phone);
  return async (code: string) => {
    const credential = await confirmation.confirm(code);
    if (!credential?.user) throw Object.assign(new Error("no user"), { code: "auth/invalid-verification-code" });
    return credential.user.getIdToken();
  };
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
  const fb = firebase();
  if (!fb) return;
  const auth = fb.getAuth();
  const user = auth.currentUser;
  if (!user) return;
  await fb.deleteUser(user).catch(() => fb.signOut(auth));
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
      case "auth/app-not-authorized":
      case "auth/missing-client-identifier":
        return "端末の確認に失敗しました。アプリを再起動してお試しください。";
      default:
        return "SMSを送信できませんでした。時間をおいてもう一度お試しください。";
    }
  })();
  return code ? `${message} (${code})` : message;
}
