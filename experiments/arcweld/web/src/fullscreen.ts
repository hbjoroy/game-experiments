// Browsers want a tap, click or key before full screen. A controller button does not count.
export type Source = "Press" | "Controller";
type Store = (key: string, value?: string) => string | null;

// Read once at start. In a tab, the same media query also matches after `requestFullscreen`.
const installed =
  matchMedia("(display-mode: standalone), (display-mode: fullscreen)").matches ||
  ("standalone" in navigator && navigator.standalone === true);
const android = /Android/i.test(navigator.userAgent);

// iPhone browsers have no full screen for pages. The home screen app is the only way there.
export const needsHomeScreen = !installed && /iPhone|iPod/.test(navigator.userAgent);

export const fullscreen = (
  store: Store,
  changed: (state: "Hidden" | "On" | "Off") => void,
  needsPress: () => void,
) => {
  const available = document.fullscreenEnabled && !installed;
  // Android starts full screen by default. A saved "no" wins, and so does leaving by gesture
  // for the rest of the visit.
  let automatic = available && android && store("full") !== "no";
  const report = () => changed(!available ? "Hidden" : document.fullscreenElement ? "On" : "Off");
  const enter = () => document.documentElement.requestFullscreen({ navigationUI: "hide" });
  document.addEventListener("fullscreenchange", () => {
    if (!document.fullscreenElement) automatic = false;
    report();
  });
  report();
  return {
    toggle: async (from: Source) => {
      if (!available) return;
      const leaving = document.fullscreenElement !== null;
      try {
        await (leaving ? document.exitFullscreen() : enter());
        store("full", leaving ? "no" : "yes");
      } catch {
        // A refusal after a real press is final. One after a controller button is not.
        if (from === "Press") changed("Hidden");
        else needsPress();
      }
    },
    // Call from the tap that starts a run. Browsers refuse full screen without one.
    start: () => {
      if (automatic && !document.fullscreenElement) enter().catch(() => undefined);
    },
  };
};
