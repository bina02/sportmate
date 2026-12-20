/**
 * Links that open the app. …/auth/callback/... (sportmate:// or exp:// in Expo Go) belongs to a LINE/Google sign-in
 * in progress (auth/socialFlow.ts reads it from the sign-in browser), so the router must
 * not navigate to it.
 */
export function redirectSystemPath({ path, initial }: { path: string; initial: boolean }) {
  try {
    if (path.includes("auth/callback")) return initial ? "/" : null;
    return path;
  } catch {
    return "/";
  }
}
