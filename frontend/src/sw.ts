/// <reference lib="webworker" />
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { describeNotification } from "./notificationText";
import type { AppNotification } from "./types/api";

declare const self: ServiceWorkerGlobalScope;

// The app shell, served offline and updated in the background.
precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();
// The sign-in callback always loads the current page from the network: an app sign-in
// is handed back to the app there (OAuthCallbackPage), and an older cached version of
// the page would not know how, ending the sign-in in the browser.
registerRoute(
  new NavigationRoute(createHandlerBoundToURL("index.html"), { denylist: [/^\/api\//, /^\/media\//, /^\/auth\/callback\//] }),
);

// A new version takes over as soon as it is installed.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

// Web Push: the payload is an inbox entry (see backend app/services/web_push.py).
self.addEventListener("push", (event) => {
  let notification: AppNotification;
  try {
    notification = event.data?.json();
  } catch {
    return;
  }
  if (!notification) return;
  const { text, to } = describeNotification(notification);
  event.waitUntil(
    self.registration.showNotification("SportMate", {
      body: text,
      icon: "/pwa-192x192.png",
      // One entry per notification; a repeat delivery replaces it.
      tag: `notification-${notification.id}`,
      data: { to: to ?? "/notifications" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const to: string = event.notification.data?.to ?? "/";
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
      const open = windows.find((w) => new URL(w.url).origin === self.location.origin);
      if (open) {
        await open.focus();
        await open.navigate(to).catch(() => undefined);
      } else {
        await self.clients.openWindow(to);
      }
    })(),
  );
});
