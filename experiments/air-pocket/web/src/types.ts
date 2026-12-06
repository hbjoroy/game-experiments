// Mirrors of the Rust core's View / Effect / Controls (crates/core/src/view.rs, model.rs).
// Keep in sync by hand; switch to `tsify` if these start to churn.

export type Dir = "Left" | "Right";
export type Drift = "Left" | "Still" | "Right";
export type Button = "Released" | "Held";
export type Theme = "Amber" | "Moss" | "Ember";
export type Look = "Rockling" | "Drillbot" | "Lampmoth";
export type Pose = "Stand" | "Walk" | "Air";

export type Controls = { readonly drift: Drift; readonly jump: Button };

export type Point = { readonly x: number; readonly y: number };

export type Scene = {
  readonly level: number;
  readonly levelCount: number;
  readonly name: string;
  readonly theme: Theme;
  /** Row-major tile codes: 0 empty, 1 floor, 2 wall, 3 belt ←, 4 belt →, 5 hazard, 8..15 crumble stage. */
  readonly tiles: readonly number[];
  readonly items: readonly Point[];
  readonly exit: Point & { readonly lock: "Locked" | "Open" };
  readonly player: Point & { readonly facing: Dir; readonly pose: Pose };
  readonly guardians: readonly (Point & { readonly look: Look; readonly facing: Dir })[];
  readonly air: number;
  readonly airMax: number;
  readonly score: number;
  readonly lives: number;
  readonly tick: number;
};

export type View =
  | { readonly kind: "Title"; readonly levels: readonly string[] }
  | ({ readonly kind: "Playing" } & Scene)
  | ({ readonly kind: "Dying" } & Scene)
  | ({ readonly kind: "Completing" } & Scene)
  | ({ readonly kind: "Victory" } & Scene)
  | { readonly kind: "GameOver"; readonly score: number };

export type Effect =
  | { readonly kind: "CavernEntered"; readonly level: number }
  | { readonly kind: "Jumped" }
  | { readonly kind: "JumpStep"; readonly frame: number }
  | { readonly kind: "FallStep"; readonly drop: number }
  | { readonly kind: "Landed" }
  | { readonly kind: "ItemCollected"; readonly left: number }
  | { readonly kind: "ExitOpened" }
  | { readonly kind: "Died" }
  | { readonly kind: "AirCounted"; readonly air: number }
  | { readonly kind: "CavernCleared" }
  | { readonly kind: "ExtraLife" }
  | { readonly kind: "GameOver" }
  | { readonly kind: "Victory" };

export const assertNever = (value: never): never => {
  throw new Error(`Unhandled variant: ${JSON.stringify(value)}`);
};
