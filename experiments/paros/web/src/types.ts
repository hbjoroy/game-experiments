// Mirrors of the Rust core types as discriminated unions.
// Keep in sync with crates/core/src/{model,view,world}.rs (or generate with `tsify` when this grows).

export type Vec2 = readonly [number, number];
export type Vec3 = readonly [number, number, number];

// --- core state (crates/core/src/model.rs) ------------------------------------------------------

export type Gait = "Idle" | "Walk" | "Run" | "Sprint";
export type Pace = "Walk" | "Run" | "Sprint";
export type Familiarity = "Stranger" | "Acquainted" | "Friend";

/** A change of heading (radians) made during a scripted move. */
export type Turn = { readonly from: number; readonly to: number };

export type Motion =
  | { readonly kind: "Lying"; readonly beside: Vec3; readonly look: number }
  | { readonly kind: "GettingUp"; readonly from: Vec3; readonly to: Vec3; readonly turn: Turn; readonly t: number }
  | { readonly kind: "Grounded"; readonly gait: Gait }
  | { readonly kind: "Airborne"; readonly velZ: number }
  | { readonly kind: "Climbing"; readonly normal: Vec2; readonly top: number }
  | { readonly kind: "Mantling"; readonly from: Vec3; readonly to: Vec3; readonly t: number }
  | { readonly kind: "Swimming" };

export type Player = {
  readonly pos: Vec3;
  readonly vel: Vec2;
  readonly heading: number;
  readonly motion: Motion;
};

export type Activity =
  | { readonly kind: "Roaming" }
  | { readonly kind: "Talking"; readonly person: number; readonly line: number }
  | { readonly kind: "Choosing"; readonly venue: Venue };

export type Explore = {
  readonly player: Player;
  readonly activity: Activity;
  readonly familiarity: readonly Familiarity[];
  readonly journal: readonly number[];
  readonly day: Day;
};

// --- the first day (crates/core/src/day.rs) -----------------------------------------------------

/** Money, in euro cents. */
export type Cents = number;
export type WaterSource = "Bottled" | "Filtered";
export type Dish = "Swordfish" | "RedMullet" | "Salad";
export type Fact = "WaterKiosk" | "FreshCatch" | "Electrician";
export type Cast = "Katerina" | "Giorgos" | "Vangelis" | "Rena";
export type Spot = "Door" | "Kitchen" | "Kiosk";

export type Carrying =
  | { readonly kind: "Nothing" }
  | { readonly kind: "EmptyBottles" }
  | { readonly kind: "Water"; readonly source: WaterSource };

export type Dinner =
  | { readonly kind: "NotYet" }
  | { readonly kind: "Eaten"; readonly dish: Dish; readonly cook: "Unthanked" | "Thanked" };

export type Stage =
  | { readonly kind: "Thirsty"; readonly carrying: Carrying }
  | { readonly kind: "Evening"; readonly water: WaterSource; readonly dinner: Dinner }
  | { readonly kind: "Night"; readonly water: WaterSource; readonly dinner: Dinner; readonly met: number };

export type Day = { readonly stage: Stage; readonly purse: Cents; readonly notebook: readonly Fact[] };

export type Venue = { readonly kind: "At"; readonly spot: Spot } | { readonly kind: "With"; readonly cast: Cast };

export type Choice =
  | { readonly kind: "TakeBottles" | "BuyBottledWater" | "FillBottles" | "StoreWater" | "EndDay" | "NotNow" }
  | { readonly kind: "Order"; readonly dish: Dish };

export type Phase = { readonly kind: "Title" } | ({ readonly kind: "Exploring" } & Explore);

export type Prompt =
  | { readonly kind: "Nothing" }
  | { readonly kind: "GetUp" }
  | { readonly kind: "Talk"; readonly person: number }
  | { readonly kind: "Continue"; readonly person: number }
  | { readonly kind: "Use"; readonly spot: Spot; readonly name: string }
  | { readonly kind: "Choose" };

// --- view (crates/core/src/view.rs) -------------------------------------------------------------

export type OptionView = { readonly choice: Choice; readonly label: string; readonly cost: Cents };
export type NoteView = { readonly fact: Fact; readonly title: string; readonly text: string };
export type SummaryLine = { readonly verdict: string; readonly star: boolean; readonly text: string };
export type Summary = { readonly stars: number; readonly lines: readonly SummaryLine[]; readonly spent: Cents };

/** The day in words; all of it is written in core (`script.rs`). */
export type DayView = {
  readonly objective: string;
  readonly purse: Cents;
  readonly heading: string;
  /** What is on offer while choosing, in the order `Choose { index }` counts them. */
  readonly options: readonly OptionView[];
  readonly notebook: readonly NoteView[];
  readonly summary?: Summary | null;
};

/** Mirrors core's `Room` (crates/core/src/home.rs). */
export type Room =
  | "Bedroom"
  | "SecondBedroom"
  | "Corridor"
  | "Bathroom"
  | "Kitchen"
  | "LivingRoom"
  | "EntranceHall"
  | "Stairwell";

/** Out in the town, or in a room of the home. */
export type Setting = { readonly kind: "Outdoors" } | { readonly kind: "Indoors"; readonly room: Room };

export type View = {
  readonly phase: Phase;
  readonly prompt: Prompt;
  /** The line being said, while talking. */
  readonly speech?: string | null;
  readonly day?: DayView | null;
  readonly setting: Setting;
};

export type GameEvent =
  | { readonly kind: "Tick"; readonly dt: number }
  | { readonly kind: "Move"; readonly x: number; readonly y: number; readonly pace: Pace }
  | { readonly kind: "Jump" }
  | { readonly kind: "Drop" }
  | { readonly kind: "Interact" }
  | { readonly kind: "Choose"; readonly index: number }
  | { readonly kind: "Start" }
  | { readonly kind: "Teleport"; readonly x: number; readonly y: number; readonly below?: number };

export type Effect =
  | { readonly kind: "Started" }
  | { readonly kind: "Jumped" }
  | { readonly kind: "Landed"; readonly speed: number }
  | { readonly kind: "StartedClimbing" }
  | { readonly kind: "GotUp" }
  | { readonly kind: "Splashed" }
  | { readonly kind: "Discovered"; readonly place: number }
  | { readonly kind: "ConversationStarted"; readonly person: number }
  | { readonly kind: "ConversationEnded"; readonly person: number; readonly familiarity: Familiarity }
  | { readonly kind: "Learned"; readonly fact: Fact }
  | { readonly kind: "Paid"; readonly amount: Cents }
  | { readonly kind: "CannotAfford" }
  | { readonly kind: "TookBottles" }
  | { readonly kind: "GotWater"; readonly source: WaterSource }
  | { readonly kind: "EveningFell" }
  | { readonly kind: "Ate"; readonly dish: Dish }
  | { readonly kind: "DayEnded"; readonly stars: number };

// --- world data (assets/scripts/osm_to_world.py, chunk_world.py) ---------------------------

export type BuildingKind = "House" | "Church" | "Windmill" | "Castle";

export type Building = {
  readonly id: number;
  readonly kind: BuildingKind;
  /** Bottom of the walls and flat roof height, metres above sea level. */
  readonly base: number;
  readonly top: number;
  readonly footprint: readonly Vec2[];
  readonly name?: string;
  /** A hand-described house (the home, docs/spawn-area.md): Blender models its roof terrace,
   * rooftop rooms and street front; the client only needs where its street door is and which of
   * its footprint edges (as [a, c] vertex pairs) take no generic windows. */
  readonly detail?: { readonly door: Vec2; readonly plain?: readonly (readonly [Vec2, Vec2])[] };
  /** Where this building's shopfronts are (each front's ends on its wall, widened a little) and
   * how high above the street their sign and awning reach: no generic shutter, door or balcony
   * goes there. */
  readonly shopfronts?: readonly ShopSpan[];
};

export type ShopSpan = { readonly a: Vec2; readonly b: Vec2; readonly clear: number };

export type PathKind = "Road" | "Street" | "Alley" | "Steps";

/** What a path is paved with (from OSM `surface`, or a default per kind). */
export type PathSurface = "Flagstone" | "Asphalt" | "Concrete" | "Earth";
/** Which sides of a path have a raised, kerbed pavement. */
export type Sidewalk = "None" | "Left" | "Right" | "Both";

export type Path = {
  readonly id: number;
  readonly kind: PathKind;
  readonly width: number;
  readonly surface: PathSurface;
  readonly sidewalk: Sidewalk;
  /** Painted edge and centre lines on through roads. */
  readonly markings: "None" | "Lines";
  /** The side facing the sea, if any: drawn as the seafront promenade instead of a pavement. */
  readonly promenade: "None" | "Left" | "Right";
  readonly points: readonly Vec2[];
  readonly name?: string;
};

export type PierShape =
  | { readonly kind: "Area"; readonly polygon: readonly Vec2[] }
  | { readonly kind: "Line"; readonly points: readonly Vec2[]; readonly width: number };

export type Pier = { readonly id: number; readonly kind: "Pier" | "Breakwater"; readonly shape: PierShape };

export type TreeKind = "Pine" | "Olive" | "Palm" | "Tamarisk" | "Broadleaf" | "Araucaria";
export const TREE_KINDS: readonly TreeKind[] = ["Pine", "Olive", "Palm", "Tamarisk", "Broadleaf", "Araucaria"];

/** Trees are solid in core: the renderer draws exactly these. Mirrors core's `Tree`. */
export type Tree = {
  readonly kind: TreeKind;
  readonly pos: Vec2;
  /** Trunk radius at the ground, metres (the collision circle). */
  readonly trunk: number;
  readonly size: number;
  readonly turn: number;
};

/** Parked vehicles are solid in core (a box of `VehicleKind::size`): the renderer draws exactly
 * these. Mirrors core's `VehicleKind`. */
export type VehicleKind = "Car" | "Van" | "Scooter";

export type Vehicle = {
  /** Stable across rebuilds: the body colour and model variant are hashed from it. */
  readonly id: string;
  readonly kind: VehicleKind;
  /** Centre of the footprint, on the ground. */
  readonly pos: Vec2;
  /** Direction of the front, radians counter-clockwise from east (like the player's). */
  readonly heading: number;
};

/** Terrain cell values, mirroring core's `Ground` / `Cover`. */
export const CELL = { Sea: 0, Paved: 1, Pier: 2, Scrub: 3, Grass: 4, Sand: 5, Wood: 6, Rock: 7, Dirt: 8, Courtyard: 9, Garden: 10 } as const;
export type Cell = (typeof CELL)[keyof typeof CELL];
export type Cover = Exclude<keyof typeof CELL, "Sea" | "Pier">;
export const isLand = (v: number): boolean => v !== CELL.Sea && v !== CELL.Pier;

export type Terrain = {
  readonly cell: number;
  readonly origin: Vec2;
  readonly cols: number;
  readonly rows: number;
  readonly runs: readonly (readonly number[])[];
};

export type Elevation = {
  readonly cell: number;
  readonly origin: Vec2;
  readonly cols: number;
  readonly rows: number;
  readonly offset: number;
  readonly scale: number;
  /** base64 of little-endian u16 values, row-major from the south-west. */
  readonly data: string;
};

/** What a real Parikia business sells: decides its storefront props. */
export type BusinessKind = "Restaurant" | "Cafe" | "Bar" | "IceCream" | "WineShop" | "Shop" | "CarRental" | "TravelAgency";

/** Where its position comes from: an OSM node, or a spot marked by someone who knows the town. */
export type Located = "Exact" | "Reported";

/** Colours seen in photos of the place (CSS); missing ones fall back to the sign colour or white. */
export type Furniture = {
  readonly chairs?: string;
  readonly tables?: string;
  readonly door?: string;
  readonly trim?: string;
  /** Overrides the kind's default: Mikro Cafe has a bare front with a hanging sign. */
  readonly awning?: "None" | "Striped";
};

export type Business = {
  readonly kind: BusinessKind;
  readonly located: Located;
  /** Sign colour, CSS. */
  readonly colour: string;
  /** Where the storefront is: a point on a building wall, the wall's outward heading (CCW from
   * east, radians) and how much of the wall it may use (metres). */
  readonly front: { readonly pos: Vec2; readonly facing: number; readonly width: number };
  readonly furniture?: Furniture;
};

export type Place = {
  readonly id: string;
  readonly name: string;
  readonly nameEl: string;
  readonly pos: Vec2;
  readonly radius: number;
  readonly blurb: string;
  /** Present for shops, bars and cafés (renderer only; core treats them as places to discover). */
  readonly business?: Business;
};

export type Build = "Slight" | "Lean" | "Stocky";

export type Look = {
  readonly skin: string;
  readonly hair: string;
  readonly top: string;
  readonly bottom: string;
  readonly build: Build;
  readonly height: number;
};

export type Person = {
  readonly id: string;
  readonly name: string;
  readonly role: string;
  readonly pos: Vec2;
  readonly facing: number;
  readonly look: Look;
  readonly lines: { readonly stranger: readonly string[]; readonly acquainted: readonly string[]; readonly friend: readonly string[] };
};

/** Moored and hauled-out boats (assets/source/harbours.json): solid in core, their deck stood on.
 * Mirrors core's `BoatKind` and `Berth`. */
export type BoatKind = "Varka" | "Caique" | "Rib" | "Yacht" | "Cruiser";
export type Berth = "Afloat" | "Ashore";

export type Boat = {
  /** Stable across rebuilds: the band colour is hashed from it. */
  readonly id: string;
  readonly kind: BoatKind;
  readonly berth: Berth;
  /** Midships, on the waterline (afloat) or over the cradle (ashore). */
  readonly pos: Vec2;
  /** Direction of the bow, radians counter-clockwise from east. */
  readonly heading: number;
  /** Overall length, metres: the model is scaled by it over the kind's hull length. */
  readonly length: number;
};

/** A business's front on the seafront (assets/source/seafront-businesses.json): drawn only. */
export type ShopKind =
  | "Taverna"
  | "Rental"
  | "Travel"
  | "Cafe"
  | "Shop"
  | "Supermarket"
  | "Hotel"
  | "Bakery"
  | "Pharmacy"
  | "PostOffice"
  | "Kiosk"
  | "Bar"
  | "Bank"
  | "IceCream";

export type Awning = "Plain" | "Stripes" | "Cream" | "None";

export type Shopfront = {
  readonly id: string;
  readonly kind: ShopKind;
  /** Shown on the sign board; null: a generic sign for the kind. */
  readonly name: string | null;
  readonly source: "OpenStreetMap" | "Overture" | null;
  /** Middle of the shopfront on its wall, and the ground height just outside. */
  readonly pos: Vec2;
  readonly z: number;
  /** Outward from the wall, radians counter-clockwise from east. */
  readonly facing: number;
  readonly width: number;
  /** Height of the building's wall. */
  readonly height: number;
  /** Depth of the terrace in front, metres (0: none). Never over a road. */
  readonly terrace: number;
  readonly colour: string;
  readonly awning: Awning;
};

/** A covered terrace: reed matting on white beams, or a green vine canopy. Drawn only. */
export type Terrace = {
  readonly id: string;
  readonly style: "Reeds" | "Vine";
  readonly polygon: readonly Vec2[];
  readonly z: number;
  readonly height: number;
};

/** A tree seen from everywhere (the Norfolk Island pine): drawn from base.json in every tile, near
 * and far; it is also in its tile's trees for the rules. */
export type Landmark = { readonly kind: TreeKind; readonly pos: Vec2; readonly size: number; readonly turn: number };

/** `base.json`: everything about the town that every device holds (docs/streaming.md). */
/** `neighbourhood.json`: the people around the home and the spots the first day uses. */
export type Neighbourhood = {
  readonly kiosk: { readonly pos: Vec2; readonly facing: number };
  readonly people: readonly Person[];
};

/** `home.json`, as far as the client reads it (the core reads the rest): the house's own frame,
 * the apartment's floor height, the bed the game begins in. Mirrors core's `Home`. */
export type HomePlan = {
  readonly frame: { readonly origin: Vec2; readonly x: Vec2; readonly y: Vec2 };
  readonly floor: number;
  readonly bed: { readonly lie: Vec3; readonly look: number };
  /** Where the drinking water stands on the kitchen's worktop. */
  readonly water: Vec3;
};

export type BaseData = {
  readonly attribution: string;
  readonly bounds: { readonly min: Vec2; readonly max: Vec2 };
  readonly terrain: Terrain;
  readonly elevation: Elevation;
  readonly paths: readonly Path[];
  readonly piers: readonly Pier[];
  /** Coastline stretches that are a quay wall (round the harbour), as polylines. */
  readonly seawalls: readonly (readonly Vec2[])[];
  readonly places: readonly Place[];
  readonly people: readonly Person[];
  readonly spawn: { readonly name: string; readonly pos: Vec2; readonly facing: number };
  readonly landmarks?: readonly Landmark[];
};

/** Walls, hedges and kerbs: surveyed ones (spawn-area.json) and the converter's low walls round
 * private yards (ids `yards/...`). Walls and hedges are solid in core (cut into pieces of
 * `BARRIER_PIECE`, 2 m); kerbs are stepped over. Mirrors core's `BarrierKind`. */
export type BarrierKind = "Wall" | "Hedge" | "Kerb";

export type Barrier = {
  readonly id: string;
  readonly kind: BarrierKind;
  /** Metres above the ground. */
  readonly height: number;
  /** The centre line, as surveyed. */
  readonly points: readonly Vec2[];
};

/** `c_<i>_<j>.json`: the buildings, trees, parked vehicles, barriers, boats, shopfronts and
 * covered terraces anchored in one tile. Any
 * key may be missing (a tile absent from the manifest is loaded as `{}`). */
export type ChunkData = {
  readonly buildings?: readonly Building[];
  readonly trees?: readonly Tree[];
  readonly vehicles?: readonly Vehicle[];
  readonly barriers?: readonly Barrier[];
  readonly boats?: readonly Boat[];
  readonly shopfronts?: readonly Shopfront[];
  readonly terraces?: readonly Terrace[];
};

/** `manifest.json`: content hashes of every streamed file; `model` is null for a tile with no
 * modelled building. */
export type Manifest = {
  readonly tile: number;
  readonly base: string;
  readonly map: string;
  readonly far: string;
  readonly tiles: Readonly<Record<string, { readonly data: string; readonly model: string | null }>>;
  /** The distant backdrop's heights (backdrop.png, Terrarium-encoded, row 0 the southern edge) and
   * where they lie; absent from an older build. */
  readonly backdrop?: BackdropInfo;
};

export type BackdropInfo = {
  readonly image: string;
  readonly origin: Vec2;
  readonly cell: number;
  readonly cols: number;
  readonly rows: number;
  readonly landmarks: readonly BackdropLandmark[];
};

/** A building on the backdrop, drawn as a few white blocks (`size`: footprint, metres). */
export type BackdropLandmark = {
  readonly id: string;
  readonly kind: "Monastery";
  readonly name: string;
  readonly pos: Vec2;
  readonly size: Vec2;
};

/** A tile of the streaming grid (docs/streaming.md), `(floor(x / tile), floor(y / tile))`. */
export type TileId = { readonly i: number; readonly j: number };
export const tileKey = (t: TileId): string => `${t.i}_${t.j}`;

export const SEA_LEVEL = 0;
/** Quays and pier decks stand this high (QUAY_LEVEL in osm_to_world.py and in core). */
export const PIER_TOP = 0.8;

export const assertNever = (value: never): never => {
  throw new Error(`Unhandled variant: ${JSON.stringify(value)}`);
};
