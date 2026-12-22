/* GRIID Web Push: muestra el aviso del sistema cuando la app no está visible. */

const OFFLINE_URL = new URL("offline.html", self.registration.scope).pathname;
const OFFLINE_CACHE = "griid-offline-v1";

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(OFFLINE_CACHE)
      .then((cache) => cache.add(OFFLINE_URL))
      .catch(() => undefined)
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  if (event.request.mode !== "navigate") return;
  event.respondWith(
    fetch(event.request).catch(() =>
      caches.match(OFFLINE_URL).then((cached) => cached || Response.error())
    )
  );
});

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = { title: "GRIID", body: event.data ? event.data.text() : "" };
  }
  event.waitUntil(
    (async () => {
      const clients = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true
      });
      if (clients.some((client) => client.visibilityState === "visible")) return;
      await self.registration.showNotification(data.title || "GRIID", {
        body: data.body || "",
        icon: data.icon || "assets/stitch/griid-app-icon-1024.png",
        badge: data.badge || "assets/stitch/griid-mark.png",
        tag: data.tag || "griid",
        data: { link: data.link || "notificaciones" },
        renotify: true,
        silent: false,
        vibrate: [80, 40, 80]
      });
    })()
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const link = event.notification.data?.link || "notificaciones";
  event.waitUntil(
    (async () => {
      const clients = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true
      });
      for (const client of clients) {
        if ("focus" in client) {
          await client.focus();
          client.postMessage({ type: "griid:notification-click", link });
          return;
        }
      }
      await self.clients.openWindow(link);
    })()
  );
});
