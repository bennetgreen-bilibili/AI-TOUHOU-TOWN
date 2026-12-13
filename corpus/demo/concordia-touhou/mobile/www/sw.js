const CACHE_NAME = "touhou-daily-v4";
const HEAVY_EXT = [".wasm", ".zip", ".bz2", ".svg"];

self.addEventListener("install", (ev) => {
  ev.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (ev) => {
  ev.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (ev) => {
  if (ev.request.method !== "GET") return;
  const url = new URL(ev.request.url);
  if (url.origin !== self.location.origin) return;

  const isHeavy = HEAVY_EXT.some((ext) => url.pathname.endsWith(ext));
  if (isHeavy) {
    // 大文件（py_bundle.zip / pyodide WASM）优先缓存，加速二次打开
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
    return;
  }

  // HTML / JS / CSS 永远网络优先，确保每次更新立即生效，仅离线时回退缓存
  ev.respondWith(
    fetch(ev.request).then((resp) => {
      if (resp && resp.status === 200) {
        const clone = resp.clone();
        caches.open(CACHE_NAME).then((c) => c.put(ev.request, clone));
      }
      return resp;
    }).catch(() => caches.match(ev.request))
  );
});
