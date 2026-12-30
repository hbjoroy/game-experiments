//! Data types: what the game *is*. Behaviour lives in `rules`, `movement` and `social`.

use glam::{Vec2, Vec3};
use serde::{Deserialize, Serialize};

use crate::day::{Cents, Day, Dish, Fact, Venue, WaterSource};
use crate::rng::Rng;
use crate::world::{PersonId, PlaceId};

#[derive(Debug, Clone, PartialEq, Default)]
pub struct State {
    pub phase: Phase,
    pub rng: Rng,
    pub tick: u64,
}

/// The top-level state machine.
#[derive(Debug, Clone, PartialEq, Default, Serialize)]
#[serde(tag = "kind")]
pub enum Phase {
    /// Title card over a slow fly-by of the town.
    #[default]
    Title,
    Exploring(Explore),
}

/// Everything about a stroll through Parikia.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Explore {
    pub player: Player,
    pub activity: Activity,
    /// The latest movement request; held until the shell sends a new one.
    pub intent: Intent,
    /// Indexed by [`PersonId`].
    pub familiarity: Vec<Familiarity>,
    /// Places discovered, in the order they were found.
    pub journal: Vec<PlaceId>,
    /// The first day's errands: water, dinner, the terrace.
    pub day: Day,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Player {
    /// Feet position: x east, y north, z up (metres).
    pub pos: Vec3,
    /// Horizontal velocity.
    pub vel: Vec2,
    /// Facing angle in radians, counter-clockwise from east.
    pub heading: f32,
    pub motion: Motion,
}

/// How the body is moving. Each variant carries only what that movement needs.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Motion {
    /// In bed, where the game begins. Any wish to move gets you up.
    Lying {
        beside: Vec3,
        look: f32,
    },
    /// Sitting up, swinging the legs out and standing: a short scripted move.
    GettingUp {
        from: Vec3,
        to: Vec3,
        turn: Turn,
        t: f32,
    },
    /// Feet on a street, quay or roof.
    Grounded {
        gait: Gait,
    },
    /// Jumping or falling.
    Airborne {
        vel_z: f32,
    },
    /// Hanging on a wall and climbing it (free-running, hold sprint against a wall).
    Climbing {
        normal: Vec2,
        top: f32,
    },
    /// Pulling up over a ledge onto a roof or a quay: a short scripted move.
    Mantling {
        from: Vec3,
        to: Vec3,
        t: f32,
    },
    Swimming,
}

/// A change of heading (radians) made during a scripted move.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct Turn {
    pub from: f32,
    pub to: f32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Gait {
    Idle,
    Walk,
    Run,
    Sprint,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Activity {
    Roaming,
    Talking {
        person: PersonId,
        line: usize,
    },
    /// Looking at what a spot or a person has on offer.
    Choosing {
        venue: Venue,
    },
}

/// How well a local knows you. Grows by one step per finished conversation.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize)]
pub enum Familiarity {
    Stranger,
    Acquainted,
    Friend,
}

impl Familiarity {
    #[must_use]
    pub const fn next(self) -> Self {
        match self {
            Self::Stranger => Self::Acquainted,
            Self::Acquainted | Self::Friend => Self::Friend,
        }
    }
}

/// Movement pace the player asks for. Sprint is the free-running "high profile" mode: it climbs
/// walls and leaps off roof edges.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Pace {
    Walk,
    Run,
    Sprint,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Intent {
    /// World-space direction, length 0..=1.
    pub dir: Vec2,
    pub pace: Pace,
}

impl Intent {
    pub const NONE: Intent = Intent {
        dir: Vec2::ZERO,
        pace: Pace::Run,
    };
}

/// Everything that can happen to the game. Shells translate raw input into these.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Event {
    /// Advance the simulation by a fixed step, in seconds.
    Tick {
        dt: f32,
    },
    /// Desired movement in world space (the shell rotates stick/WASD input by the camera yaw).
    Move {
        x: f32,
        y: f32,
        pace: Pace,
    },
    Jump,
    /// Let go of a wall.
    Drop,
    /// Get up / talk / continue a conversation / use the spot you stand at.
    Interact,
    /// Pick one of the choices on offer, counted from 0.
    Choose {
        index: u8,
    },
    /// Leave the title card.
    Start,
    /// Put the player at a map position (development aid, later fast travel). They drop onto
    /// whatever is below: street, roof or sea.
    Teleport {
        x: f32,
        y: f32,
        /// Land on the highest floor no higher than this, metres above the sea: how to get into
        /// a room. Without it, on the roof.
        #[serde(default)]
        below: Option<f32>,
    },
}

/// Things the shell must do on the game's behalf (sounds, toasts, saving…).
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Effect {
    Started,
    Jumped,
    Landed {
        speed: f32,
    },
    StartedClimbing,
    /// Up and out of bed: the day begins.
    GotUp,
    Splashed,
    /// At the edge of the part of town that can be explored ([`crate::world::Stroll`]).
    TurnedBack,
    Discovered {
        place: PlaceId,
    },
    ConversationStarted {
        person: PersonId,
    },
    ConversationEnded {
        person: PersonId,
        familiarity: Familiarity,
    },
    /// Something for the notebook.
    Learned {
        fact: Fact,
    },
    Paid {
        amount: Cents,
    },
    CannotAfford,
    TookBottles,
    GotWater {
        source: WaterSource,
    },
    /// The water is home: the morning's errand is done.
    EveningFell,
    Ate {
        dish: Dish,
    },
    /// The terrace: the day is scored, one to five.
    DayEnded {
        stars: u8,
    },
}
