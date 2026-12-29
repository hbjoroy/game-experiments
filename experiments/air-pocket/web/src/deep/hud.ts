// The score panel of the 3D caverns, as page elements over the picture.
import "@fontsource/saira-condensed/500.css";
import "@fontsource/saira-condensed/700.css";
import "./hud.css";
import type { Effect, Scene } from "../types";
import type { Hints } from "../render";
import type { Guide } from "./guide";

const el = (parent: Element, className: string, text = ""): HTMLElement => {
  const e = document.createElement("div");
  e.className = className;
  e.textContent = text;
  parent.append(e);
  return e;
};
/** Touch the page only when something changed. */
const text = (e: HTMLElement): ((value: string) => void) => {
  let shown = e.textContent;
  return (value) => {
    if (value === shown) return;
    shown = value;
    e.textContent = value;
  };
};

const DOWN: Readonly<Record<Hints, string>> = { keys: "↓", touch: "▼", pad: "down on the d-pad" };
const GO_ON: Readonly<Record<Hints, string>> = { keys: "Space", touch: "Tap", pad: "A" };

/** What to say the first time something new turns up. */
const lesson = (e: Effect, s: Scene, hints: Hints): string | undefined => {
  switch (e.kind) {
    case "Blown": return "Hold a direction as it blows to be thrown that way";
    case "CavernEntered": return s.culture === "Balkan" ? "The horns blow on the long beat of the dance" : `New move: press ${DOWN[hints]} to hop off the front of a catwalk`;
    case "GatesOpened": return "The gates are open, but not for long";
    default: return undefined;
  }
};

/** The marker over what the dynamite is about, and the line that explains it. */
const MARKER: Readonly<Record<Guide["kind"], string>> = { Blast: "Blast here", Fetch: "Dynamite", Run: "Run!", Stand: "Stand here" };
const EXPLAIN: Readonly<Record<Guide["kind"], string>> = {
  Blast: "You have dynamite. Walk into the rubble to blast it away",
  Fetch: "This rubble won't budge. Fetch the dynamite",
  Run: "The fuse is lit. Run!",
  Stand: "Stand on the horn. When it blows, it throws you up",
};
/** A guide and where it is on the page (CSS px). */
export type Marker = { readonly guide: Guide; readonly x: number; readonly y: number };
/** Closest a marker gets to the sides of the screen. */
const EDGE = 58;

export type HudContext = { readonly hiScore: number; readonly sound: string; readonly hints: Hints };

export const createHud = (parent: HTMLElement) => {
  // Asked for now rather than at first use, so they are there offline too.
  [500, 700].forEach((weight) => void document.fonts.load(`${weight} 16px "Saira Condensed"`));
  const root = el(parent, "hud");
  const panel = el(root, "hud-panel");
  const [place, air, numbers] = [el(panel, "hud-place"), el(panel, "hud-air"), el(panel, "hud-numbers")];
  const number = text(el(place, "hud-number"));
  const name = text(el(place, "hud-name"));
  el(air, "hud-label", "Air");
  const bar = el(el(air, "hud-bar"), "hud-fill");
  const seconds = text(el(air, "hud-seconds"));
  const stat = (label: string) => {
    const box = el(numbers, "hud-stat");
    el(box, "hud-label", label);
    return text(el(box, "hud-value"));
  };
  const [score, hi, crystals, lives] = [stat("Score"), stat("Best"), stat("Crystals"), stat("Lives")];
  const sound = text(el(root, "hud-sound"));
  const toast = el(root, "hud-toast");
  const notice = el(root, "hud-notice");
  const [title, detail] = [text(el(notice, "hud-title")), text(el(notice, "hud-detail"))];
  const marker = el(root, "hud-marker");
  const markerText = text(el(marker, "hud-marker-text"));
  const fuse = el(el(marker, "hud-fuse"), "hud-fill");
  const learned = new Set<string>();
  let toastUntil = 0;
  let hints: Hints = "keys";
  /** Once some rubble has been blasted, the marker is enough. */
  let blasting: "New" | "Known" = "New";

  return {
    react: (e: Effect, s: Scene, now: number): void => {
      if (e.kind === "Blast") blasting = "Known";
      const line = lesson(e, s, hints);
      if (line === undefined || learned.has(line)) return;
      learned.add(line);
      toast.textContent = line;
      toastUntil = now + (e.kind === "CavernEntered" ? 9000 : 4500);
    },
    update: (s: Scene, total: number, moment: "Playing" | "Dying" | "Completing" | "Victory", now: number, c: HudContext, mark: Marker | undefined): void => {
      hints = c.hints;
      number(`${s.level + 1}/${s.levelCount}`);
      name(s.name);
      const frac = s.airMax > 0 ? s.air / s.airMax : 0;
      bar.style.transform = `scaleX(${frac.toFixed(4)})`;
      root.dataset.air = frac < 0.2 ? "low" : frac < 0.5 ? "half" : "full";
      seconds(String(Math.ceil(s.air / 60)));
      score(s.score.toLocaleString("en").replaceAll(",", " "));
      hi(Math.max(c.hiScore, s.score).toLocaleString("en").replaceAll(",", " "));
      crystals(`${total - s.items.length}/${total}`);
      lives(String(s.lives));
      sound(c.sound);
      const playing = moment === "Playing";
      const guide = playing ? mark?.guide : undefined;
      if (guide && (blasting === "New" || guide.kind === "Run" || guide.kind === "Stand")) {
        toast.textContent = EXPLAIN[guide.kind];
        toastUntil = now + 300;
      }
      toast.classList.toggle("shown", now < toastUntil && playing);
      marker.classList.toggle("shown", guide !== undefined);
      if (mark && guide) {
        const x = Math.min(window.innerWidth - EDGE, Math.max(EDGE, mark.x));
        marker.style.transform = `translate(${x.toFixed(1)}px, ${mark.y.toFixed(1)}px)`;
        marker.dataset.points = mark.x < x - 1 ? "left" : mark.x > x + 1 ? "right" : "down";
        marker.dataset.kind = guide.kind;
        markerText(MARKER[guide.kind]);
        if (guide.kind === "Run") fuse.style.transform = `scaleX(${guide.left.toFixed(3)})`;
      }
      notice.classList.toggle("shown", moment === "Completing" || moment === "Victory");
      if (moment === "Completing") {
        title("Going up");
        detail("Counting the air you saved");
      }
      if (moment === "Victory") {
        title("All caverns cleared");
        detail(`${GO_ON[c.hints]}: another shift`);
      }
    },
  };
};
export type Hud = ReturnType<typeof createHud>;
