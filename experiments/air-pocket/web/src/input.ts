import type { Controls, Drift } from "./types";

// Keyboard and touch are inherently stateful: keep that state in one closure and
// report a pure `Controls` value whenever it changes.

const LEFT = new Set(["ArrowLeft", "KeyA", "KeyO"]);
const RIGHT = new Set(["ArrowRight", "KeyD", "KeyP"]);
const JUMP = new Set(["Space", "ArrowUp", "KeyW"]);
const CONFIRM = new Set(["Space", "Enter"]);

export type InputHandlers = {
  readonly onControls: (controls: Controls) => void;
  readonly onConfirm: () => void;
  readonly onMute: () => void;
  readonly onMusic: () => void;
  /** Any key or touch: lets the shell unlock audio inside a user gesture. */
  readonly onGesture: () => void;
  readonly onWarp: (level: number) => void;
};

type Pressed = { readonly left: boolean; readonly right: boolean; readonly jump: boolean };

const toControls = ({ left, right, jump }: Pressed): Controls => {
  const drift: Drift = left === right ? "Still" : left ? "Left" : "Right";
  return { drift, jump: jump ? "Held" : "Released" };
};

const same = (a: Controls, b: Controls): boolean => a.drift === b.drift && a.jump === b.jump;

export const attachInput = (target: Window, surface: HTMLElement, handlers: InputHandlers): void => {
  const keys = new Set<string>();
  const touches = new Map<number, keyof Pressed>();
  let last: Controls = { drift: "Still", jump: "Released" };

  const pressed = (): Pressed => {
    const zones = [...touches.values()];
    const any = (set: ReadonlySet<string>) => [...keys].some((k) => set.has(k));
    return {
      left: any(LEFT) || zones.includes("left"),
      right: any(RIGHT) || zones.includes("right"),
      jump: any(JUMP) || zones.includes("jump"),
    };
  };

  const publish = (): void => {
    const next = toControls(pressed());
    if (!same(next, last)) {
      last = next;
      handlers.onControls(next);
    }
  };

  target.addEventListener("keydown", (e) => {
    handlers.onGesture();
    if (e.repeat) return;
    if (CONFIRM.has(e.code)) handlers.onConfirm();
    if (e.code === "KeyM") handlers.onMute();
    if (e.code === "KeyN") handlers.onMusic();
    const digit = /^Digit([1-9])$/.exec(e.code)?.[1];
    if (digit !== undefined) handlers.onWarp(Number(digit) - 1);
    if ([LEFT, RIGHT, JUMP].some((s) => s.has(e.code))) e.preventDefault();
    keys.add(e.code);
    publish();
  });
  target.addEventListener("keyup", (e) => {
    keys.delete(e.code);
    publish();
  });
  target.addEventListener("blur", () => {
    keys.clear();
    touches.clear();
    publish();
  });

  // Touch: left third = left, right third = right, middle = jump. Any touch also confirms.
  const zone = (t: Touch): keyof Pressed => {
    const { left, width } = surface.getBoundingClientRect();
    const fx = (t.clientX - left) / width;
    return fx < 1 / 3 ? "left" : fx > 2 / 3 ? "right" : "jump";
  };
  const onTouch = (e: TouchEvent): void => {
    e.preventDefault();
    handlers.onGesture();
    touches.clear();
    [...e.touches].forEach((t) => touches.set(t.identifier, zone(t)));
    if (e.type === "touchstart") handlers.onConfirm();
    publish();
  };
  ["touchstart", "touchmove", "touchend", "touchcancel"].forEach((type) =>
    surface.addEventListener(type, onTouch as EventListener, { passive: false }),
  );
};
