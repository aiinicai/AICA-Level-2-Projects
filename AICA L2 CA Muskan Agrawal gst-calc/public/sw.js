// Service worker: keeps a copy of the app so it opens without internet.
const CACHE = "bahi-v1";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

// Internet first, so updates show at once. The saved copy is used only when offline.
self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin) return;

  event.respondWith(
    (async () => {
      const cache = await caches.open(CACHE);
      try {
        const response = await fetch(request);
        if (response.ok) event.waitUntil(cache.put(request, response.clone()));
        return response;
      } catch (error) {
        const saved = await cache.match(request, { ignoreVary: true });
        if (saved) return saved;
        if (request.mode === "navigate") {
          const home = await cache.match("/", { ignoreVary: true });
          if (home) return home;
        }
        throw error;
      }
    })()
  );
});
