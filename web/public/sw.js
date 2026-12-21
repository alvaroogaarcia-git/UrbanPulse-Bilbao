/* UrbanPulse Bilbao service worker: app shell, offline data and map tiles.
 *
 *  - App shell (index, manifest, icons) precached; hashed /assets/* cached on first use.
 *  - GET /api/* → network first; the last good response is kept so the map, saved routes
 *    and profile still show offline. The live stream (SSE) and non-GET requests are never cached.
 *  - Map tiles → stale-while-revalidate, capped at MAX_TILES entries.
 */
const VERSION = 'v1';
const SHELL = `up-shell-${VERSION}`;
const ASSETS = `up-assets-${VERSION}`;
const API = `up-api-${VERSION}`;
const TILES = `up-tiles-${VERSION}`;
const MAX_TILES = 600;
const SHELL_URLS = ['/', '/index.html', '/manifest.webmanifest', '/icons/icon-192.png', '/icons/icon-512.png'];
const TILE_HOSTS = ['arcgisonline.com', 'tile-cyclosm.openstreetmap.fr', 'tile.openstreetmap.fr', 'tile.openstreetmap.org'];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((c) => c.addAll(SHELL_URLS)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('up-') && !k.endsWith(VERSION)).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'logout') event.waitUntil(caches.delete(API));
});

async function trim(cacheName, max) {
  const cache = await caches.open(cacheName);
  const keys = await cache.keys();
  for (let i = 0; i < keys.length - max; i++) await cache.delete(keys[i]);
}

async function networkFirst(request) {
  const cache = await caches.open(API);
  try {
    const res = await fetch(request);
    if (res.ok) await cache.put(request, res.clone());
    return res;
  } catch {
    const hit = await cache.match(request);
    if (hit) return hit;
    return new Response(JSON.stringify({ code: 'OFFLINE', message: 'You are offline and this data was not saved on the device.' }), {
      status: 503, headers: { 'Content-Type': 'application/json' },
    });
  }
}

async function cacheFirst(request, cacheName) {
  const hit = await caches.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) (await caches.open(cacheName)).put(request, res.clone());
  return res;
}

async function staleWhileRevalidate(request) {
  const cache = await caches.open(TILES);
  const hit = await cache.match(request);
  const update = fetch(request)
    .then(async (res) => {
      if (res.ok || res.type === 'opaque') {
        await cache.put(request, res.clone());
        await trim(TILES, MAX_TILES);
      }
      return res;
    })
    .catch(() => hit);
  return hit || update;
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  if (url.origin === self.location.origin) {
    if (url.pathname.startsWith('/api/mobility/events/') || url.pathname.startsWith('/api/auth/')) return;
    if (url.pathname.startsWith('/api/')) {
      event.respondWith(networkFirst(req));
      return;
    }
    if (url.pathname.startsWith('/assets/')) {
      event.respondWith(cacheFirst(req, ASSETS));
      return;
    }
    if (req.mode === 'navigate') {
      event.respondWith(fetch(req).catch(() => caches.match('/index.html')));
      return;
    }
    event.respondWith(caches.match(req).then((hit) => hit || fetch(req)));
    return;
  }

  if (TILE_HOSTS.some((h) => url.hostname.endsWith(h))) event.respondWith(staleWhileRevalidate(req));
});
