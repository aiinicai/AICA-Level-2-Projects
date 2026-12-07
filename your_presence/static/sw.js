/* Your Presence service worker: network-first with offline fallback. */
const CACHE = 'yp-v2';
const SHELL = ['/static/style.css', '/static/app.js', '/static/icon.svg', '/static/icon-192.png', '/manifest.webmanifest'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === location.origin && url.pathname.startsWith('/static/')) {
    // network-first so updates ship immediately; cache is the offline fallback
    e.respondWith(fetch(req).then(res => {
      const copy = res.clone(); caches.open(CACHE).then(c => c.put(req, copy)); return res;
    }).catch(() => caches.match(req)));
    return;
  }
  if (req.mode === 'navigate') {
    e.respondWith(fetch(req).catch(() => new Response(
      '<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><body style="font-family:system-ui;display:grid;place-items:center;height:100vh;margin:0;background:#f5f6fb;color:#0f172a;text-align:center"><div><h2>You\'re offline</h2><p>Connect to the internet to check in.</p><button onclick="location.reload()" style="padding:10px 18px;border-radius:10px;border:0;background:#4338ca;color:#fff;font-weight:600">Retry</button></div>',
      { headers: { 'Content-Type': 'text/html' } })));
  }
});
