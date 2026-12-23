use crate::{Mine, Rng, Storm};
use serde::{Deserialize, Serialize};

pub const WIDTH: usize = 37;
pub const HEIGHT: usize = 25;
pub const DECKS: usize = 5;
pub const STEP_TICKS: u8 = 5;
/// Cells the robot keeps rolling along a rail when it is told to turn a little too early.
pub const COAST_CELLS: u8 = 3;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize)]
pub enum Phase {
    #[default]
    Title,
    Playing,
    Paused,
    Clear,
    Won,
    Lost,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Deserialize, Serialize)]
pub enum Direction {
    #[default]
    Stop,
    Left,
    Right,
    Up,
    Down,
}

#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
#[serde(tag = "kind")]
pub enum Event {
    Confirm,
    Pause,
    Title,
    Tick,
    Arm,
    Pulse,
    Steer { direction: Direction },
}

#[derive(Debug, Default, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Welder {
    #[default]
    Locked,
    Armed,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind")]
pub enum Effect {
    Launch,
    Weld {
        points: usize,
        cores: usize,
        trapped: usize,
    },
    Damage,
    MineHit,
    Pulse,
    Clear,
    Win,
    Lose,
}

#[derive(Debug, Default, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct State {
    pub phase: Phase,
    pub level: usize,
    pub goal: usize,
    pub lives: u8,
    pub score: usize,
    pub player: usize,
    pub anchor: usize,
    pub welder: Welder,
    pub mine: Mine,
    pub facing: Direction,
    pub delay: u8,
    pub trail: Vec<usize>,
    #[serde(skip)]
    pub(crate) area: usize,
    pub claimed: usize,
    pub percent: usize,
    pub storms: Vec<Storm>,
    pub cores: Vec<usize>,
    pub stun: u8,
    pub pulse: u8,
    pub charge: u8,
    // Only copied to the renderer when a weld or a new deck changes the floor.
    #[serde(skip)]
    pub floor: Vec<u8>,
    #[serde(skip)]
    pub rails: Vec<u8>,
    #[serde(skip)]
    pub(crate) held: Direction,
    #[serde(skip)]
    pub(crate) queued: Direction,
    #[serde(skip)]
    pub(crate) coast: u8,
    #[serde(skip)]
    pub(crate) clock: usize,
    #[serde(skip)]
    pub(crate) rng: Rng,
}
