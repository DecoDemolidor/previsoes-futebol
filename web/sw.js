/* Service worker: rede primeiro (dados sempre frescos quando há internet),
   cópia guardada quando não há (a app funciona offline com os últimos dados). */
const CACHE = "previsoes-v10";
const BASE = ["./", "index.html", "style.css", "odds.js", "marcadores.js", "app.js", "manifest.webmanifest", "icons/icon-192.png",
  "dados/jogos.json", "dados/estado.json"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(BASE)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  e.respondWith(
    fetch(req).then((r) => {
      if (r.ok) {
        const copia = r.clone();
        caches.open(CACHE).then((c) => c.put(req, copia));
      }
      return r;
    }).catch(() => caches.match(req, { ignoreSearch: true }).then((r) => r || caches.match("index.html")))
  );
});
