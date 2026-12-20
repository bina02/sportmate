/**
 * Push notifications. The server sends Web Push only (backend/app/services/web_push.py),
 * which a native app cannot receive; native push (APNs/FCM through Expo) needs the
 * server to store and send to Expo push tokens first. Until then the app reports
 * "unavailable" and notices are read in the app (お知らせ), refreshed live over the
 * WebSocket while it is open.
 */
export type PushState = "on" | "off" | "denied" | "unavailable";

export async function pushState(): Promise<PushState> {
  return "unavailable";
}
export async function enablePush(): Promise<PushState> {
  return "unavailable";
}
export async function disablePush(): Promise<PushState> {
  return "unavailable";
}
/** After signing in: register this device for the account (no-op until native push). */
export async function syncPushDevice() {}
/** Before signing out: stop this device getting the account's notifications. */
export function forgetPushDevice() {}
