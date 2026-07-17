const CACHE = 'fluxdown-v1';

self.addEventListener('install', (e) => {
    e.waitUntil(
        caches.open(CACHE).then((c) => c.addAll([
            '/',
            '/css/style.css',
            '/js/api.js',
            '/js/app.js',
            '/manifest.json',
            '/icons/icon-192.svg',
            '/icons/icon-512.svg',
        ]))
    );
    self.skipWaiting();
});

self.addEventListener('activate', (e) => {
    e.waitUntil(
        caches.keys().then((keys) => Promise.all(
            keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))
        ))
    );
    self.clients.claim();
});

self.addEventListener('fetch', (e) => {
    if (e.request.url.includes('/api/')) {
        e.respondWith(fetch(e.request).catch(() => {
            return new Response(JSON.stringify({ error: 'You are offline' }), {
                status: 503, headers: { 'Content-Type': 'application/json' },
            });
        }));
        return;
    }
    e.respondWith(
        caches.match(e.request).then((cached) => cached || fetch(e.request))
    );
});
