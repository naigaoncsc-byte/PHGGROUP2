/* Minimal service worker: makes the CRM installable; network-first, never caches /api responses. */
const SHELL = "phg-shell-v1";
self.addEventListener("install", (e) => { self.skipWaiting(); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim())); });
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.pathname.startsWith("/api") || url.origin !== self.location.origin) return;
  if (e.request.mode === "navigate") {
    e.respondWith(fetch(e.request).catch(() => caches.match("/offline.html")));
    return;
  }
  if (url.pathname.startsWith("/brand/") || url.pathname === "/manifest.json") {
    e.respondWith(caches.open(SHELL).then(async (c) => (await c.match(e.request)) || fetch(e.request).then((r) => { if (r.ok) c.put(e.request, r.clone()); return r; })));
  }
});

self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { title: "Property Hub CRM", body: e.data ? e.data.text() : "" }; }
  const title = d.title || "New lead";
  const opts = { body: d.body || "", icon: "/brand/icon-192.png", badge: "/brand/favicon-64.png", tag: d.tag || "lead-alert", renotify: true, requireInteraction: d.kind !== "meta_lead_repeat", vibrate: [300, 100, 300, 100, 300], data: { url: d.url || "/admin", phone: d.phone || "" },
    actions: d.phone ? [{ action: "call", title: "Call now" }, { action: "open", title: "Open lead" }] : [{ action: "open", title: ["overdue_followups", "noon_followup_check"].includes(d.kind) ? "Open follow-ups" : "Open lead" }] };
  e.waitUntil(self.registration.showNotification(title, opts));
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const data = e.notification.data || {};
  const target = e.action === "call" && data.phone ? `tel:+91${data.phone}` : (data.url || "/admin");
  e.waitUntil((async () => {
    if (e.action === "call") { await self.clients.openWindow(target); return; }
    const all = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const same = all.find((c) => c.url.includes("/admin"));
    if (same) { await same.focus(); if ("navigate" in same) { try { await same.navigate(target); } catch (_) {} } }
    else await self.clients.openWindow(target);
  })());
});
