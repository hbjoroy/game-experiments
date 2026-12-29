//! Data types: what the game *is*. Behaviour lives in `physics` and `rules`.
//!
//! Coordinates are integer pixels, origin top-left, y pointing down. The cavern is
//! `COLS × ROWS` tiles of `TILE` pixels. One `Event::Tick` is one fixed simulation step.

use serde::{Deserialize, Serialize};

use crate::level::Level;

// ── Geometry ────────────────────────────────────────────────────────────────
pub const TILE: i32 = 8;
pub const COLS: i32 = 32;
pub const ROWS: i32 = 16;
pub const WIDTH: i32 = COLS * TILE;
pub const HEIGHT: i32 = ROWS * TILE;
pub const PLAYER_W: i32 = 8;
pub const PLAYER_H: i32 = 16;
pub const EXIT_SIZE: i32 = 16;

// ── Tuning ──────────────────────────────────────────────────────────────────
pub const TICKS_PER_SECOND: u32 = 60;
/// Vertical movement per tick of a jump (negative = up). Fixed arc: no steering mid-air.
pub const JUMP_ARC: [i32; 32] = [
    -3, -3, -3, -2, -2, -2, -2, -2, -2, -1, -1, -1, -1, -1, 0, 0, //
    0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 3, 3, 3,
];
pub const JUMP_HEIGHT: i32 = 26;
pub const FALL_SPEED: i32 = 3;
/// Landing this far (or further) below where a fall started is fatal: walking off a ledge,
/// 4 tiles down is safe and 5 is fatal, as in the original.
pub const FATAL_DROP: i32 = 40;
/// A jump's fall is counted from this far *above* the take-off height, so landing 2 tiles
/// below take-off is safe and 3 is fatal (the original starts its fall counter part-way too).
pub const JUMP_FALL_CREDIT: i32 = 16;
/// Ticks a crumbling floor can be stood on before it gives way.
pub const CRUMBLE_LIFE: u8 = 32;
pub const CRUMBLE_STAGES: u8 = 8;
pub const ITEM_POINTS: u32 = 100;
pub const EXTRA_LIFE_EVERY: u32 = 10_000;
pub const START_LIVES: u8 = 3;
pub const DYING_TICKS: u32 = 60;
/// A hop off the front edge of a catwalk (vertical movement per tick), before the fall takes over.
pub const HOP_ARC: [i32; 12] = [-2, -2, -1, -1, 0, 0, 1, 1, 2, 2, 3, 3];
/// How fast the player moves into or out of the screen on the way to another catwalk (px per tick).
pub const DEPTH_SPEED: i32 = 2;
/// Things further apart in depth than this cannot touch.
pub const DEPTH_REACH: i32 = 8;
/// How long a lever keeps the gates open after you let go of it.
pub const LATCH_TICKS: u32 = 6 * TICKS_PER_SECOND;
/// From lighting a charge to the blast.
pub const FUSE_TICKS: u32 = 150;
/// Half the width of a blast: about four tiles to each side.
pub const BLAST_REACH: i32 = 30;
/// The horns and the crane keep time with a dance in 9/8: nine steps a bar, counted 2 + 2 + 2 + 3.
pub const STEP_TICKS: u32 = 11;
pub const BAR_STEPS: u32 = 9;
pub const BAR_TICKS: u32 = BAR_STEPS * STEP_TICKS;
/// Within a bar: when the horns start to draw breath, when they blow (on the long beat), and when
/// that is over.
pub const SWELL_FROM: u32 = 3 * STEP_TICKS;
pub const BLOW_FROM: u32 = 6 * STEP_TICKS;
pub const BLOW_UNTIL: u32 = 8 * STEP_TICKS;
/// Being thrown up by a horn, like `JUMP_ARC`: just over two terraces.
pub const HORN_ARC: [i32; 36] = [
    -4, -4, -4, -4, -4, -4, -3, -3, -3, -3, -3, -2, -2, -2, -2, -1, -1, -1, -1, 0, 0, 0, //
    1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 3, 3,
];
/// How fast a horn throws the player into the screen (px per tick).
pub const HORN_DEPTH_SPEED: i32 = 4;
/// The bucket of a crane is three tiles wide.
pub const BUCKET_W: i32 = 3 * TILE;
/// The crane crosses once in every bar, and waits at the end for the rest of it.
pub const CROSSING_TICKS: u32 = 78;
/// Air converted to score per tick when a cavern is completed (1 point per unit of air).
pub const AIR_DRAIN_PER_TICK: u32 = 30;

// ── World ───────────────────────────────────────────────────────────────────
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Dir {
    Left,
    Right,
}

impl Dir {
    pub const fn dx(self) -> i32 {
        match self {
            Self::Left => -1,
            Self::Right => 1,
        }
    }

    #[must_use]
    pub const fn opposite(self) -> Self {
        match self {
            Self::Left => Self::Right,
            Self::Right => Self::Left,
        }
    }
}

/// Horizontal intent: where the player is pushing (or being carried).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum Drift {
    Left,
    #[default]
    Still,
    Right,
}

impl Drift {
    pub const fn dx(self) -> i32 {
        match self {
            Self::Left => -1,
            Self::Still => 0,
            Self::Right => 1,
        }
    }

    pub const fn from_dir(dir: Dir) -> Self {
        match dir {
            Dir::Left => Self::Left,
            Dir::Right => Self::Right,
        }
    }

    pub const fn dir(self) -> Option<Dir> {
        match self {
            Self::Left => Some(Dir::Left),
            Self::Still => None,
            Self::Right => Some(Dir::Right),
        }
    }
}

/// How a cavern uses the third dimension. The rules are played in the picture plane (x, y); depth
/// follows from height, and decides only what can touch what.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Space {
    /// Everything in one plane.
    #[default]
    Flat,
    /// Like steps in a hillside: every `rise` rows up, the catwalks sit `step` pixels further in.
    Terraced { rise: i32, step: i32 },
}

impl Space {
    /// Depth of whatever is in map row `row`, or stands on it.
    pub const fn depth_of_row(self, row: i32) -> i32 {
        match self {
            Self::Flat => 0,
            Self::Terraced { rise, step } => (ROWS - 1 - row) / rise * step,
        }
    }

    /// Depth of something that flies: it follows the slope from terrace to terrace.
    pub const fn depth_of_flight(self, feet_y: i32) -> i32 {
        match self {
            Self::Flat => 0,
            Self::Terraced { rise, step } => ((ROWS - 1) * TILE - feet_y) * step / (rise * TILE),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Door {
    Shut,
    Open,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Tile {
    Empty,
    /// Stand on it; pass through it from below and the sides.
    Floor,
    /// Solid from every side.
    Wall,
    /// A floor that wears away while stood on.
    Crumble {
        wear: u8,
    },
    /// A floor that carries the player.
    Conveyor(Dir),
    /// Deadly to touch.
    Hazard,
    /// Solid until a blast clears it.
    Rubble,
    /// Solid while shut. All gates of a cavern share one latch.
    Gate(Door),
    /// The mouth of a horn: a catwalk that throws you up when it blows.
    Horn,
    /// Molten metal: deadly, however far in.
    Molten,
}

impl Tile {
    /// Blocks from every side.
    pub const fn is_solid(self) -> bool {
        matches!(self, Self::Wall | Self::Rubble | Self::Gate(Door::Shut))
    }

    /// Can be landed on from above, and jumped up through.
    pub const fn is_catwalk(self) -> bool {
        matches!(
            self,
            Self::Floor | Self::Crumble { .. } | Self::Conveyor(_) | Self::Horn
        )
    }

    pub const fn is_standable(self) -> bool {
        self.is_solid() || self.is_catwalk()
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct Point {
    pub x: i32,
    pub y: i32,
}

/// What sent the player up.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Thrust {
    Legs,
    Horn,
}

impl Thrust {
    /// Vertical movement per tick. No steering mid-air, either way.
    pub const fn arc(self) -> &'static [i32] {
        match self {
            Self::Legs => &JUMP_ARC,
            Self::Horn => &HORN_ARC,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Motion {
    Grounded,
    /// Following the arc of `thrust`; `frame` indexes it. `take_off_y` is where the jump started.
    Jumping {
        thrust: Thrust,
        drift: Drift,
        frame: u8,
        take_off_y: i32,
    },
    /// Following `HOP_ARC` off the front of the catwalk at `from_y`, which no longer holds you.
    Hopping {
        frame: u8,
        from_y: i32,
    },
    /// Dropping straight down since `from_y`.
    Falling {
        from_y: i32,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct Player {
    pub pos: Point,
    pub facing: Dir,
    pub motion: Motion,
    /// Distance into the screen, 0 at the front (see [`Space`]).
    pub depth: i32,
}

/// Guardians are named for the experiment, not borrowed from anywhere.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Look {
    /// Squat rock creature, 8×8, walks along floors.
    Rockling,
    /// Tall mining automaton, 8×16.
    Drillbot,
    /// Glowing moth, 8×8, flies on vertical routes.
    Lampmoth,
}

impl Look {
    pub const fn size(self) -> (i32, i32) {
        match self {
            Self::Rockling | Self::Lampmoth => (8, 8),
            Self::Drillbot => (8, 16),
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Patrol {
    /// Walks along `y` between `min` and `max` (x of its left edge).
    Horizontal { y: i32, min: i32, max: i32 },
    /// Flies along `x` between `min` and `max` (y of its top edge).
    Vertical { x: i32, min: i32, max: i32 },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Way {
    /// Towards `max`.
    Forward,
    /// Towards `min`.
    Back,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct Guardian {
    pub look: Look,
    pub patrol: Patrol,
    /// Position along the patrol axis.
    pub at: i32,
    pub way: Way,
    /// Moves one pixel every `period` ticks (1 = fastest).
    pub period: u8,
}

/// What the horns of a cavern are doing. They all breathe together.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Breath {
    Rest,
    /// Drawing breath, for this many ticks so far.
    Swell(u32),
    /// Blowing, for this many ticks so far.
    Blow(u32),
}

impl Breath {
    pub const fn at(tick: u32) -> Self {
        match tick % BAR_TICKS {
            t @ SWELL_FROM..BLOW_FROM => Self::Swell(t - SWELL_FROM),
            t @ BLOW_FROM..BLOW_UNTIL => Self::Blow(t - BLOW_FROM),
            _ => Self::Rest,
        }
    }
}

/// A bucket under a rail, going back and forth for ever.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Crane {
    /// Top of the bucket's floor.
    pub y: i32,
    /// Left edge of the bucket at either end of the route.
    pub min: i32,
    pub max: i32,
}

impl Crane {
    /// Left edge of the bucket: a pure function of time, easing out of one end and into the other.
    pub const fn x_at(self, tick: u32) -> i32 {
        const T: i64 = CROSSING_TICKS as i64;
        let within = (tick % BAR_TICKS) as i64;
        let t = if within < T { within } else { T };
        let gone = ((self.max - self.min) as i64 * t * t * (3 * T - 2 * t) / (T * T * T)) as i32;
        if (tick / BAR_TICKS).is_multiple_of(2) {
            self.min + gone
        } else {
            self.max - gone
        }
    }

    pub const fn bucket(self, tick: u32) -> Bucket {
        let x = self.x_at(tick);
        Bucket {
            x,
            y: self.y,
            dx: x - self.x_at(tick.saturating_sub(1)),
        }
    }
}

/// A crane's bucket at one moment: a catwalk that moves.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct Bucket {
    pub x: i32,
    pub y: i32,
    /// How far it has moved since the tick before.
    pub dx: i32,
}

/// The timed lock on a cavern's gates.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default)]
pub enum Latch {
    #[default]
    Shut,
    Open {
        ticks_left: u32,
    },
}

/// A stick of dynamite, from where it lies to the blast that uses it up.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Charge {
    Stowed(Point),
    Carried,
    Lit { at: Point, fuse: u32 },
}

/// Mutable-per-attempt part of a level: reset completely on death.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Cavern {
    pub tiles: Vec<Tile>,
    pub items: Vec<Point>,
    pub player: Player,
    pub guardians: Vec<Guardian>,
    pub latch: Latch,
    pub charges: Vec<Charge>,
    pub air: u32,
    pub tick: u32,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Run {
    pub level: usize,
    pub score: u32,
    pub lives: u8,
    pub cavern: Cavern,
}

/// The top-level state machine. Data lives inside the variant it belongs to.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub enum Phase {
    #[default]
    Title,
    Playing(Run),
    Dying {
        run: Run,
        ticks_left: u32,
    },
    /// Remaining air is being counted into the score.
    Completing(Run),
    /// All caverns cleared; confirming starts another lap with the same score and lives.
    Victory(Run),
    GameOver {
        score: u32,
    },
}

#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct State {
    pub levels: Vec<Level>,
    pub controls: Controls,
    pub phase: Phase,
}

// ── Inputs and outputs ──────────────────────────────────────────────────────
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub enum Button {
    #[default]
    Released,
    Held,
}

/// What the player is pressing right now. Shells send it whenever it changes (or every frame).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default, Serialize, Deserialize)]
pub struct Controls {
    pub drift: Drift,
    pub jump: Button,
    /// Hop off the front of a catwalk (only where there is depth to hop into).
    pub hop: Button,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Event {
    /// One fixed simulation step (`1 / TICKS_PER_SECOND` s).
    Tick,
    Input(Controls),
    /// Start / continue / restart.
    Confirm,
    /// Practice: start a new game at a given cavern (title and game-over screens only).
    Warp {
        level: usize,
    },
}

/// Things the shell should do on the game's behalf (sound, haptics…).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Effect {
    CavernEntered {
        level: usize,
    },
    Jumped,
    /// Every tick of a jump; `frame` indexes `JUMP_ARC` (drives the jump sound's pitch).
    JumpStep {
        frame: u8,
    },
    /// Every tick of a fall; `drop` is pixels fallen so far (drives the falling sound's pitch).
    FallStep {
        drop: i32,
    },
    /// Left a catwalk by its front edge.
    Hopped,
    /// The horns of the cavern blow, once in every bar.
    HornsBlew,
    /// One of them threw the player up.
    Blown,
    /// Touched down safely after a jump or fall.
    Landed,
    ItemCollected {
        left: usize,
    },
    ExitOpened,
    /// A lever opened the gates.
    GatesOpened,
    /// The latch counting down: once a second, then faster.
    LatchTick {
        left: u32,
    },
    GatesShut,
    ChargeTaken,
    FuseLit,
    /// A charge went off here.
    Blast {
        at: Point,
    },
    Died,
    AirCounted {
        air: u32,
    },
    CavernCleared,
    ExtraLife,
    GameOver,
    Victory,
}
