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
}

impl Tile {
    pub const fn is_standable(self) -> bool {
        matches!(
            self,
            Self::Floor | Self::Wall | Self::Crumble { .. } | Self::Conveyor(_)
        )
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub struct Point {
    pub x: i32,
    pub y: i32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Motion {
    Grounded,
    /// Following `JUMP_ARC`; `frame` indexes it. `take_off_y` is where the jump started.
    Jumping {
        drift: Drift,
        frame: u8,
        take_off_y: i32,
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

/// Mutable-per-attempt part of a level: reset completely on death.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Cavern {
    pub tiles: Vec<Tile>,
    pub items: Vec<Point>,
    pub player: Player,
    pub guardians: Vec<Guardian>,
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
    /// Touched down safely after a jump or fall.
    Landed,
    ItemCollected {
        left: usize,
    },
    ExitOpened,
    Died,
    AirCounted {
        air: u32,
    },
    CavernCleared,
    ExtraLife,
    GameOver,
    Victory,
}
