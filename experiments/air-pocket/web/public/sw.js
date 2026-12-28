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

// The exact URL first: the same path with another query can be an earlier deploy's version of a data
// file (?v=<hash>). Any query is the fallback, for the page itself opened with other parameters.
const cached = async (request) => (await caches.match(request)) ?? caches.match(request, { ignoreSearch: true });

const networkFirst = async (request) => {
  try {
    return await store(request, await fetch(request));
  } catch (offline) {
    const hit = await cached(request);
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

// Stores files the page downloaded without this worker: on the first visit, those requested before it
// took over. Files it already holds are left alone.
const storeMissing = async (urls) => {
  const cache = await caches.open(CACHE);
  await Promise.all(
    urls.map(async (url) => {
      if ((await cache.match(url)) === undefined)
        await cache.add(url).catch((err) => console.warn(`not available offline: ${url}`, err));
    }),
  );
};

const fileName = (request) => new URL(request.url).pathname.split("/").at(-1);

// Drops assets of earlier deploys: those the running build does not mention. `code` is the page's own
// scripts and styles; built code spells out the name of every asset it can load, so the search follows
// those names from file to file. Not having been loaded on this visit does not make a file stale.
const prune = async (code) => {
  const cache = await caches.open(CACHE);
  const roots = await Promise.all(code.map((url) => cache.match(url)));
  // Without all of the page's code (e.g. a first visit still being stored) nothing can be called stale.
  if (roots.length === 0 || roots.includes(undefined)) return;
  const assets = (await cache.keys()).filter((request) => isAsset(new URL(request.url)));
  const unmentioned = async (responses, rest) => {
    if (responses.length === 0) return rest;
    const text = (await Promise.all(responses.map((response) => response.text()))).join("\n");
    const found = rest.filter((request) => text.includes(fileName(request)));
    const next = await Promise.all(found.filter((request) => /\.(js|css)$/.test(fileName(request))).map((request) => cache.match(request)));
    return unmentioned(next.filter((response) => response !== undefined), rest.filter((request) => !found.includes(request)));
  };
  const stale = await unmentioned(roots, assets.filter((request) => !code.includes(request.url)));
  await Promise.all(stale.map((request) => cache.delete(request)));
};

// Messages from src/pwa.ts.
self.addEventListener("message", (event) => {
  const { data } = event;
  const mine = (urls) => urls.filter((url) => inScope(new URL(url)));
  switch (data?.type) {
    case "store":
      return event.waitUntil(storeMissing(mine(data.urls)));
    case "prune":
      return event.waitUntil(prune(mine(data.code)));
  }
});
