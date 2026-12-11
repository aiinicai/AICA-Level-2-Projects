/* CompliDesk AI - service worker: caches the app so it opens and works fully offline.
   No client data passes through here; data lives in the browser's IndexedDB. */
const CACHE = "complidesk-v2.0.2";
const FILES = ["./", "./index.html", "./manifest.webmanifest", "./css/app.css",
  "./js/util.js", "./js/law.js", "./js/agenda.js", "./js/docs.js", "./js/engine.js", "./js/store.js",
  "./js/export.js", "./js/ai.js", "./js/demo.js", "./js/app.js",
  "./icons/icon-192.png", "./icons/icon-512.png", "./icons/icon-maskable-512.png", "./icons/apple-touch-icon.png"];
self.addEventListener("install", (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== self.location.origin) return; /* never touch AI or other requests */
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then((hit) => hit || fetch(e.request).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); }
    return res;
  }).catch(() => caches.match("./index.html"))));
});
