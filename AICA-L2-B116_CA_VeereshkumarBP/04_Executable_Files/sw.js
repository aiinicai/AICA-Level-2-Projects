/* SHYV Pro Books — service worker
   Caches only the app shell (page, library, icons) so the app opens fast and offline.
   It NEVER caches login or database traffic: client data stays in Supabase only. */
const CACHE = "shyvprobooks-v3.0.0";
const SUPABASE_LIB = "https://cdn.jsdelivr.net/npm/@supabase/supabase-js@2.45.4/dist/umd/supabase.js";
const SHELL = ["./shyvprobooks.html", "./manifest.webmanifest", "./icon-192.png", "./icon-512.png", "./icon-maskable-512.png", "./apple-touch-icon.png"];

self.addEventListener("install", event => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(SHELL);
    try { await cache.add(new Request(SUPABASE_LIB, { mode: "cors" })); } catch (e) { /* library is cached on first use instead */ }
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter(k => k.startsWith("shyvprobooks-") && k !== CACHE).map(k => caches.delete(k)));
    await self.clients.claim();
  })());
});

function isApi(url) {
  return /\/(auth|rest|realtime|storage|functions)\/v1\//.test(url.pathname) || url.hostname.endsWith(".supabase.co") || url.hostname.endsWith(".supabase.in");
}

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;                       // never touch writes
  const url = new URL(req.url);
  if (isApi(url)) return;                                  // login and data: always live, never cached
  if (req.mode === "navigate") {                           // the page: newest when online, cached when offline
    event.respondWith((async () => {
      try {
        const fresh = await fetch(req);
        if (fresh.ok && url.pathname.endsWith("shyvprobooks.html")) (await caches.open(CACHE)).put("./shyvprobooks.html", fresh.clone());
        return fresh;
      } catch (e) {
        return (await caches.match("./shyvprobooks.html")) || Response.error();
      }
    })());
    return;
  }
  const sameOrigin = url.origin === self.location.origin;
  if (!sameOrigin && req.url !== SUPABASE_LIB) return;     // other sites: leave alone
  event.respondWith((async () => {                         // shell files: cache first, refresh in background
    const cached = await caches.match(req);
    const refresh = fetch(req).then(async res => { if (res.ok) (await caches.open(CACHE)).put(req, res.clone()); return res; }).catch(() => null);
    return cached || (await refresh) || Response.error();
  })());
});
