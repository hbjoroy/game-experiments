// Offline play for the installed app (registered by src/pwa.ts in production builds).
// Copied unchanged into each experiment's web/public/; candidate for shared/ (rule of three met).
//
// - assets/ files have content-hashed names and never change: cache first.
// - Everything else (index.html, manifest, data files) can change on a deploy: network first, so a
//   new version shows up at once, falling back to the cache when offline.
// Several games share one origin, so the cache is named after this worker's scope (/<game>/).

const scope = new URL(self.registration.scope);
const CACHE = `offline:${scope.pathname}`;

const inScope = (url) => url.origin === scope.origin && url.pathname.startsWith(scope.pathname);
const isAsset = (url) => url.pathname.startsWith(`${scope.pathname}assets/`);

const store = async (request, response) => {
  if (response.ok && response.type === "basic") {
    const cache = await caches.open(CACHE);
    await cache.put(request, response.clone());
  }
  return response;
};

const cacheFirst = async (request) => (await caches.match(request)) ?? store(request, await fetch(request));

const networkFirst = async (request) => {
  try {
    return await store(request, await fetch(request));
  } catch (offline) {
    const hit = await caches.match(request, { ignoreSearch: true });
    if (hit !== undefined) return hit;
    throw offline;
  }
};

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || !inScope(url) || request.headers.has("range")) return;
  event.respondWith(isAsset(url) ? cacheFirst(request) : networkFirst(request));
});

// The page lists the files it loaded before this worker took over (the first visit), so one visit
// is enough to play offline. Assets from earlier deploys that the page no longer uses are dropped.
self.addEventListener("message", (event) => {
  if (event.data?.type !== "cache" || !Array.isArray(event.data.urls)) return;
  const urls = event.data.urls.map((u) => new URL(u)).filter(inScope).map((u) => u.href);
  const keep = new Set(urls);
  event.waitUntil(
    caches.open(CACHE).then(async (cache) => {
      await Promise.all(urls.map(async (u) => ((await cache.match(u)) ? undefined : cache.add(u).catch(() => undefined))));
      const stale = (await cache.keys()).filter((r) => isAsset(new URL(r.url)) && !keep.has(r.url));
      await Promise.all(stale.map((r) => cache.delete(r)));
    }),
  );
});
