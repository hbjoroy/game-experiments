// Mirrors of the Rust core enums as discriminated unions.
// Keep in sync with crates/core/src/model.rs (or generate with `tsify` when this grows).

export type Vec2 = readonly [number, number];

export type Round = {
  readonly player: Vec2;
  readonly steer: Vec2;
  readonly pickup: Vec2;
  readonly score: number;
  readonly timeLeft: number;
};

export type Phase =
  | { readonly kind: "Title" }
  | ({ readonly kind: "Playing" } & Round)
  | { readonly kind: "GameOver"; readonly score: number };

export type GameEvent =
  | { readonly kind: "Tick"; readonly dt: number }
  | { readonly kind: "Steer"; readonly x: number; readonly y: number }
  | { readonly kind: "Confirm" };

export type Effect =
  | { readonly kind: "RoundStarted" }
  | { readonly kind: "Collected"; readonly score: number }
  | { readonly kind: "RoundOver"; readonly score: number };

export const assertNever = (value: never): never => {
  throw new Error(`Unhandled variant: ${JSON.stringify(value)}`);
};
