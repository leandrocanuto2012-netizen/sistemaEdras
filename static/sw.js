// Service worker — EDRAS 360°
// Cache seguro: só app shell/estáticos. API e dados de empresa NUNCA são cacheados.
var CACHE = 'edras360-v4';
var SHELL = ['/offline.html', '/manifest.webmanifest', '/static/layout.css', '/pwa/icon-192.png', '/pwa/icon-512.png'];

self.addEventListener('install', function (event) {
  event.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(SHELL); }).then(function () { return self.skipWaiting(); }));
});
self.addEventListener('activate', function (event) {
  event.waitUntil(caches.keys().then(function (chaves) {
    return Promise.all(chaves.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});
self.addEventListener('fetch', function (event) {
  var url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== self.location.origin) return;
  // API/sessão/dados: rede sempre, sem cache.
  if (url.pathname.indexOf('/api/') === 0) return;
  if (event.request.mode === 'navigate') {
    // HTML sempre da rede, sem cache velho; offline so sem rede.
    event.respondWith(fetch(event.request.url, {
      cache: 'no-store', credentials: 'same-origin'
    }).catch(function () { return caches.match('/offline.html'); }));
    return;
  }
  if (/\.(js|css)$/.test(url.pathname)) {
    // JS/CSS: rede primeiro (codigo novo nao fica preso no cache
    // antigo); cache so como reserva offline.
    event.respondWith(caches.open(CACHE).then(function (cache) {
      return fetch(event.request, { cache: 'no-cache' }).then(function (resposta) {
        if (resposta && resposta.ok) cache.put(event.request, resposta.clone());
        return resposta;
      }).catch(function () { return cache.match(event.request); });
    }));
    return;
  }
  if (/\.(png|jpg|jpeg|svg|ico|webmanifest)$/.test(url.pathname)) {
    event.respondWith(caches.open(CACHE).then(function (cache) {
      return cache.match(event.request).then(function (guardado) {
        var rede = fetch(event.request).then(function (resposta) {
          if (resposta && resposta.ok) cache.put(event.request, resposta.clone());
          return resposta;
        }).catch(function () { return guardado; });
        return guardado || rede;
      });
    }));
  }
});
