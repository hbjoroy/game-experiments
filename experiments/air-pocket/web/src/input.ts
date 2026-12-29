import { connectedPads, mergePads, NO_PAD, readPad, type PadPressed } from "./gamepad";
import type { Controls, Drift } from "./types";

// Keyboard, pointers and controllers are inherently stateful: keep that state in one closure and
// report a pure `Controls` value whenever it changes.

const LEFT = new Set(["ArrowLeft", "KeyA", "KeyO"]);
const RIGHT = new Set(["ArrowRight", "KeyD", "KeyP"]);
const JUMP = new Set(["Space", "ArrowUp", "KeyW"]);
const HOP = new Set(["ArrowDown", "KeyS"]);
const CONFIRM = new Set(["Space", "Enter"]);

/** Where a finger (or the mouse, in touch mode) is: the whole screen is the controller. */
export type Zone = "left" | "right" | "jump" | "hop";
/** Settings buttons, marked with `data-toggle` in the page. */
export type Toggle = "touch" | "fullscreen" | "mute" | "music";
const TOGGLES: readonly Toggle[] = ["touch", "fullscreen", "mute", "music"];

export type InputHandlers = {
  readonly onControls: (controls: Controls) => void;
  readonly onConfirm: () => void;
  /** A settings button or its key (T, F, M, N). */
  readonly onToggle: (toggle: Toggle) => void;
  /** Any key, tap or click: lets the shell unlock audio inside a user gesture. */
  readonly onGesture: () => void;
  readonly onWarp: (level: number) => void;
  /** A finger or pen touched the screen: the shell switches to the touch layout. */
  readonly onTouchUsed: () => void;
  /** Whether the on-screen controls are on, so the mouse can press them too. */
  readonly touchMode: () => boolean;
  /** Zones currently held, for button highlights. */
  readonly onZones: (zones: ReadonlySet<Zone>) => void;
};

type Pressed = { readonly left: boolean; readonly right: boolean; readonly jump: boolean; readonly hop: boolean };

const toControls = ({ left, right, jump, hop }: Pressed): Controls => {
  const drift: Drift = left === right ? "Still" : left ? "Left" : "Right";
  return { drift, jump: jump ? "Held" : "Released", hop: hop ? "Held" : "Released" };
};

const same = (a: Controls, b: Controls): boolean => a.drift === b.drift && a.jump === b.jump && a.hop === b.hop;

/** Where one zone ends and the next begins: left|right and right|jump across, jump|hop down.
 *  Without a hop button `jumpHop` is infinite. */
export type Splits = { readonly leftRight: number; readonly rightJump: number; readonly jumpHop: number };

/** Pure: the screen is cut into vertical strips at `splits`, so every touch counts, not just ones on
 *  the buttons. One thumb holds a direction while the other jumps: a sideways jump. */
export const zoneAt = (x: number, y: number, { leftRight, rightJump, jumpHop }: Splits): Zone =>
  x < leftRight ? "left" : x < rightJump ? "right" : y < jumpHop ? "jump" : "hop";

const toggleOf = (target: EventTarget | null): Toggle | undefined => {
  const value = target instanceof Element ? target.closest<HTMLElement>("[data-toggle]")?.dataset.toggle : undefined;
  return TOGGLES.find((t) => t === value);
};

const KEY_TOGGLES: Readonly<Record<string, Toggle>> = { KeyT: "touch", KeyF: "fullscreen", KeyM: "mute", KeyN: "music" };

/** `splits()` gives the current strip boundaries in CSS pixels (they follow the on-screen buttons).
 *  Returns `pollPads`, which the shell calls once per frame: controllers have no button events. */
export const attachInput = (
  target: Window,
  handlers: InputHandlers,
  splits: () => Splits,
): { readonly pollPads: () => boolean } => {
  const keys = new Set<string>();
  // Pointer id → zone, for every finger (or the held mouse button) currently steering.
  const pointers = new Map<number, Zone>();
  let pad: PadPressed = NO_PAD;
  let last: Controls = { drift: "Still", jump: "Released", hop: "Released" };

  const pressed = (): Pressed => {
    const any = (set: ReadonlySet<string>) => [...keys].some((k) => set.has(k));
    const zones = new Set(pointers.values());
    return {
      left: any(LEFT) || zones.has("left") || pad.left,
      right: any(RIGHT) || zones.has("right") || pad.right,
      jump: any(JUMP) || zones.has("jump") || pad.jump,
      hop: any(HOP) || zones.has("hop") || pad.hop,
    };
  };

  const publish = (): void => {
    handlers.onZones(new Set(pointers.values()));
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
    const toggle = KEY_TOGGLES[e.code];
    if (toggle !== undefined) handlers.onToggle(toggle);
    const digit = /^Digit([1-9])$/.exec(e.code)?.[1];
    if (digit !== undefined) handlers.onWarp(Number(digit) - 1);
    if ([LEFT, RIGHT, JUMP, HOP].some((s) => s.has(e.code))) e.preventDefault();
    keys.add(e.code);
    publish();
  });
  target.addEventListener("keyup", (e) => {
    keys.delete(e.code);
    publish();
  });
  target.addEventListener("blur", () => {
    keys.clear();
    pointers.clear();
    publish();
  });

  // Pointer events cover touch, pen and mouse alike, with one id per finger (multi-touch).
  // Fingers always steer; the mouse steers only while the on-screen controls are on.
  target.addEventListener("pointerdown", (e) => {
    handlers.onGesture();
    const toggle = toggleOf(e.target);
    if (toggle !== undefined) {
      e.preventDefault();
      handlers.onToggle(toggle);
      return;
    }
    if (e.pointerType !== "mouse") handlers.onTouchUsed();
    if (e.pointerType === "mouse" && (!handlers.touchMode() || e.button !== 0)) return;
    e.preventDefault();
    handlers.onConfirm();
    pointers.set(e.pointerId, zoneAt(e.clientX, e.clientY, splits()));
    publish();
  });
  target.addEventListener("pointermove", (e) => {
    if (!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId, zoneAt(e.clientX, e.clientY, splits()));
    publish();
  });
  const release = (e: PointerEvent): void => {
    if (pointers.delete(e.pointerId)) publish();
  };
  ["pointerup", "pointercancel"].forEach((type) => target.addEventListener(type, release as EventListener));

  /** Reads every controller; returns whether any is connected (for on-screen hints). */
  const pollPads = (): boolean => {
    const pads = connectedPads(target.navigator);
    const next = mergePads(pads.map(readPad));
    const changed = next.left !== pad.left || next.right !== pad.right || next.jump !== pad.jump || next.hop !== pad.hop;
    const confirmPressed = next.confirm && !pad.confirm;
    pad = next;
    if (confirmPressed) {
      handlers.onGesture();
      handlers.onConfirm();
    }
    if (changed) publish();
    return pads.length > 0;
  };

  // iOS: stop long-press callouts, double-tap zoom and the emulated mouse events after a tap.
  target.addEventListener("touchstart", (e) => e.preventDefault(), { passive: false });
  return { pollPads };
};
