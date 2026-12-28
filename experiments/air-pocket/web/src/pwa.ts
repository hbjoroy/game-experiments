/// <reference types="vite/client" />
// Installable app (public/manifest.json) with offline play (public/sw.js). Production builds only:
// a worker in `npm run dev` would serve stale files between edits.

/** What the page tells the worker (the `message` handler in public/sw.js). */
type Message =
  | { readonly type: "store"; readonly urls: readonly string[] }
  | { readonly type: "prune"; readonly code: readonly string[] };

export const registerOffline = (): void => {
  if (!import.meta.env.PROD || !("serviceWorker" in navigator)) return;
  // `ready` waits for the first worker to activate, so nothing said before then is lost.
  const tell = (message: Message): void =>
    void navigator.serviceWorker.ready.then(({ active }) => active?.postMessage(message));

  // The worker only sees requests that start after it takes over. Every finished download is
  // reported, however late, so the ones that started before that are stored too. An observer is
  // used because a single look at the resource timings misses whatever is still in flight.
  tell({ type: "store", urls: [location.href] });
  new PerformanceObserver((list) => tell({ type: "store", urls: list.getEntries().map((entry) => entry.name) })).observe({
    type: "resource",
    buffered: true,
  });

  const register = (): void => {
    navigator.serviceWorker.register("./sw.js").catch((err: unknown) => console.warn("offline support unavailable:", err));
    const scripts = [...document.querySelectorAll<HTMLScriptElement>("script[src]")].map((script) => script.src);
    const styles = [...document.querySelectorAll<HTMLLinkElement>("link[rel=stylesheet]")].map((link) => link.href);
    tell({ type: "prune", code: [...scripts, ...styles] });
  };
  if (document.readyState === "complete") register();
  else window.addEventListener("load", register, { once: true });
};
