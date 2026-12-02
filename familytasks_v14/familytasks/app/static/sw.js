// Family Tasks service worker: shows reminders as phone notifications (works when the app is closed).
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

self.addEventListener("push", event => {
  let d = {};
  try { d = event.data ? event.data.json() : {}; } catch (e) { d = {title: "Family Tasks", body: event.data ? event.data.text() : ""}; }
  event.waitUntil((async () => {
    const wins = await self.clients.matchAll({type: "window", includeUncontrolled: true});
    if (wins.some(w => w.visibilityState === "visible")) {      // app is open: it shows its own banner
      wins.forEach(w => w.postMessage({type: "push", payload: d}));
      return;
    }
    await self.registration.showNotification(d.title || "Family Tasks", {
      body: d.body || "", tag: d.tag, data: d.data || {}, actions: d.actions || [],
      icon: "/static/icon-192.png", badge: "/static/icon-192.png",
      requireInteraction: (d.data || {}).kind === "missed", vibrate: [200, 100, 200],
    });
  })());
});

self.addEventListener("notificationclick", event => {
  const d = event.notification.data || {};
  event.notification.close();
  const post = (url, body) => fetch(url, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  event.waitUntil((async () => {
    if (event.action === "done" && d.task_id) {
      await post(`/api/tasks/${d.task_id}/mark`, {day: d.day, status: "yes", updated_by: d.by || ""});
    } else if (event.action === "snooze" && d.task_id) {
      await post(`/api/tasks/${d.task_id}/snooze`, {day: d.day, minutes: 10});
    } else {
      const wins = await self.clients.matchAll({type: "window", includeUncontrolled: true});
      if (wins.length) return wins[0].focus();
      return self.clients.openWindow("/");
    }
  })());
});
