// The score panel of the 3D caverns, as page elements over the picture.
import "@fontsource/saira-condensed/500.css";
import "@fontsource/saira-condensed/700.css";
import "./hud.css";
import type { Effect, Scene } from "../types";
import type { Hints } from "../render";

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
const lesson = (e: Effect, hints: Hints): string | undefined => {
  switch (e.kind) {
    case "CavernEntered": return `New move: press ${DOWN[hints]} to hop off the front of a catwalk`;
    case "GatesOpened": return "The gates are open, but not for long";
    case "ChargeTaken": return "Dynamite! Carry it to the rubble on the left";
    case "FuseLit": return "Fuse lit. Get clear!";
    default: return undefined;
  }
};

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
  const learned = new Set<Effect["kind"]>();
  let toastUntil = 0;
  let hints: Hints = "keys";

  return {
    react: (e: Effect, now: number): void => {
      const line = lesson(e, hints);
      if (line === undefined || learned.has(e.kind)) return;
      learned.add(e.kind);
      toast.textContent = line;
      toastUntil = now + (e.kind === "CavernEntered" ? 9000 : 4500);
    },
    update: (s: Scene, total: number, moment: "Playing" | "Dying" | "Completing" | "Victory", now: number, c: HudContext): void => {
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
      toast.classList.toggle("shown", now < toastUntil && moment === "Playing");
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
