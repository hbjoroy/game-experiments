// Keyboard, mouse, gamepad and touch (see touch.ts) → intents. Device state is inherently mutable; it stays in this
// closure and the rest of the client only sees pure reads and discrete actions.

import { createTouch } from "./touch";
import type { Pace, View } from "./types";

export type Action = "Jump" | "Interact" | "Drop" | "Journal" | "Start";

export type Stick = { readonly x: number; readonly y: number };

export type Input = {
  /** Movement relative to the camera: x = right, y = forward. */
  readonly move: () => Stick;
  readonly pace: () => Pace;
  /** Look delta since the last call, in radians. */
  readonly look: () => Stick;
  readonly zoom: () => number;
  readonly onAction: (handler: (action: Action) => void) => void;
  /** A number key picked option `index` (from 0) of the choices on screen. */
  readonly onChoose: (handler: (index: number) => void) => void;
  /** Lets the touch overlay show only the buttons that apply right now. */
  readonly context: (view: View) => void;
};

const KEY_ACTIONS: Readonly<Record<string, Action>> = {
  Space: "Jump",
  KeyE: "Interact",
  KeyF: "Interact",
  KeyX: "Drop",
  KeyJ: "Journal",
  Enter: "Start",
};

const PAD_ACTIONS: readonly (readonly [number, Action])[] = [
  [0, "Jump"],
  [2, "Interact"],
  [1, "Drop"],
  [3, "Journal"],
  [9, "Start"],
];

const MOUSE_SPEED = 0.0024;
const STICK_LOOK_SPEED = 2.6;
const DEADZONE = 0.18;

const dead = (v: number): number => (Math.abs(v) < DEADZONE ? 0 : (v - Math.sign(v) * DEADZONE) / (1 - DEADZONE));

export const createInput = (target: Window, canvas: HTMLElement): Input => {
  const held = new Set<string>();
  const handlers: Array<(action: Action) => void> = [];
  const fire = (action: Action): void => handlers.forEach((h) => h(action));
  const choosers: Array<(index: number) => void> = [];
  let walkToggle = false;
  let lookX = 0;
  let lookY = 0;
  let wheel = 0;
  let dragging = false;
  let lastPad = 0;
  let padPressed: readonly boolean[] = [];
  const touch = createTouch(fire);

  target.addEventListener("keydown", (e) => {
    held.add(e.code);
    if (e.code === "Space" || e.code.startsWith("Arrow")) e.preventDefault();
    if (e.repeat) return;
    if (e.code === "KeyC") walkToggle = !walkToggle;
    const action = KEY_ACTIONS[e.code];
    if (action) fire(action);
    const digit = /^(?:Digit|Numpad)([1-9])$/.exec(e.code)?.[1];
    if (digit) choosers.forEach((h) => h(Number(digit) - 1));
  });
  target.addEventListener("keyup", (e) => held.delete(e.code));
  target.addEventListener("blur", () => held.clear());

  canvas.addEventListener("click", () => {
    if (document.pointerLockElement !== canvas) void canvas.requestPointerLock?.();
  });
  canvas.addEventListener("mousedown", () => void (dragging = true));
  target.addEventListener("mouseup", () => void (dragging = false));
  target.addEventListener("mousemove", (e) => {
    if (document.pointerLockElement === canvas || dragging) {
      lookX += e.movementX * MOUSE_SPEED;
      lookY += e.movementY * MOUSE_SPEED;
    }
  });
  canvas.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      wheel += Math.sign(e.deltaY) * 0.12;
    },
    { passive: false },
  );

  const pad = (): Gamepad | null => navigator.getGamepads?.().find((g) => g !== null) ?? null;

  const pollPad = (): void => {
    const g = pad();
    const now = performance.now();
    const dt = Math.min(0.1, (now - lastPad) / 1000);
    lastPad = now;
    if (!g) return;
    lookX += dead(g.axes[2] ?? 0) * STICK_LOOK_SPEED * dt;
    lookY += dead(g.axes[3] ?? 0) * STICK_LOOK_SPEED * dt;
    const pressed = g.buttons.map((b) => b.pressed);
    PAD_ACTIONS.forEach(([i, action]) => {
      if (pressed[i] && !padPressed[i]) fire(action);
    });
    padPressed = pressed;
  };

  const axis = (neg: readonly string[], pos: readonly string[]): number =>
    Number(pos.some((k) => held.has(k))) - Number(neg.some((k) => held.has(k)));

  return {
    move: () => {
      const g = pad();
      if (touch.active()) {
        const t = touch.move();
        if (t.x !== 0 || t.y !== 0) return t;
      }
      const kx = axis(["KeyA", "ArrowLeft"], ["KeyD", "ArrowRight"]);
      const ky = axis(["KeyS", "ArrowDown"], ["KeyW", "ArrowUp"]);
      const x = kx !== 0 ? kx : dead(g?.axes[0] ?? 0);
      const y = ky !== 0 ? ky : -dead(g?.axes[1] ?? 0);
      const len = Math.hypot(x, y);
      return len > 1 ? { x: x / len, y: y / len } : { x, y };
    },
    pace: () => {
      const g = pad();
      const sprint = held.has("ShiftLeft") || held.has("ShiftRight") || (g?.buttons[7]?.value ?? 0) > 0.4 || (g?.buttons[5]?.pressed ?? false) || touch.sprint();
      return sprint ? "Sprint" : walkToggle ? "Walk" : "Run";
    },
    look: () => {
      pollPad();
      const t = touch.look();
      const out = { x: lookX + t.x, y: lookY + t.y };
      lookX = 0;
      lookY = 0;
      return out;
    },
    zoom: () => {
      const z = wheel + touch.zoom();
      wheel = 0;
      return z;
    },
    onAction: (handler) => void handlers.push(handler),
    onChoose: (handler) => void choosers.push(handler),
    context: touch.context,
  };
};
