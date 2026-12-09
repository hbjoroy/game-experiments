import type { Controls, Drift } from "./types";

// Keyboard and touch are inherently stateful: keep that state in one closure and
// report a pure `Controls` value whenever it changes.

const LEFT = new Set(["ArrowLeft", "KeyA", "KeyO"]);
const RIGHT = new Set(["ArrowRight", "KeyD", "KeyP"]);
const JUMP = new Set(["Space", "ArrowUp", "KeyW"]);
const CONFIRM = new Set(["Space", "Enter"]);

/** Where a finger is: the whole screen is the controller (see `zoneAt`). */
export type Zone = "left" | "right" | "jump";
/** On-screen toggles, marked with `data-toggle` in the page. */
type Toggle = "mute" | "music";

export type InputHandlers = {
  readonly onControls: (controls: Controls) => void;
  readonly onConfirm: () => void;
  readonly onMute: () => void;
  readonly onMusic: () => void;
  /** Any key or touch: lets the shell unlock audio inside a user gesture. */
  readonly onGesture: () => void;
  readonly onWarp: (level: number) => void;
  /** The first touch: the shell switches to the touch layout. */
  readonly onTouchUsed: () => void;
  /** Zones currently held by fingers, for button highlights. */
  readonly onZones: (zones: ReadonlySet<Zone>) => void;
};

type Pressed = { readonly left: boolean; readonly right: boolean; readonly jump: boolean };

const toControls = ({ left, right, jump }: Pressed): Controls => {
  const drift: Drift = left === right ? "Still" : left ? "Left" : "Right";
  return { drift, jump: jump ? "Held" : "Released" };
};

const same = (a: Controls, b: Controls): boolean => a.drift === b.drift && a.jump === b.jump;

/** Pure: the screen is cut into three vertical strips at `splits` (left|right, right|jump), so
 *  every touch counts, not just ones on the buttons. One thumb holds a direction while the
 *  other jumps: a sideways jump. */
export const zoneAt = (x: number, [leftRight, rightJump]: readonly [number, number]): Zone =>
  x < leftRight ? "left" : x < rightJump ? "right" : "jump";

const toggleOf = (target: EventTarget | null): Toggle | undefined => {
  const value = target instanceof Element ? target.closest<HTMLElement>("[data-toggle]")?.dataset.toggle : undefined;
  return value === "mute" || value === "music" ? value : undefined;
};

/** `splits()` gives the current strip boundaries in CSS pixels (they follow the on-screen buttons). */
export const attachInput = (
  target: Window,
  handlers: InputHandlers,
  splits: () => readonly [number, number],
): void => {
  const keys = new Set<string>();
  let zones: ReadonlySet<Zone> = new Set();
  let last: Controls = { drift: "Still", jump: "Released" };

  const pressed = (): Pressed => {
    const any = (set: ReadonlySet<string>) => [...keys].some((k) => set.has(k));
    return {
      left: any(LEFT) || zones.has("left"),
      right: any(RIGHT) || zones.has("right"),
      jump: any(JUMP) || zones.has("jump"),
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

  const setZones = (next: ReadonlySet<Zone>): void => {
    zones = next;
    handlers.onZones(zones);
    publish();
  };
  target.addEventListener("blur", () => {
    keys.clear();
    setZones(new Set());
  });

  // Touch anywhere on the page. Fingers on the sound/music toggles don't steer.
  const onTouch = (e: TouchEvent): void => {
    e.preventDefault();
    handlers.onGesture();
    if (e.type === "touchstart") {
      handlers.onTouchUsed();
      const changed = [...e.changedTouches];
      changed.map((t) => toggleOf(t.target)).forEach((toggle) => {
        if (toggle === "mute") handlers.onMute();
        if (toggle === "music") handlers.onMusic();
      });
      if (changed.some((t) => toggleOf(t.target) === undefined)) handlers.onConfirm();
    }
    const at = splits();
    setZones(new Set([...e.touches].filter((t) => toggleOf(t.target) === undefined).map((t) => zoneAt(t.clientX, at))));
  };
  ["touchstart", "touchmove", "touchend", "touchcancel"].forEach((type) =>
    target.addEventListener(type, onTouch as EventListener, { passive: false }),
  );
};
