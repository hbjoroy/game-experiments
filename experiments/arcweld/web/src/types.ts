export type Direction = "Up" | "Down" | "Left" | "Right" | "Stop";
export type Command =
  { kind: "Steer"; direction: Direction } | { kind: "Confirm" | "Arm" | "Pulse" | "Pause" | "Title" };
export type Effect =
  | { kind: "Launch" | "Damage" | "MineHit" | "Pulse" | "Clear" | "Win" | "Lose" }
  | { kind: "Weld"; points: number; cores: number; trapped: number };
export type Phase = "Title" | "Playing" | "Paused" | "Won" | "Lost" | "Clear";
export type View = {
  readonly phase: Phase;
  readonly level: number;
  readonly goal: number;
  readonly lives: number;
  readonly score: number;
  readonly player: number;
  readonly anchor: number;
  readonly welder: "Locked" | "Armed";
  readonly mine:
    | { readonly kind: "Idle" }
    | { readonly kind: "Countdown"; readonly ticks: number }
    | { readonly kind: "Hunting"; readonly cell: number; readonly from: number; readonly delay: number };
  readonly facing: Direction;
  readonly delay: number;
  readonly trail: readonly number[];
  readonly percent: number;
  readonly storms: readonly { readonly pos: readonly [number, number] }[];
  readonly cores: readonly number[];
  readonly stun: number;
  readonly pulse: number;
  readonly charge: number;
};
export const byId = (id: string) => {
  const node = document.getElementById(id);
  if (!node) throw Error("Missing #" + id);
  return node;
};
export const text = (id: string, value: string) => {
  const node = byId(id);
  if (node.textContent !== value) node.textContent = value;
};
