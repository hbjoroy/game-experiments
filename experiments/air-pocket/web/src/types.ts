// Mirrors of the Rust core's View / Effect / Controls (crates/core/src/view.rs, model.rs).
// Keep in sync by hand; switch to `tsify` if these start to churn.

export type Dir = "Left" | "Right";
export type Drift = "Left" | "Still" | "Right";
export type Button = "Released" | "Held";
export type Theme = "Amber" | "Moss" | "Ember" | "Brass";
/** The place a cavern takes after, in its tune and its decoration. */
export type Culture = "Norwegian" | "Greek" | "Arabic" | "Balkan";
export type Look = "Rockling" | "Drillbot" | "Lampmoth";
export type Pose = "Stand" | "Walk" | "Air";

export type Controls = { readonly drift: Drift; readonly jump: Button; readonly hop: Button };

export type Point = { readonly x: number; readonly y: number };

/** Dynamite; `fuse` burns from 1 to 0. */
export type Charge =
  | ({ readonly kind: "Stowed" } & Point)
  | { readonly kind: "Carried" }
  | ({ readonly kind: "Lit"; readonly fuse: number } & Point);

/** What the horns of a cavern are doing; `done` runs from 0 to 1. */
export type Breath = { readonly kind: "Rest" } | { readonly kind: "Swell" | "Blow"; readonly done: number };

/** The bucket's left edge, the top of its floor, how far it moved this tick, and its route. */
export type Crane =
  | { readonly kind: "None" }
  | ({ readonly kind: "Running"; readonly dx: number; readonly min: number; readonly max: number } & Point);

export type Scene = {
  readonly level: number;
  readonly levelCount: number;
  readonly name: string;
  readonly theme: Theme;
  readonly culture: Culture;
  readonly space: { readonly kind: "Flat" } | { readonly kind: "Terraced"; readonly rise: number; readonly step: number };
  /** Distance into the screen of what is in each map row, in pixels. */
  readonly depths: readonly number[];
  /** Row-major tile codes: 0 empty, 1 floor, 2 wall, 3 belt ←, 4 belt →, 5 hazard, 6 rubble, 7 gate (shut),
   *  8..15 crumble stage, 16 gate (open), 17 horn, 18 molten metal. */
  readonly tiles: readonly number[];
  readonly items: readonly Point[];
  readonly exit: Point & { readonly lock: "Locked" | "Open" };
  /** `ground` is the top of the floor below: where the shadow falls. */
  readonly player: Point & { readonly depth: number; readonly ground: number; readonly facing: Dir; readonly pose: Pose };
  readonly guardians: readonly (Point & { readonly depth: number; readonly look: Look; readonly facing: Dir })[];
  readonly levers: readonly Point[];
  /** `left` runs from 1 to 0. */
  readonly latch: { readonly kind: "Shut" } | { readonly kind: "Open"; readonly left: number };
  readonly charges: readonly Charge[];
  readonly breath: Breath;
  readonly crane: Crane;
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
  | { readonly kind: "Hopped" }
  | { readonly kind: "HornsBlew" }
  | { readonly kind: "Blown" }
  | { readonly kind: "Landed" }
  | { readonly kind: "ItemCollected"; readonly left: number }
  | { readonly kind: "ExitOpened" }
  | { readonly kind: "GatesOpened" }
  | { readonly kind: "LatchTick"; readonly left: number }
  | { readonly kind: "GatesShut" }
  | { readonly kind: "ChargeTaken" }
  | { readonly kind: "FuseLit" }
  | { readonly kind: "Blast"; readonly at: Point }
  | { readonly kind: "Died" }
  | { readonly kind: "AirCounted"; readonly air: number }
  | { readonly kind: "CavernCleared" }
  | { readonly kind: "ExtraLife" }
  | { readonly kind: "GameOver" }
  | { readonly kind: "Victory" };

/** The cavern on screen, if there is one. */
export const sceneOf = (view: View): Scene | undefined => (view.kind === "Title" || view.kind === "GameOver" ? undefined : view);

export const assertNever = (value: never): never => {
  throw new Error(`Unhandled variant: ${JSON.stringify(value)}`);
};
