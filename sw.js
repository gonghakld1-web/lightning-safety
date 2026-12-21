// 서비스 워커: 앱 파일을 휴대폰에 저장해 두고(오프라인 사용), 새 버전을 올리면 바꿔 넣는다.
// c3b977e449cd은 빌드할 때 scripts/finish-app.mjs가 채운다.
const CACHE = "lightning-safety-__VERSION__";

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const list = await (await fetch("precache.json", { cache: "no-store" })).json();
      const cache = await caches.open(CACHE);
      await cache.addAll(list.files);
      await self.skipWaiting();
    })()
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const k of await caches.keys()) if (k.startsWith("lightning-safety-") && k !== CACHE) await caches.delete(k);
      await self.clients.claim();
    })()
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET" || new URL(req.url).origin !== self.location.origin) return;
  event.respondWith(
    (async () => {
      const cache = await caches.open(CACHE);
      const hit = await cache.match(req, { ignoreSearch: true });
      if (hit) return hit;
      try {
        return await fetch(req);
      } catch (e) {
        if (req.mode === "navigate") return (await cache.match("./")) || Response.error();
        throw e;
      }
    })()
  );
});
