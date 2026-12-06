// Reklara service worker. It does one thing: when a page cannot be loaded because there is no
// connection, show the designed "Bağlantı yok" page instead of the browser's own error.
// Everything is fetched from the network first; nothing here makes the app serve stale files.
const CACHE = 'reklara-offline-v2';
const SHELL = [
  '/cevrimdisi',
  '/favicon.svg',
  '/assets/css/base.css',
  '/assets/css/site.css',
  '/assets/fonts/fonts.css',
  '/assets/fonts/bricolage-latin.woff2',
  '/assets/fonts/bricolage-latin-ext.woff2',
  '/assets/fonts/figtree-latin.woff2',
  '/assets/fonts/figtree-latin-ext.woff2',
  '/assets/fonts/caveat-latin.woff2',
  '/assets/fonts/caveat-latin-ext.woff2',
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      // Only this worker's own old caches: another app on the same origin keeps its own.
      .then((keys) => Promise.all(keys.filter((key) => key.startsWith('reklara-') && key !== CACHE).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match('/cevrimdisi')));
    return;
  }
  if (SHELL.includes(url.pathname)) {
    // Keep the offline page's own files fresh, and fall back to the saved copy without a connection.
    event.respondWith(
      fetch(request)
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE).then((cache) => cache.put(url.pathname, copy));
          }
          return response;
        })
        .catch(() => caches.match(url.pathname)),
    );
  }
});
