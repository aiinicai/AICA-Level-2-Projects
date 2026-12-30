// Push-only service worker. It shows alerts from the organisers and opens the app when one is tapped.
// It deliberately has no fetch handler and caches nothing, so it cannot change how the app loads.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch {
    data = {};
  }
  const title = data.title || "Sean & Karen's wedding";
  event.waitUntil(
    self.registration.showNotification(title, {
      body: data.body || "Open the app to read the new message.",
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      tag: data.tag || "wedding-message",
      data: { url: data.url || "/updates" },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = new URL((event.notification.data && event.notification.data.url) || "/updates", self.location.origin).href;
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((windows) => {
      for (const client of windows) {
        if ("focus" in client) {
          if ("navigate" in client) client.navigate(target);
          return client.focus();
        }
      }
      return self.clients.openWindow(target);
    }),
  );
});