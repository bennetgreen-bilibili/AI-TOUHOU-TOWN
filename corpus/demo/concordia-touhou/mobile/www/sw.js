const CACHE_NAME = "touhou-daily-v1";
const CORE_ASSETS = [
  "./",
  "./index.html",
  "./styles.css",
  "./app.js",
  "./pyodide-worker.js",
  "./py_bundle.zip",
  "./manifest.json",
  "./icon.svg"
];

self.addEventListener("install", (ev) => {
  ev.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(CORE_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (ev) => {
  const url = new URL(ev.request.url);
  // 跳过外部大模型 API POST 请求，仅缓存静态资源与 Pyodide WASM
  if (ev.request.method !== "GET") return;
  const isLocal = url.origin === self.location.origin;
  const isPyodideCdn = url.hostname.includes("jsdelivr.net") && url.pathname.includes("/pyodide/");
  if (!isLocal && !isPyodideCdn) return;

  ev.respondWith(
    caches.match(ev.request).then((cached) => {
      if (cached) return cached;
      return fetch(ev.request).then((resp) => {
        if (resp && resp.status === 200) {
          const clone = resp.clone();
          caches.open(CACHE_NAME).then((c) => c.put(ev.request, clone));
        }
        return resp;
      });
    })
  );
});
