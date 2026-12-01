// Service worker: offline shell, fresh data when online, and push notifications.
const SHELL = 'shell-v3';
const ASSETS = ['./', 'index.html', 'app.js', 'styles.css', 'manifest.webmanifest', 'icons/icon-192.png'];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== SHELL && k !== 'data').map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// network first for everything (fresh data and code), cache as fallback when offline
self.addEventListener('fetch', (e) => {
  if (e.request.method !== 'GET') return;
  const url = new URL(e.request.url);
  if (url.origin !== location.origin) return;
  const bucket = url.pathname.includes('/data/') ? 'data' : SHELL;
  e.respondWith(fetch(e.request).then((res) => {
    const copy = res.clone();
    caches.open(bucket).then((c) => c.put(e.request.url.split('?')[0], copy));
    return res;
  }).catch(() => caches.match(e.request.url.split('?')[0])));
});

self.addEventListener('push', (e) => {
  let d = {};
  try { d = e.data.json(); } catch { d = { title: 'FPL Companion', body: e.data?.text() || '' }; }
  e.waitUntil(self.registration.showNotification(d.title || 'FPL Companion', {
    body: d.body || '', icon: 'icons/icon-192.png', badge: 'icons/icon-192.png', tag: d.kind || 'fpl',
    data: { tab: d.kind === 'rivals' ? 'rivals' : d.kind === 'price' ? 'prices' : 'home' },
  }));
});

self.addEventListener('notificationclick', (e) => {
  e.notification.close();
  e.waitUntil(self.clients.matchAll({ type: 'window' }).then((cs) => {
    if (cs.length) return cs[0].focus();
    return self.clients.openWindow('./');
  }));
});
