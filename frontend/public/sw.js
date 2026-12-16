/* GRIID Web Push: muestra el aviso del sistema cuando la app no está visible. */

self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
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
        icon: data.icon || "/v2/assets/stitch/griid-app-icon-1024.png",
        badge: data.badge || "/v2/assets/stitch/griid-mark.png",
        tag: data.tag || "griid",
        data: { link: data.link || "/v2/notificaciones" },
        renotify: true,
        silent: false,
        vibrate: [80, 40, 80]
      });
    })()
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const link = event.notification.data?.link || "/v2/notificaciones";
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
