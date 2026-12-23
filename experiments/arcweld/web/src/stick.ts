import type { Direction } from "./types";

// A thumb pad with no edge. The centre trails the thumb on a short leash, so however far the
// thumb wanders the next turn is always the same small flick away.
export type Stick = { readonly x: number; readonly y: number; readonly direction: Direction };

const dead = 8;
export const leash = 26;
// A new axis must clearly beat the current one. A thumb near the diagonal does not flicker.
const bias = 1.25;

export const grab = (x: number, y: number): Stick => ({ x, y, direction: "Stop" });

const sideways = (d: Direction) => d === "Left" || d === "Right";

export const pull = (s: Stick, x: number, y: number): Stick => {
  const dx = x - s.x,
    dy = y - s.y;
  const ax = Math.abs(dx),
    ay = Math.abs(dy);
  if (Math.max(ax, ay) < dead) return { ...s, direction: "Stop" };
  const across = s.direction === "Stop" ? ax > ay : sideways(s.direction) ? ay <= ax * bias : ax > ay * bias;
  const direction = across ? (dx < 0 ? "Left" : "Right") : dy < 0 ? "Up" : "Down";
  if (direction !== s.direction) {
    // Put the thumb straight on the new axis. Turning back then costs no more than turning on.
    return across
      ? { x: x - Math.sign(dx) * Math.min(ax, leash), y, direction }
      : { x, y: y - Math.sign(dy) * Math.min(ay, leash), direction };
  }
  const d = Math.hypot(dx, dy);
  const slack = Math.max(0, 1 - leash / d);
  return { x: s.x + dx * slack, y: s.y + dy * slack, direction };
};
