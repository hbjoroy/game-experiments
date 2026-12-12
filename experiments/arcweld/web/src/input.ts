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

export const input = (
  send: (e: Command) => void,
  actions: {
    enter: () => void;
    escape: () => void;
    mute: () => void;
    fullscreen: () => void;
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
      case "Escape":
      case "KeyP":
        e.preventDefault();
        actions.escape();
        break;
      case "KeyM":
        actions.mute();
        break;
      case "KeyF":
        actions.fullscreen();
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
  let originX = 0,
    originY = 0;
  let prev: Direction = "Stop";
  const drag = (ev: PointerEvent) => {
    if (pointer !== ev.pointerId) return;
    const dx = ev.clientX - originX,
      dy = ev.clientY - originY;
    const d = Math.hypot(dx, dy);
    const dir =
      d < 9 ? "Stop" : Math.abs(dx) > Math.abs(dy) ? (dx < 0 ? "Left" : "Right") : dy < 0 ? "Up" : "Down";
    if (dir !== prev) {
      steer(dir);
      prev = dir;
    }
    const scale = Math.min(1, (pad.offsetWidth * 0.26) / (d || 1));
    if (nub) nub.style.translate = dx * scale + "px " + dy * scale + "px";
    if (ev.currentTarget === stage && d > 42) {
      originX = ev.clientX - (dx / d) * 42;
      originY = ev.clientY - (dy / d) * 42;
    }
  };
  const reset = () => {
    pointer = undefined;
    prev = "Stop";
    held.clear();
    if (nub) nub.style.translate = "";
  };
  for (const target of [stage, pad]) {
    target.addEventListener("pointerdown", (ev) => {
      if (pointer !== undefined) return;
      actions.wake();
      target.setPointerCapture(ev.pointerId);
      pointer = ev.pointerId;
      const rect = pad.getBoundingClientRect();
      originX = target === pad ? rect.x + rect.width / 2 : ev.clientX;
      originY = target === pad ? rect.y + rect.height / 2 : ev.clientY;
      drag(ev);
    });
    target.addEventListener("pointermove", drag);
    target.addEventListener("lostpointercapture", (ev) => {
      if (ev.pointerId === pointer) {
        reset();
        steer("Stop");
      }
    });
  }
  return reset;
};
