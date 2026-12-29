// Mirrors of the Rust core's View / Effect / Controls (crates/core/src/view.rs, model.rs).
// Keep in sync by hand; switch to `tsify` if these start to churn.

export type Dir = "Left" | "Right";
export type Drift = "Left" | "Still" | "Right";
export type Button = "Released" | "Held";
export type Theme = "Amber" | "Moss" | "Ember" | "Brass" | "Malachite" | "Brick";
/** The place a cavern takes after, in its tune and its decoration. */
export type Culture = "Norwegian" | "Greek" | "Arabic" | "Balkan" | "Russian" | "German";
export type Look = "Rockling" | "Drillbot" | "Lampmoth" | "Cart";
export type Pose = "Stand" | "Walk" | "Air";

export type Controls = { readonly drift: Drift; readonly jump: Button; readonly hop: Button };

export type Point = { readonly x: number; readonly y: number };

/** Dynamite; `fuse` burns from 1 to 0. */
export type Charge =
  | ({ readonly kind: "Stowed" } & Point)
  | { readonly kind: "Carried" }
  | ({ readonly kind: "Lit"; readonly fuse: number } & Point);

/** Powder barrels in the order in which they go off. While the cord burns, `gone` of them have, and the spark
 *  has come `spark` (0 to 1) of the way to the next. */
export type Powder =
  | { readonly kind: "None" }
  | { readonly kind: "Laid"; readonly plunger: Point; readonly kegs: readonly Point[]; readonly cord: Cord };
export type Cord = { readonly kind: "Whole" } | { readonly kind: "Burning"; readonly gone: number; readonly spark: number } | { readonly kind: "Burnt" };

/** What the horns of a cavern are doing; `done` runs from 0 to 1. */
export type Breath = { readonly kind: "Rest" } | { readonly kind: "Swell" | "Blow"; readonly done: number };

/** The bucket's left edge, the top of its floor, how far it moved this tick, and its route. */
export type Crane =
  | { readonly kind: "None" }
  | ({ readonly kind: "Running"; readonly dx: number; readonly min: number; readonly max: number } & Point);

/** Two rods side by side with steps on them, from `x` on. The left rod's lowest step is at `bottom`, less `raised`, and the
 *  others `stroke` apart above it; the right rod's are at `bottom`, less `stroke` - `raised`. `left`: where the left rod goes
 *  next, or is going. */
export type Engine =
  | { readonly kind: "None" }
  | {
      readonly kind: "Running"; readonly x: number; readonly top: number; readonly bottom: number; readonly wide: number;
      readonly stroke: number; readonly raised: number; readonly left: "Up" | "Down";
    };

/** A steam hammer: the left edge of its head, the floor it strikes, and how high above that the head is. */
export type Hammer = Point & { readonly lift: number; readonly blow: { readonly kind: "Down" | "Rise" | "Up" | "Warn" | "Fall"; readonly done: number } };

export type Scene = {
  readonly level: number;
  readonly levelCount: number;
  readonly name: string;
  readonly theme: Theme;
  readonly culture: Culture;
  /** A round cavern goes on at its left edge where it ends on the right. */
  readonly space: { readonly kind: "Flat" } | { readonly kind: "Terraced" | "Round" | "Tall"; readonly rise: number; readonly step: number };
  /** Columns in a row of `tiles`, and rows. */
  readonly cols: number;
  readonly rows: number;
  /** Distance into the screen of what is in each map row, in pixels. */
  readonly depths: readonly number[];
  /** Row-major tile codes: 0 empty, 1 floor, 2 wall, 3 belt ←, 4 belt →, 5 hazard, 6 rubble, 7 gate (shut),
   *  8..15 crumble stage, 16 gate (open), 17 horn, 18 molten metal, 19 ice, 20 hammer cylinder. */
  readonly tiles: readonly number[];
  readonly items: readonly Point[];
  readonly exit: Point & { readonly lock: "Locked" | "Open" };
  /** `ground` is the top of the floor below: where the shadow falls. `sway`: how much further down than `y` a moving step
   *  really holds the player, in part of a pixel. */
  readonly player: Point & { readonly sway: number; readonly depth: number; readonly ground: number; readonly facing: Dir; readonly pose: Pose };
  readonly guardians: readonly (Point & { readonly depth: number; readonly look: Look; readonly facing: Dir })[];
  readonly levers: readonly Point[];
  /** What the levers open for a while, or turn round. */
  readonly works: "Gates" | "Belts";
  /** `left` runs from 1 to 0. */
  readonly latch: { readonly kind: "Shut" } | { readonly kind: "Open"; readonly left: number };
  readonly charges: readonly Charge[];
  readonly powder: Powder;
  readonly breath: Breath;
  readonly crane: Crane;
  readonly engine: Engine;
  readonly hammers: readonly Hammer[];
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
  | { readonly kind: "BeltsTurned" }
  | { readonly kind: "BeltsBack" }
  | { readonly kind: "EngineMoved" }
  | { readonly kind: "HammerFell"; readonly at: Point }
  | { readonly kind: "ChargeTaken" }
  | { readonly kind: "FuseLit" }
  | { readonly kind: "CordLit" }
  | { readonly kind: "CordTick"; readonly beats: number }
  | { readonly kind: "CartRang" }
  | { readonly kind: "Blast"; readonly at: Point }
  | { readonly kind: "Died" }
  | { readonly kind: "AirCounted"; readonly air: number }
  | { readonly kind: "CavernCleared" }
  | { readonly kind: "ExtraLife" }
  | { readonly kind: "GameOver" }
  | { readonly kind: "Victory" };

/** The cavern on screen, if there is one. */
export const sceneOf = (view: View): Scene | undefined => (view.kind === "Title" || view.kind === "GameOver" ? undefined : view);

/** How far it is from `from` to `to` in pixels, going the shorter way round if the cavern is round. */
export const across = ({ space, cols }: Scene, from: number, to: number): number => {
  const width = cols * 8;
  return space.kind === "Round" ? ((((to - from + width / 2) % width) + width) % width) - width / 2 : to - from;
};

/** The pixel view shows 16 rows: how far down a taller cavern it has scrolled to have the player in it (pixels). */
export const scrollOf = ({ rows, player }: Scene): number => Math.min(rows * 8 - 128, Math.max(0, player.y + 8 - 64));

export const assertNever = (value: never): never => {
  throw new Error(`Unhandled variant: ${JSON.stringify(value)}`);
};
