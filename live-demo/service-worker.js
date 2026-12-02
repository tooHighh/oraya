'use strict';

// The cache contains only the generic phone shell and an explicit allowlist of
// same-origin static assets. API routes, manifests (which contain the paired
// launch link), query-bearing requests, and all POSTs are never cached.
const CACHE = 'oraya-phone-static-v3';
const STATIC = [
  '/style.css', '/translations.js', '/i18n.js', '/intents.js', '/speech.js',
  '/face_privacy.js', '/frame_selection.js', '/automatic_ocr.js', '/history_answers.js',
  '/semantic_ui.js', '/dashboard.js', '/app.js', '/service-worker.js',
  '/icons/oraya-180.png', '/icons/oraya-192.png', '/icons/oraya-512.png',
];
const SHELL = ['/phone', ...STATIC];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)));
  self.skipWaiting();
});

self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith('oraya-phone-static-') && key !== CACHE).map(key => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', event => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin || url.pathname.startsWith('/api/') || url.pathname === '/manifest.webmanifest') return;

  if (request.mode === 'navigate' && url.pathname === '/phone') {
    event.respondWith(fetch(request).then(response => {
      if (response.ok && response.type === 'basic') {
        const copy = response.clone();
        caches.open(CACHE).then(cache => cache.put('/phone', copy)).catch(() => {});
      }
      return response;
    }).catch(async () => (await caches.open(CACHE)).match('/phone') || Response.error()));
    return;
  }

  if (STATIC.includes(url.pathname)) {
    event.respondWith(caches.open(CACHE).then(async cache => {
      const cached = await cache.match(url.pathname);
      if (cached) return cached;
      const response = await fetch(request);
      if (response.ok && response.type === 'basic') await cache.put(url.pathname, response.clone());
      return response;
    }));
  }
});
