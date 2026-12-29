//! A render-friendly, serialisable projection of [`State`] for the shells.
//!
//! Everything a renderer needs, nothing it doesn't (no internal motion state), and only
//! types that cross the wasm boundary cleanly (no `u64`).

use serde::Serialize;

use crate::level::{Culture, Theme};
use crate::model::{
    CRUMBLE_LIFE, CRUMBLE_STAGES, Cavern, Charge, Controls, Dir, Door, Drift, FUSE_TICKS,
    LATCH_TICKS, Latch, Look, Motion, Phase, Point, ROWS, Run, Space, State, Tile, Way,
};
use crate::physics::{ground_under, guardian_depth, guardian_pos};

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum View {
    Title { levels: Vec<String> },
    Playing(Scene),
    Dying(Scene),
    Completing(Scene),
    Victory(Scene),
    GameOver { score: u32 },
}

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Scene {
    pub level: usize,
    pub level_count: usize,
    pub name: String,
    pub theme: Theme,
    pub culture: Culture,
    pub space: Space,
    /// Distance into the screen of what is in each map row, in pixels. All 0 in a flat cavern.
    pub depths: Vec<i32>,
    /// Row-major tile codes, see [`tile_code`].
    pub tiles: Vec<u8>,
    pub items: Vec<Point>,
    pub exit: ExitView,
    pub player: PlayerView,
    pub guardians: Vec<GuardianView>,
    pub levers: Vec<Point>,
    pub latch: LatchView,
    pub charges: Vec<ChargeView>,
    pub air: u32,
    pub air_max: u32,
    pub score: u32,
    pub lives: u8,
    pub tick: u32,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Lock {
    Locked,
    Open,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct ExitView {
    pub x: i32,
    pub y: i32,
    pub lock: Lock,
}

/// The gates, and how much of their time is left (1 → 0).
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum LatchView {
    Shut,
    Open { left: f32 },
}

/// Dynamite; `fuse` burns from 1 to 0.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum ChargeView {
    Stowed { x: i32, y: i32 },
    Carried,
    Lit { x: i32, y: i32, fuse: f32 },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Pose {
    Stand,
    Walk,
    Air,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct PlayerView {
    pub x: i32,
    pub y: i32,
    pub depth: i32,
    /// Top of the floor below: where the shadow falls.
    pub ground: i32,
    pub facing: Dir,
    pub pose: Pose,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct GuardianView {
    pub x: i32,
    pub y: i32,
    pub depth: i32,
    pub look: Look,
    pub facing: Dir,
}

/// Compact tile encoding for renderers:
/// `0` empty, `1` floor, `2` wall, `3` conveyor ←, `4` conveyor →, `5` hazard,
/// `6` rubble, `7` gate, shut, `16` gate, open,
/// `8..=15` crumbling floor at wear stage `code - 8` (8 = intact).
pub fn tile_code(tile: Tile) -> u8 {
    match tile {
        Tile::Empty => 0,
        Tile::Floor => 1,
        Tile::Wall => 2,
        Tile::Conveyor(Dir::Left) => 3,
        Tile::Conveyor(Dir::Right) => 4,
        Tile::Hazard => 5,
        Tile::Rubble => 6,
        Tile::Gate(Door::Shut) => 7,
        Tile::Gate(Door::Open) => 16,
        Tile::Crumble { wear } => 8 + wear * CRUMBLE_STAGES / CRUMBLE_LIFE,
    }
}

pub fn view(state: &State) -> View {
    let scene = |run: &Run| scene(state, run);
    match &state.phase {
        Phase::Title => View::Title {
            levels: state.levels.iter().map(|l| l.name.clone()).collect(),
        },
        Phase::Playing(run) => View::Playing(scene(run)),
        Phase::Dying { run, .. } => View::Dying(scene(run)),
        Phase::Completing(run) => View::Completing(scene(run)),
        Phase::Victory(run) => View::Victory(scene(run)),
        Phase::GameOver { score } => View::GameOver { score: *score },
    }
}

fn scene(state: &State, run: &Run) -> Scene {
    let level = &state.levels[run.level];
    let Cavern {
        tiles,
        items,
        player,
        guardians,
        latch,
        charges,
        air,
        tick,
    } = &run.cavern;
    let pose = match (player.motion, state.controls) {
        (
            Motion::Grounded,
            Controls {
                drift: Drift::Still,
                ..
            },
        ) => Pose::Stand,
        (
            Motion::Grounded,
            Controls {
                drift: Drift::Left | Drift::Right,
                ..
            },
        ) => Pose::Walk,
        (Motion::Jumping { .. } | Motion::Hopping { .. } | Motion::Falling { .. }, _) => Pose::Air,
    };
    Scene {
        level: run.level,
        level_count: state.levels.len(),
        name: level.name.clone(),
        theme: level.theme,
        culture: level.culture,
        space: level.space,
        depths: (0..ROWS).map(|row| level.space.depth_of_row(row)).collect(),
        tiles: tiles.iter().copied().map(tile_code).collect(),
        items: items.clone(),
        exit: ExitView {
            x: level.exit.x,
            y: level.exit.y,
            lock: if items.is_empty() {
                Lock::Open
            } else {
                Lock::Locked
            },
        },
        player: PlayerView {
            x: player.pos.x,
            y: player.pos.y,
            depth: player.depth,
            ground: ground_under(tiles, player),
            facing: player.facing,
            pose,
        },
        guardians: guardians
            .iter()
            .map(|g| {
                let Point { x, y } = guardian_pos(g);
                let facing = match g.way {
                    Way::Forward => Dir::Right,
                    Way::Back => Dir::Left,
                };
                GuardianView {
                    x,
                    y,
                    depth: guardian_depth(level.space, g),
                    look: g.look,
                    facing,
                }
            })
            .collect(),
        levers: level.levers.clone(),
        latch: match latch {
            Latch::Shut => LatchView::Shut,
            Latch::Open { ticks_left } => LatchView::Open {
                left: *ticks_left as f32 / LATCH_TICKS as f32,
            },
        },
        charges: charges
            .iter()
            .map(|c| match *c {
                Charge::Stowed(Point { x, y }) => ChargeView::Stowed { x, y },
                Charge::Carried => ChargeView::Carried,
                Charge::Lit { at, fuse } => ChargeView::Lit {
                    x: at.x,
                    y: at.y,
                    fuse: fuse as f32 / FUSE_TICKS as f32,
                },
            })
            .collect(),
        air: *air,
        air_max: level.air,
        score: run.score,
        lives: run.lives,
        tick: *tick,
    }
}
