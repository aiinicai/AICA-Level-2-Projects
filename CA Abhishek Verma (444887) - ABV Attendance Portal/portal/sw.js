// v3: network-first so employees always receive the latest portal after a deployment.
// The cached copy is used only when the phone is offline.
const CACHE='abv-attendance-v5.8';
const ASSETS=['./','./index.html','./app.js','./payroll.js','./docs.js','./ca-logo.png','./config.js','./manifest.webmanifest','./icon.svg'];
self.addEventListener('install',e=>{self.skipWaiting();e.waitUntil(caches.open(CACHE).then(c=>c.addAll(ASSETS)).catch(()=>{}))});
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET'||new URL(e.request.url).origin!==location.origin)return;
  e.respondWith(fetch(e.request).then(resp=>{if(resp&&resp.ok){const copy=resp.clone();caches.open(CACHE).then(c=>c.put(e.request,copy))}return resp})
    .catch(()=>caches.match(e.request).then(r=>r||caches.match('./index.html'))));
});
