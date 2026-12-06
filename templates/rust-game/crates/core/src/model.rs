//! Data types: what the game *is*. Behaviour lives in `rules`.

use glam::Vec2;
use serde::{Deserialize, Serialize};

use crate::rng::Rng;

pub const ARENA_HALF_SIZE: f32 = 10.0;
pub const PLAYER_SPEED: f32 = 6.0;
pub const PICKUP_RADIUS: f32 = 0.75;
pub const ROUND_SECONDS: f32 = 30.0;

#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub struct State {
    pub phase: Phase,
    pub rng: Rng,
    pub tick: u64,
}

/// The top-level state machine. Data lives inside the variant it belongs to.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Phase {
    #[default]
    Title,
    Playing(Round),
    GameOver {
        score: u32,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Round {
    pub player: Vec2,
    pub steer: Vec2,
    pub pickup: Vec2,
    pub score: u32,
    pub time_left: f32,
}

/// Everything that can happen to the game. Shells translate raw input into these.
#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Event {
    /// Advance the simulation by a fixed step, in seconds.
    Tick { dt: f32 },
    /// Desired movement direction; length is clamped to 1.
    Steer { x: f32, y: f32 },
    /// Start / restart.
    Confirm,
}

/// Things the shell must do on the game's behalf (sound, saving, haptics…).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "kind")]
pub enum Effect {
    RoundStarted,
    Collected { score: u32 },
    RoundOver { score: u32 },
}
