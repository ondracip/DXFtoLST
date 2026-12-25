/* Service worker: aplikace se dá nainstalovat a otevře se hned, i když bezplatný server ještě spí.
   Stránka a soubory se berou z cache a na pozadí se obnoví (nová verze se projeví při dalším otevření);
   /api/* jde vždy na server (bez cache). */
const CACHE = "dxf2lst-v15";
const SHELL = ["/", "/manifest.webmanifest", "/icon-192.png", "/logo.webp", "/bg.webp", "/bg-mobile.webp", "/favicon-48.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(
    caches.open(CACHE).then(async (cache) => {
      const cached = await cache.match(req, { ignoreSearch: true });
      const fresh = fetch(req)
        .then((res) => {
          if (res.ok) cache.put(req, res.clone());
          return res;
        })
        .catch(() => cached || cache.match("/"));
      return cached || fresh;
    }),
  );
});
