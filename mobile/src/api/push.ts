import { apiDelete, apiGet, apiPut } from "./client";

export type PushSubscriptionBody = { endpoint: string; keys: { p256dh: string; auth: string } };

export const getPushConfig = () => apiGet<{ public_key: string | null }>("/push/config");
export const registerPushDevice = (body: PushSubscriptionBody) => apiPut<void>("/push/subscriptions", body);
export const unregisterPushDevice = (endpoint: string) =>
  apiDelete(`/push/subscriptions?endpoint=${encodeURIComponent(endpoint)}`);
