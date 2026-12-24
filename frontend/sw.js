// Diabetes AI Care - service worker for reminder push notifications.
// It must be served from the site root, at the address /sw.js

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));

// A push message arrived from the server (works even when Chrome is closed)
self.addEventListener("push", event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; }
  catch (e) { data = { body: event.data ? event.data.text() : "" }; }

  const title = data.title || "Diabetes AI Care";
  const options = {
    body: data.body || data.message || "You have a reminder.",
    tag: data.tag || ("reminder-" + (data.id || Date.now())),
    data: { url: data.url || "/monitoring#reminders" },
    requireInteraction: true
  };
  if (data.icon) options.icon = data.icon;
  if (data.badge) options.badge = data.badge;

  event.waitUntil(self.registration.showNotification(title, options));
});

// The user clicked the notification: open (or focus) the site
self.addEventListener("notificationclick", event => {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/monitoring#reminders";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
      for (const c of list) {
        if ("focus" in c) { c.navigate(url).catch(() => {}); return c.focus(); }
      }
      return self.clients.openWindow(url);
    })
  );
});
