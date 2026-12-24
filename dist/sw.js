/* Service Worker: сначала сеть для страниц, кэш для ресурсов с версией. Запросы к /api/ не перехватываются. */
var CACHE_NAME = "klpx-9f9d31ad6a";
var PRECACHE_URLS = ["./", "./index.html", "./doska-brus.html", "./tara-pallety.html", "./mebel-stolyarka.html", "./kruglyak-fankryazh.html", "./export-sng.html", "./calculator.html", "./o-predpriyatii.html", "./kontakty.html", "./privacy.html", "./consent.html", "./favicon.svg", "./manifest.webmanifest", "./assets/css/site.css?v=9f9d31ad6a", "./assets/js/boot.js?v=9f9d31ad6a", "./assets/js/config.js?v=9f9d31ad6a", "./assets/js/klpx-data.js?v=9f9d31ad6a", "./assets/js/app.js?v=9f9d31ad6a", "./assets/js/calculator.js?v=9f9d31ad6a", "./assets/img/hero-sawmill-truck.webp", "./assets/img/emblem-256.webp", "./assets/img/cluster-doska-brus.webp", "./assets/img/cluster-tara-pallet.webp", "./assets/img/cluster-mebel-birch.webp", "./assets/img/cluster-kruglyak-timber.webp", "./assets/img/cluster-export-cis.webp"];

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(CACHE_NAME).then(function (cache) { return cache.addAll(PRECACHE_URLS); }));
  self.skipWaiting();
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE_NAME; }).map(function (k) { return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  var req = event.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.indexOf("/api/") !== -1) return;

  var isPage = req.mode === "navigate" || (req.headers.get("accept") || "").indexOf("text/html") !== -1;
  if (isPage) {
    event.respondWith(
      self.fetch(req).then(function (resp) {
        var copy = resp.clone();
        caches.open(CACHE_NAME).then(function (cache) { cache.put(req, copy); });
        return resp;
      }).catch(function () {
        return caches.match(req).then(function (hit) { return hit || caches.match("./index.html"); });
      })
    );
    return;
  }

  event.respondWith(
    caches.match(req).then(function (hit) {
      return hit || self.fetch(req).then(function (resp) {
        if (resp && resp.ok) {
          var copy = resp.clone();
          caches.open(CACHE_NAME).then(function (cache) { cache.put(req, copy); });
        }
        return resp;
      });
    })
  );
});
