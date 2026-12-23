import type { Buzz } from "./haptics";
import type { Source } from "./fullscreen";
import { grab, leash, pull, type Stick } from "./stick";
import { byId, type Command, type Direction } from "./types";

const keys: Readonly<Record<string, Direction>> = {
  KeyW: "Up",
  KeyS: "Down",
  KeyA: "Left",
  KeyD: "Right",
  ArrowUp: "Up",
  ArrowDown: "Down",
  ArrowLeft: "Left",
  ArrowRight: "Right",
};

const gamepadDirection = (pad: Gamepad): Direction => {
  if (pad.buttons[12]?.pressed) return "Up";
  if (pad.buttons[13]?.pressed) return "Down";
  if (pad.buttons[14]?.pressed) return "Left";
  if (pad.buttons[15]?.pressed) return "Right";
  const x = pad.axes[0] ?? 0,
    y = pad.axes[1] ?? 0;
  if (Math.max(Math.abs(x), Math.abs(y)) < 0.42) return "Stop";
  if (Math.abs(x) > Math.abs(y)) return x < 0 ? "Left" : "Right";
  return y < 0 ? "Up" : "Down";
};

export const controller = () => {
  try {
    return navigator
      .getGamepads?.()
      .find(
        (p) => p?.connected && (p.mapping === "standard" || (/xbox/i.test(p.id) && p.buttons.length >= 16)),
      );
  } catch {
    // Embedded browsers can block the Gamepad API. Keyboard and touch still work.
    return undefined;
  }
};

export const input = (
  send: (e: Command) => void,
  buzz: Buzz,
  actions: {
    enter: () => void;
    camera: () => void;
    pulse: () => void;
    secondary: () => void;
    pause: () => void;
    controller: (value: boolean) => void;
    escape: () => void;
    mute: () => void;
    fullscreen: (from: Source) => void;
    wake: () => void;
  },
) => {
  const held = new Set<string>();
  const steer = (direction: Direction) => send({ kind: "Steer", direction });
  const sync = () => steer(keys[[...held].at(-1) ?? ""] ?? "Stop");
  window.addEventListener("keydown", (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    if (
      (e.code === "Space" || e.code === "Enter") &&
      e.target instanceof HTMLButtonElement &&
      e.target.matches(":focus-visible")
    )
      return;
    if (keys[e.code]) {
      e.preventDefault();
      if (!e.repeat) {
        held.add(e.code);
        sync();
      }
      return;
    }
    if (e.repeat) return;
    switch (e.code) {
      case "Enter":
      case "Space":
        e.preventDefault();
        actions.enter();
        break;
      case "KeyX":
        actions.pulse();
        break;
      case "Escape":
      case "KeyP":
        e.preventDefault();
        actions.escape();
        break;
      case "KeyM":
        actions.mute();
        break;
      case "KeyC":
        actions.camera();
        break;
      case "KeyF":
        actions.fullscreen("Press");
        break;
    }
  });
  window.addEventListener("keyup", (e) => {
    if (held.delete(e.code)) sync();
  });

  const pad = byId("stick");
  const nub = pad.querySelector("i");
  const stage = byId("stage");
  let pointer: number | undefined;
  let thumb: Stick = grab(0, 0);
  let stick: Direction = "Stop";
  let home = { x: 0, y: 0, r: 0 };
  // The ring follows the thumb, so the lit arrow is always visible around it.
  const show = (x: number, y: number) => {
    const reach = (home.r * 0.5) / leash;
    const margin = home.r * 0.55;
    const cx = Math.min(innerWidth - margin, Math.max(margin, thumb.x));
    const cy = Math.min(innerHeight - margin, Math.max(margin, thumb.y));
    pad.style.translate = `${cx - home.x}px ${cy - home.y}px`;
    pad.dataset.direction = thumb.direction;
    if (nub) nub.style.translate = `${(x - thumb.x) * reach}px ${(y - thumb.y) * reach}px`;
  };
  const drag = (ev: PointerEvent) => {
    if (pointer !== ev.pointerId) return;
    const { direction } = thumb;
    // Coalesced samples keep a fast flick from skipping over a turn on slow frames.
    const samples = ev.getCoalescedEvents?.() ?? [];
    thumb = [...samples, ev].reduce((s, p) => pull(s, p.clientX, p.clientY), thumb);
    if (thumb.direction !== direction) {
      steer(thumb.direction);
      if (thumb.direction !== "Stop") buzz("Turn");
    }
    show(ev.clientX, ev.clientY);
  };
  const release = () => {
    pointer = undefined;
    thumb = grab(0, 0);
    pad.classList.remove("held");
    pad.dataset.direction = "Stop";
    pad.style.translate = "";
    if (nub) nub.style.translate = "";
  };
  // A hit or a new screen must not drop a thumb that is still down. It steers again as soon
  // as the robot can move.
  let resume = false;
  const reset = () => {
    stick = "Stop";
    resume = true;
  };
  const drop = () => {
    reset();
    held.clear();
    release();
  };
  for (const target of [stage, pad]) {
    target.addEventListener("pointerdown", (ev) => {
      if (pointer !== undefined) return;
      actions.wake();
      target.setPointerCapture(ev.pointerId);
      pointer = ev.pointerId;
      const rect = pad.getBoundingClientRect();
      home = { x: rect.x + rect.width / 2, y: rect.y + rect.height / 2, r: rect.width / 2 };
      // Tapping an arrow on the resting pad steers at once. Anywhere else the pad comes to you.
      const onArrow = target === pad && Math.hypot(ev.clientX - home.x, ev.clientY - home.y) > home.r * 0.3;
      thumb = onArrow ? grab(home.x, home.y) : grab(ev.clientX, ev.clientY);
      pad.classList.add("held");
      drag(ev);
    });
    target.addEventListener("pointermove", drag);
    target.addEventListener("lostpointercapture", (ev) => {
      if (ev.pointerId === pointer) {
        release();
        sync();
      }
    });
  }
  // Safari can turn a resting thumb into a text selection or a magnifier and cancel the touch.
  // Leave pinch and pan alone while the page is already zoomed.
  for (const target of [stage, pad, byId("weld"), byId("pulse")]) {
    target.addEventListener(
      "touchstart",
      (ev) => {
        if (!document.body.classList.contains("zoomed")) ev.preventDefault();
      },
      { passive: false },
    );
  }
  // Edge exposes console controllers through the standard Gamepad mapping.
  // Keep button edges across scene changes so a held A cannot arm the next cut.
  let connected = false;
  let buttons = 0;
  const poll = (canSteer: boolean) => {
    if (canSteer && resume) {
      resume = false;
      if (pointer !== undefined) steer(thumb.direction);
      else if (held.size > 0) sync();
    }
    const pad = controller();
    if (connected !== Boolean(pad)) {
      connected = Boolean(pad);
      actions.controller(connected);
      if (!connected) {
        buttons = 0;
        actions.pause();
      }
    }
    if (!pad) return;
    const now = pad.buttons.reduce((mask, b, i) => (b.pressed ? mask | (1 << i) : mask), 0);
    const edge = now & ~buttons;
    buttons = now;
    const tapped = (index: number) => (edge & (1 << index)) !== 0;
    if (tapped(9) || tapped(1)) {
      actions.escape();
      return;
    }
    if (tapped(0)) actions.enter();
    else if (tapped(3)) actions.secondary();
    if (tapped(2)) actions.pulse();
    if (tapped(5)) actions.camera();
    if (tapped(8)) actions.fullscreen("Controller");
    if (!canSteer) return;
    const direction = gamepadDirection(pad);
    if (direction !== stick) {
      stick = direction;
      steer(stick);
    }
  };
  return { reset, drop, poll };
};
