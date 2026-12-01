/* RiskPulse pocket app: offline support. Cache the app files once, then serve them without a network.
   Same-origin only: nothing is ever requested from another site. */
var CACHE = 'riskpulse-v2';
var FILES = ['./', './index.html', './style.css', './render.js', './app.js', './data/riskpulse_data.js', './manifest.webmanifest', './hero.svg',
  './icons/icon-192.png', './icons/icon-512.png', './icons/icon-180.png'];

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(FILES); }).then(function () { return self.skipWaiting(); }));
});
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});
self.addEventListener('fetch', function (e) {
  var req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  e.respondWith(caches.match(req).then(function (hit) {
    var net = fetch(req).then(function (res) {
      if (res && res.ok) { var copy = res.clone(); caches.open(CACHE).then(function (c) { c.put(req, copy); }); }
      return res;
    }).catch(function () { return hit || caches.match('./index.html'); });
    return hit || net;          // cached copy first (works offline); refreshed in the background when online
  }));
});
