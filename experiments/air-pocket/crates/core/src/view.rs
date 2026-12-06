//! A render-friendly, serialisable projection of [`State`] for the shells.
//!
//! Everything a renderer needs, nothing it doesn't (no internal motion state), and only
//! types that cross the wasm boundary cleanly (no `u64`).

use serde::Serialize;

use crate::level::Theme;
use crate::model::{
    CRUMBLE_LIFE, CRUMBLE_STAGES, Cavern, Controls, Dir, Drift, Look, Motion, Phase, Point, Run,
    State, Tile, Way,
};
use crate::physics::guardian_pos;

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
    /// Row-major tile codes, see [`tile_code`].
    pub tiles: Vec<u8>,
    pub items: Vec<Point>,
    pub exit: ExitView,
    pub player: PlayerView,
    pub guardians: Vec<GuardianView>,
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
    pub facing: Dir,
    pub pose: Pose,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct GuardianView {
    pub x: i32,
    pub y: i32,
    pub look: Look,
    pub facing: Dir,
}

/// Compact tile encoding for renderers:
/// `0` empty, `1` floor, `2` wall, `3` conveyor ←, `4` conveyor →, `5` hazard,
/// `8..=15` crumbling floor at wear stage `code - 8` (8 = intact).
pub fn tile_code(tile: Tile) -> u8 {
    match tile {
        Tile::Empty => 0,
        Tile::Floor => 1,
        Tile::Wall => 2,
        Tile::Conveyor(Dir::Left) => 3,
        Tile::Conveyor(Dir::Right) => 4,
        Tile::Hazard => 5,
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
        (Motion::Jumping { .. } | Motion::Falling { .. }, _) => Pose::Air,
    };
    Scene {
        level: run.level,
        level_count: state.levels.len(),
        name: level.name.clone(),
        theme: level.theme,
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
                    look: g.look,
                    facing,
                }
            })
            .collect(),
        air: *air,
        air_max: level.air,
        score: run.score,
        lives: run.lives,
        tick: *tick,
    }
}
