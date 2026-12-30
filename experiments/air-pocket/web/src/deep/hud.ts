// The score panel of the 3D caverns, as page elements over the picture.
import "@fontsource/saira-condensed/500.css";
import "@fontsource/saira-condensed/700.css";
import "./hud.css";
import { assertNever, type Culture, type Effect, type Scene } from "../types";
import type { Hints } from "../render";
import { createChart } from "./chart";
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

/** What is new in the caverns that take after a place. */
const ENTERING: Readonly<Partial<Record<Culture, string>>> = {
  Arabic: "New move: press {down} to hop off the front of a catwalk",
  Balkan: "The horns blow on the long beat of the dance",
  Russian: "This cavern goes all the way round. The barrels free what is frozen",
  German: "The floor glows red before a hammer falls. Go right after it has struck",
};
/** The player is on the ground, or has just jumped from it, below this (pixels). */
const GROUND = 84;
/** What to say the first time something new turns up. */
const lesson = (e: Effect, s: Scene, hints: Hints): string | undefined => {
  switch (e.kind) {
    case "Blown": return "Hold a direction as it blows to be thrown that way";
    case "CavernEntered": return ENTERING[s.culture]?.replace("{down}", DOWN[hints]);
    // It keeps to the ground.
    case "CartRang": return s.player.y < GROUND ? undefined : "Hear the bell? The ore cart is coming from the right. Jump over it";
    case "CordLit": return "The cord is burning! The barrels go off one after the other, on the beat";
    case "GatesOpened": return "The gates are open, but not for long";
    case "BeltsTurned": return "The belts run the other way, but not for long";
    default: return undefined;
  }
};

/** The marker over what the dynamite is about, and the line that explains it. */
const MARKER: Readonly<Record<Guide["kind"], string>> = { Blast: "Blast here", Fetch: "Dynamite", Run: "Run!", Stand: "Stand here", Push: "Push", Next: "Next", Flee: "Run!", Ride: "Get on", Cross: "Step across", Turn: "Lever" };
const EXPLAIN: Readonly<Record<Guide["kind"], string>> = {
  Blast: "You have dynamite. Walk into the rubble to blast it away",
  Fetch: "This rubble won't budge. Fetch the dynamite",
  Run: "The fuse is lit. Run!",
  Stand: "Stand on the horn. When it blows, it throws you up",
  Push: "Walk into the box to set off the barrels. They break the ice",
  Next: "The barrels go off one after the other, on the beat",
  Flee: "This barrel goes off next. Get away from it!",
  Ride: "Get on when the steps stand still. Gold arrows go up next, blue ones down",
  Cross: "This step goes back now. Step across, and you keep going the same way",
  Turn: "The belt is as fast as you are. The lever turns it round",
};
/** A guide and where it is on the page (CSS px). */
export type Marker = { readonly guide: Guide; readonly x: number; readonly y: number };
/** Closest a marker gets to the sides of the screen. */
const EDGE = 58;
/** And to the top, where the buttons are. */
const TOP = 84;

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
  const map = document.createElement("canvas");
  map.className = "hud-map";
  root.append(map);
  const chart = createChart(map);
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
  /** The same for the barrels, which begin on their own once the cord is lit. */
  let barrels: "New" | "Known" = "New";

  /** When the hints about the man engine were first given: it is ridden often, and after a while the marker is enough. */
  const first = new Map<Guide["kind"], number>();
  const LONG = 14000;

  /** Whether a guide should say what it is about, `busy`: over something that is being said. */
  const speaks = (kind: Guide["kind"], busy: boolean, now: number): boolean => {
    switch (kind) {
      case "Run":
      case "Stand":
      case "Flee":
      case "Turn":
        return true;
      case "Ride":
      case "Cross":
        if (!first.has(kind)) first.set(kind, now);
        return now - (first.get(kind) ?? now) < LONG;
      case "Blast":
      case "Fetch":
        return blasting === "New";
      case "Push":
        return barrels === "New" && !busy;
      case "Next":
        return false;
      default:
        return assertNever(kind);
    }
  };

  return {
    react: (e: Effect, s: Scene, now: number): void => {
      if (e.kind === "Blast" && s.powder.kind === "None") blasting = "Known";
      if (e.kind === "Blast" && s.powder.kind === "Laid") barrels = "Known";
      const line = lesson(e, s, hints);
      if (line === undefined || learned.has(line)) return;
      learned.add(line);
      toast.textContent = line;
      toastUntil = now + (e.kind === "CavernEntered" ? 9000 : 4500);
    },
    update: (s: Scene, total: number, moment: "Playing" | "Dying" | "Completing" | "Victory", now: number, c: HudContext, mark: Marker | undefined, seen: number): void => {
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
      chart.update(s, seen);
      const playing = moment === "Playing";
      const guide = playing ? mark?.guide : undefined;
      if (guide && speaks(guide.kind, now < toastUntil, now)) {
        toast.textContent = EXPLAIN[guide.kind];
        // The steps are off again before anyone could read that.
        toastUntil = now + (guide.kind === "Ride" || guide.kind === "Cross" ? 1600 : 300);
      }
      toast.classList.toggle("shown", now < toastUntil && playing);
      marker.classList.toggle("shown", guide !== undefined);
      if (mark && guide) {
        const x = Math.min(window.innerWidth - EDGE, Math.max(EDGE, mark.x));
        marker.style.transform = `translate(${x.toFixed(1)}px, ${Math.max(TOP, mark.y).toFixed(1)}px)`;
        marker.dataset.points = mark.x < x - 1 ? "left" : mark.x > x + 1 ? "right" : "down";
        marker.dataset.kind = guide.kind;
        markerText(MARKER[guide.kind]);
        if (guide.kind === "Run" || guide.kind === "Next" || guide.kind === "Flee") fuse.style.transform = `scaleX(${guide.left.toFixed(3)})`;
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
