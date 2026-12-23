// Touch controls for phones and tablets in landscape, laid out the way most mobile 3D games do:
//
//   left half   a floating joystick that appears under the thumb. Its deflection is analogue
//               (a little = stroll, full = jog); pushing the thumb out past the ring free-runs
//               (Shift on a keyboard), and the ring lights up to say so.
//   right half  drag to look around, pinch to zoom.
//   right edge  Jump, a free-run toggle (stays on until the stick is let go, like a sprint
//               latch), and buttons that only appear when they mean something: Talk/Continue
//               near a person, Let go while climbing. Journal sits under the minimap.
//
// Touch state is device state, so it is mutable and stays in this closure (imperative shell).

import type { Action, Stick } from "./input";
import type { View } from "./types";

export type TouchControls = {
  /** Whether the player is using touch at the moment (the overlay is showing). */
  readonly active: () => boolean;
  readonly move: () => Stick;
  readonly sprint: () => boolean;
  /** Look delta in radians since the last call. */
  readonly look: () => Stick;
  readonly zoom: () => number;
  /** Shows the buttons that apply to what is happening in the game. */
  readonly context: (view: View) => void;
};

/** Joystick ring radius in CSS pixels; past RIM × radius the stick free-runs. */
const RADIUS = 56;
const RIM = 1.25;
const LOOK_SPEED = 0.006;
const PINCH_SPEED = 0.004;

type Drag = { readonly id: number; readonly x0: number; readonly y0: number; readonly x: number; readonly y: number };

const button = (parent: HTMLElement, cls: string, label: string): HTMLButtonElement => {
  const b = document.createElement("button");
  b.className = `tbtn ${cls}`;
  b.textContent = label;
  b.type = "button";
  parent.appendChild(b);
  return b;
};

export const createTouch = (fire: (action: Action) => void): TouchControls => {
  const layer = document.createElement("div");
  layer.className = "touch-layer hidden";
  document.body.appendChild(layer);
  const base = document.createElement("div");
  base.className = "stick-base hidden";
  const knob = document.createElement("div");
  knob.className = "stick-knob";
  base.appendChild(knob);
  layer.appendChild(base);
  const jump = button(layer, "jump", "Jump");
  const run = button(layer, "run", "Free-run");
  const interact = button(layer, "interact hidden", "Talk");
  const drop = button(layer, "drop hidden", "Let go");
  const journal = button(layer, "book", "Journal");
  const rotate = document.createElement("div");
  rotate.className = "rotate";
  rotate.textContent = "Turn your phone sideways";
  layer.appendChild(rotate);

  let active = false;
  let stick: Drag | null = null;
  let looks: readonly Drag[] = [];
  let lookX = 0;
  let lookY = 0;
  let zoom = 0;
  let latched = false;
  let fullscreenTried = false;

  const show = (on: boolean): void => {
    active = on;
    layer.classList.toggle("hidden", !on);
    document.body.classList.toggle("touch", on);
  };

  // Phones and tablets start in touch mode; a mouse used on the overlay switches it off again.
  if (window.matchMedia("(pointer: coarse)").matches) show(true);
  window.addEventListener("touchstart", () => active || show(true), { passive: true });

  const goFullscreen = (): void => {
    if (fullscreenTried) return;
    fullscreenTried = true;
    // Android Chrome: fullscreen hides the address bar and allows locking to landscape.
    // iPhone Safari has neither; the rotate hint covers it there.
    const doc = document.documentElement;
    void doc
      .requestFullscreen?.({ navigationUI: "hide" })
      .then(() => (screen.orientation as ScreenOrientation & { lock?: (o: string) => Promise<void> }).lock?.("landscape"))
      .catch(() => undefined);
  };

  const offset = (d: Drag): Stick => {
    const dx = d.x - d.x0;
    const dy = d.y - d.y0;
    const len = Math.hypot(dx, dy);
    const k = len > RADIUS ? RADIUS / len : 1;
    return { x: dx * k, y: dy * k };
  };
  const beyondRim = (d: Drag): boolean => Math.hypot(d.x - d.x0, d.y - d.y0) > RADIUS * RIM;

  const drawStick = (): void => {
    if (!stick) {
      base.classList.add("hidden");
      return;
    }
    const o = offset(stick);
    base.classList.remove("hidden");
    base.style.transform = `translate(${stick.x0 - RADIUS}px, ${stick.y0 - RADIUS}px)`;
    knob.style.transform = `translate(${o.x}px, ${o.y}px)`;
    base.classList.toggle("sprinting", beyondRim(stick) || latched);
  };

  const pinchDistance = (ds: readonly Drag[]): number => {
    const [a, b] = ds;
    return a && b ? Math.hypot(a.x - b.x, a.y - b.y) : 0;
  };

  layer.addEventListener("pointerdown", (e) => {
    if (e.pointerType === "mouse") {
      show(false);
      return;
    }
    if (e.target !== layer) return;
    e.preventDefault();
    goFullscreen();
    fire("Start");
    const d: Drag = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY };
    layer.setPointerCapture(e.pointerId);
    if (e.clientX < window.innerWidth / 2 && !stick) stick = d;
    else looks = [...looks, d].slice(-2);
    drawStick();
  });

  layer.addEventListener("pointermove", (e) => {
    if (stick?.id === e.pointerId) {
      stick = { ...stick, x: e.clientX, y: e.clientY };
      drawStick();
      return;
    }
    const i = looks.findIndex((d) => d.id === e.pointerId);
    const prev = looks[i];
    if (!prev) return;
    const next = looks.map((d, j) => (j === i ? { ...d, x: e.clientX, y: e.clientY } : d));
    if (looks.length === 2) {
      zoom -= (pinchDistance(next) - pinchDistance(looks)) * PINCH_SPEED;
    } else {
      lookX += (e.clientX - prev.x) * LOOK_SPEED;
      lookY += (e.clientY - prev.y) * LOOK_SPEED;
    }
    looks = next;
  });

  const release = (e: PointerEvent): void => {
    if (stick?.id === e.pointerId) {
      stick = null;
      latched = false;
      run.classList.remove("on");
      drawStick();
    }
    looks = looks.filter((d) => d.id !== e.pointerId);
  };
  layer.addEventListener("pointerup", release);
  layer.addEventListener("pointercancel", release);

  const tap = (b: HTMLButtonElement, then: () => void): void =>
    b.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      e.stopPropagation();
      goFullscreen();
      then();
    });
  tap(jump, () => fire("Jump"));
  tap(interact, () => fire("Interact"));
  tap(drop, () => fire("Drop"));
  tap(journal, () => fire("Journal"));
  tap(run, () => {
    latched = !latched;
    run.classList.toggle("on", latched);
    drawStick();
  });

  return {
    active: () => active,
    move: () => {
      if (!stick) return { x: 0, y: 0 };
      const o = offset(stick);
      return { x: o.x / RADIUS, y: -o.y / RADIUS };
    },
    sprint: () => stick !== null && (latched || beyondRim(stick)),
    look: () => {
      const out = { x: lookX, y: lookY };
      lookX = 0;
      lookY = 0;
      return out;
    },
    zoom: () => {
      const z = zoom;
      zoom = 0;
      return z;
    },
    context: (view) => {
      if (!active) return;
      const { phase, prompt } = view;
      const exploring = phase.kind === "Exploring";
      [jump, run, journal].forEach((b) => b.classList.toggle("hidden", !exploring));
      // Choices are tapped on the menu itself.
      interact.classList.toggle("hidden", prompt.kind === "Nothing" || prompt.kind === "Choose");
      interact.textContent = prompt.kind === "Continue" ? "Next" : prompt.kind === "Use" ? "Use" : prompt.kind === "GetUp" ? "Get up" : "Talk";
      drop.classList.toggle("hidden", !(exploring && phase.player.motion.kind === "Climbing"));
    },
  };
};
