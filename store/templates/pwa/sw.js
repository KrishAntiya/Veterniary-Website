{% load static %}/* Swastik Pharma service worker.
 * Pages always come from the network (cart, prices and CSRF tokens stay fresh);
 * when the network fails, the cached offline page is shown.
 * Static files, product images and CDN assets are served from cache and refreshed
 * in the background. Bump CACHE to throw away everything cached by an older version.
 */
const CACHE = 'swastik-v1';
const OFFLINE_URL = '/offline/';
const PRECACHE = [
  OFFLINE_URL,
  '{% static "css/styles.css" %}',
  '{% static "images/logo.png" %}',
  '{% static "icons/icon-192.png" %}',
  '{% static "icons/favicon-32.png" %}',
];
const STATIC_PREFIX = '{% get_static_prefix %}';
const MEDIA_PREFIX = '/media/';
const CDN_HOSTS = ['cdnjs.cloudflare.com', 'unpkg.com', 'fonts.googleapis.com', 'fonts.gstatic.com'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isCacheable(url) {
  if (url.origin === self.location.origin) {
    return url.pathname.startsWith(STATIC_PREFIX) || url.pathname.startsWith(MEDIA_PREFIX);
  }
  return CDN_HOSTS.includes(url.hostname);
}

function staleWhileRevalidate(request) {
  return caches.open(CACHE).then((cache) =>
    cache.match(request).then((cached) => {
      const fresh = fetch(request)
        .then((response) => {
          if (response && (response.ok || response.type === 'opaque')) {
            cache.put(request, response.clone());
          }
          return response;
        })
        .catch(() => cached);
      return cached || fresh;
    })
  );
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;

  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request).catch(() => caches.match(OFFLINE_URL))
    );
    return;
  }

  const url = new URL(request.url);
  if (isCacheable(url)) {
    event.respondWith(staleWhileRevalidate(request));
  }
  // Everything else (HTMX calls, /manage/, etc.) goes straight to the network.
});
