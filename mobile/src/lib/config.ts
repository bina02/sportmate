// Where the app finds the server. Set in mobile/.env (see mobile/README.md):
//   EXPO_PUBLIC_WEB_BASE_URL   the web app's origin, e.g. https://sportmate.example
//                              (CloudFront serves /api and /media there too)
//   EXPO_PUBLIC_API_BASE_URL   optional, defaults to `${WEB_BASE_URL}/api/v1`
// On a phone, "localhost" is the phone itself: use the computer's LAN address in development.

const trim = (url: string) => url.replace(/\/+$/, "");

export const WEB_BASE_URL = trim(process.env.EXPO_PUBLIC_WEB_BASE_URL ?? "http://localhost:8000");
export const API_BASE_URL = trim(process.env.EXPO_PUBLIC_API_BASE_URL ?? `${WEB_BASE_URL}/api/v1`);

/** The server gives pictures as paths on its own origin (/media/...); the app needs the full URL. */
export function mediaUrl(url: string): string;
export function mediaUrl(url: string | null | undefined): string | null;
export function mediaUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  return url.startsWith("/") ? `${WEB_BASE_URL}${url}` : url;
}

/** A link to a screen of the web app, for sharing and QR codes, which anyone can open. */
export const webUrl = (path: string) => `${WEB_BASE_URL}${path}`;
