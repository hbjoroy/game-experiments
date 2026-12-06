import type { GameEvent } from "./types";

// The keyboard is inherently stateful; keep that state in one closure and expose pure reads.
export type Input = {
  readonly steer: () => GameEvent;
  readonly onConfirm: (handler: () => void) => void;
};

const axis = (held: ReadonlySet<string>, neg: readonly string[], pos: readonly string[]): number =>
  Number(pos.some((k) => held.has(k))) - Number(neg.some((k) => held.has(k)));

export const createInput = (target: Window): Input => {
  const held = new Set<string>();
  const confirmHandlers: Array<() => void> = [];

  target.addEventListener("keydown", (e) => {
    held.add(e.code);
    if ((e.code === "Space" || e.code === "Enter") && !e.repeat) confirmHandlers.forEach((h) => h());
  });
  target.addEventListener("keyup", (e) => held.delete(e.code));
  target.addEventListener("blur", () => held.clear());

  return {
    steer: () => ({
      kind: "Steer",
      x: axis(held, ["KeyA", "ArrowLeft"], ["KeyD", "ArrowRight"]),
      y: axis(held, ["KeyS", "ArrowDown"], ["KeyW", "ArrowUp"]),
    }),
    onConfirm: (handler) => void confirmHandlers.push(handler),
  };
};
