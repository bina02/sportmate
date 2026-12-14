/**
 * Installing to the home screen and Web Push, without React. The hooks in
 * hooks/usePwa.ts wrap these for the screens.
 */
import { getPushConfig, registerPushDevice, unregisterPushDevice, type PushSubscriptionBody } from "./api/push";

// ---------- Install ----------

type InstallPromptEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

let deferredPrompt: InstallPromptEvent | null = null;
const listeners = new Set<() => void>();
const changed = () => listeners.forEach((l) => l());

export function onInstallChange(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/** Started from main.tsx so that the browser's one install event is not missed. */
export function watchInstallPrompt() {
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredPrompt = event as InstallPromptEvent;
    changed();
  });
  window.addEventListener("appinstalled", () => {
    deferredPrompt = null;
    changed();
  });
}

export const isStandalone = () =>
  window.matchMedia("(display-mode: standalone)").matches ||
  (navigator as Navigator & { standalone?: boolean }).standalone === true;

/** iPhone and iPad, including iPads that report themselves as a Mac. */
export const isIos = () =>
  /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.userAgent.includes("Mac") && navigator.maxTouchPoints > 1);

/**
 * installed: running from the home screen. prompt: the browser can show its install
 * dialog. ios: Safari has no dialog; the user adds it from the share menu. none: this
 * browser offers neither.
 */
export type InstallState = "installed" | "prompt" | "ios" | "none";

export function installState(): InstallState {
  if (isStandalone()) return "installed";
  if (deferredPrompt) return "prompt";
  if (isIos()) return "ios";
  return "none";
}

export async function promptInstall(): Promise<boolean> {
  if (!deferredPrompt) return false;
  const prompt = deferredPrompt;
  deferredPrompt = null;
  await prompt.prompt();
  const { outcome } = await prompt.userChoice;
  changed();
  return outcome === "accepted";
}

// ---------- Web Push ----------

/**
 * on / off: this device does or does not get notifications. denied: blocked in the
 * browser settings. needs-install: iPhone and iPad take push only once added to the
 * home screen. unsupported: this browser has no Web Push. unavailable: the server has
 * no push key configured.
 */
export type PushState = "on" | "off" | "denied" | "needs-install" | "unsupported" | "unavailable";

const pushSupported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

// The endpoint this device is registered with, so signing out can remove it at once.
let knownEndpoint: string | null = null;

async function currentSubscription(): Promise<PushSubscription | null> {
  const registration = await navigator.serviceWorker.ready;
  return registration.pushManager.getSubscription();
}

function toBody(subscription: PushSubscription): PushSubscriptionBody {
  const json = subscription.toJSON();
  return { endpoint: subscription.endpoint, keys: { p256dh: json.keys!.p256dh, auth: json.keys!.auth } };
}

export async function pushState(): Promise<PushState> {
  if (!pushSupported()) return isIos() && !isStandalone() ? "needs-install" : "unsupported";
  const { public_key } = await getPushConfig();
  if (!public_key) return "unavailable";
  if (Notification.permission === "denied") return "denied";
  const subscription = Notification.permission === "granted" ? await currentSubscription() : null;
  knownEndpoint = subscription?.endpoint ?? null;
  return subscription ? "on" : "off";
}

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const base64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
}

/** Asks for permission (the browser's dialog) and registers this device. */
export async function enablePush(): Promise<PushState> {
  const { public_key } = await getPushConfig();
  if (!public_key) return "unavailable";
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return permission === "denied" ? "denied" : "off";
  const registration = await navigator.serviceWorker.ready;
  const subscription =
    (await registration.pushManager.getSubscription()) ??
    (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(public_key) }));
  await registerPushDevice(toBody(subscription));
  knownEndpoint = subscription.endpoint;
  return "on";
}

export async function disablePush(): Promise<PushState> {
  const subscription = await currentSubscription();
  if (subscription) {
    await unregisterPushDevice(subscription.endpoint).catch(() => undefined);
    await subscription.unsubscribe();
  }
  knownEndpoint = null;
  return "off";
}

/**
 * After signing in: a device that already takes push is registered for this account,
 * which also moves it away from an account used on it before.
 */
export async function syncPushDevice() {
  if (!pushSupported() || Notification.permission !== "granted") return;
  const subscription = await currentSubscription();
  if (!subscription) return;
  knownEndpoint = subscription.endpoint;
  await registerPushDevice(toBody(subscription));
}

/** Before signing out: this device stops getting the account's notifications. */
export function forgetPushDevice() {
  const endpoint = knownEndpoint;
  knownEndpoint = null;
  if (endpoint) unregisterPushDevice(endpoint).catch(() => undefined);
}
