/// <reference types="vite/client" />
// Installable app (public/manifest.json) with offline play (public/sw.js). Production builds only:
// a worker in `npm run dev` would serve stale files between edits.

export const registerOffline = (): void => {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  const register = (): void => {
    navigator.serviceWorker
      .register("./sw.js")
      .then(() => navigator.serviceWorker.ready)
      .then((registration) => {
        // Files fetched before the worker took over, so the first visit is enough for offline play.
        const urls = [location.href, ...performance.getEntriesByType("resource").map((entry) => entry.name)];
        registration.active?.postMessage({ type: "cache", urls });
      })
      .catch((err: unknown) => console.warn("offline support unavailable:", err));
  };
  if (document.readyState === "complete") register();
  else window.addEventListener("load", register, { once: true });
};
