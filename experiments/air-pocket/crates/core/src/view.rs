//! A render-friendly, serialisable projection of [`State`] for the shells.
//!
//! Everything a renderer needs, nothing it doesn't (no internal motion state), and only
//! types that cross the wasm boundary cleanly (no `u64`).

use serde::Serialize;

use crate::devices::gone_off;
use crate::level::{Culture, Level, Theme};
use crate::model::{
    BLOW_FROM, BLOW_UNTIL, Blow, Breath, CRUMBLE_LIFE, CRUMBLE_STAGES, Cavern, Charge, Controls,
    Cord, Crane, Dir, Door, Drift, Engine, FUSE_TICKS, HAMMER_DOWN, HAMMER_FALL, HAMMER_RISE,
    HAMMER_WARN, Hammer, LATCH_TICKS, Latch, Ledge, Look, Motion, PLAYER_H, PLAYER_W, Phase,
    Player, Point, RUNG_W, Run, SHIFT_TICKS, STROKE, SWELL_FROM, Space, State, Tile, VOLLEY_TICKS,
    Way, Works,
};
use crate::physics::{Ground, ground_under, guardian_depth, guardian_pos};

const UP_TICKS: u32 = SHIFT_TICKS - HAMMER_DOWN - HAMMER_RISE - HAMMER_WARN;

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
    /// How many columns and rows of tiles there are.
    pub cols: i32,
    pub rows: i32,
    /// Distance into the screen of what is in each map row, in pixels. All 0 in a flat cavern.
    pub depths: Vec<i32>,
    /// Row-major tile codes, see [`tile_code`].
    pub tiles: Vec<u8>,
    pub items: Vec<Point>,
    pub exit: ExitView,
    pub player: PlayerView,
    pub guardians: Vec<GuardianView>,
    pub levers: Vec<Point>,
    pub works: Works,
    pub latch: LatchView,
    pub charges: Vec<ChargeView>,
    pub powder: PowderView,
    pub breath: BreathView,
    pub crane: CraneView,
    pub engine: EngineView,
    pub hammers: Vec<HammerView>,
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

/// Powder barrels in the order in which they go off, and what is left of them.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum PowderView {
    None,
    Laid {
        plunger: Point,
        kegs: Vec<Point>,
        cord: CordView,
    },
}

/// `gone` barrels have gone off, and the spark has come `spark` (0 to 1) of the way to the next.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum CordView {
    Whole,
    Burning { gone: usize, spark: f32 },
    Burnt,
}

/// What the horns are doing; `done` goes from 0 to 1.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum BreathView {
    Rest,
    Swell { done: f32 },
    Blow { done: f32 },
}

/// The bucket's left edge and the top of its floor, how far it moved this tick, and its route.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind")]
pub enum CraneView {
    None,
    Running {
        x: i32,
        y: i32,
        dx: i32,
        min: i32,
        max: i32,
    },
}

/// The man engine. The left rod's steps go from `bottom` up, `raised` pixels (0 to `stroke`) higher than
/// when it is down, and `stroke` apart; the right rod's are as much lower than when it is up.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum EngineView {
    None,
    Running {
        x: i32,
        top: i32,
        bottom: i32,
        /// Width of a step.
        wide: i32,
        stroke: i32,
        raised: f32,
        /// Which way the left rod goes next, or is going.
        left: Going,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Going {
    Up,
    Down,
}

/// A steam hammer: the left edge of its head, the floor it strikes, and how high above that the head is.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct HammerView {
    pub x: i32,
    pub y: i32,
    pub lift: i32,
    pub blow: BlowView,
}

/// What it is doing; `done` goes from 0 to 1.
#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
#[serde(tag = "kind")]
pub enum BlowView {
    Down { done: f32 },
    Rise { done: f32 },
    Up { done: f32 },
    Warn { done: f32 },
    Fall { done: f32 },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Pose {
    Stand,
    Walk,
    Air,
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize)]
pub struct PlayerView {
    pub x: i32,
    pub y: i32,
    /// How much further down than `y` a step of the man engine really holds the player, in part of a
    /// pixel: the rules count whole pixels, and it moves slowly enough to see those.
    pub sway: f32,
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
/// `6` rubble, `7` gate, shut, `16` gate, open, `17` horn, `18` molten metal, `19` ice, `20` cylinder,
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
        Tile::Horn => 17,
        Tile::Molten => 18,
        Tile::Ice => 19,
        Tile::Cylinder => 20,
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

fn breath_view(tick: u32) -> BreathView {
    match Breath::at(tick) {
        Breath::Rest => BreathView::Rest,
        Breath::Swell(t) => BreathView::Swell {
            done: t as f32 / (BLOW_FROM - SWELL_FROM) as f32,
        },
        Breath::Blow(t) => BreathView::Blow {
            done: t as f32 / (BLOW_UNTIL - BLOW_FROM) as f32,
        },
    }
}

fn crane_view(crane: Crane, tick: u32) -> CraneView {
    let Ledge { x, y, dx, .. } = crane.bucket(tick);
    let Crane { min, max, .. } = crane;
    CraneView::Running { x, y, dx, min, max }
}

fn engine_view(Engine { x, top, bottom }: Engine, tick: u32) -> EngineView {
    EngineView::Running {
        x,
        top,
        bottom,
        wide: RUNG_W,
        stroke: STROKE,
        raised: Engine::raised(tick),
        left: if Engine::left_goes_up(tick) {
            Going::Up
        } else {
            Going::Down
        },
    }
}

/// See [`PlayerView::sway`].
fn sway(engine: Option<Engine>, tick: u32, feet: Point) -> f32 {
    let off = Engine::lift(tick) as f32 - Engine::raised(tick);
    let middle = feet.x + PLAYER_W / 2;
    engine
        .and_then(|engine| {
            engine
                .steps(tick)
                .find(|s| s.y == feet.y && (s.x..s.x + s.w).contains(&middle))
                .map(|s| if s.x == engine.x { off } else { -off })
        })
        .unwrap_or_default()
}

fn hammer_view(hammer: Hammer, tick: u32) -> HammerView {
    let done = |t: u32, of: u32| t as f32 / of as f32;
    let blow = match hammer.blow(tick) {
        Blow::Down(t) => BlowView::Down {
            done: done(t, HAMMER_DOWN),
        },
        Blow::Rise(t) => BlowView::Rise {
            done: done(t, HAMMER_RISE),
        },
        Blow::Up(t) => BlowView::Up {
            done: done(t, UP_TICKS),
        },
        Blow::Warn(t) => BlowView::Warn {
            done: done(t, HAMMER_WARN - HAMMER_FALL),
        },
        Blow::Fall(t) => BlowView::Fall {
            done: done(t, HAMMER_FALL),
        },
    };
    HammerView {
        x: hammer.x,
        y: hammer.floor,
        lift: hammer.lift(tick),
        blow,
    }
}

fn powder_view(level: &Level, cord: Cord, tick: u32) -> PowderView {
    let cord = match cord {
        Cord::Whole => CordView::Whole,
        Cord::Burning { lit, first } => {
            let gone = gone_off(first, tick);
            let (done, all) = if gone == 0 {
                (tick - lit, first - lit)
            } else {
                ((tick - first) % VOLLEY_TICKS, VOLLEY_TICKS)
            };
            let spark = done as f32 / all as f32;
            CordView::Burning { gone, spark }
        }
        Cord::Burnt => CordView::Burnt,
    };
    level
        .powder
        .as_ref()
        .map_or(PowderView::None, |powder| PowderView::Laid {
            plunger: powder.plunger,
            kegs: powder.kegs.clone(),
            cord,
        })
}

fn pose(motion: Motion, controls: Controls) -> Pose {
    match (motion, controls) {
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
    }
}

fn player_view(state: &State, level: &Level, cavern: &Cavern) -> PlayerView {
    let Cavern { player, tick, .. } = cavern;
    let Player {
        pos,
        depth,
        facing,
        motion,
    } = *player;
    let sway = match motion {
        Motion::Grounded => {
            let y = pos.y + PLAYER_H;
            sway(level.engine, *tick, Point { y, ..pos })
        }
        Motion::Jumping { .. } | Motion::Hopping { .. } | Motion::Falling { .. } => 0.0,
    };
    PlayerView {
        x: pos.x,
        y: pos.y,
        sway,
        depth,
        ground: ground_under(Ground::at(level, &cavern.tiles, *tick), player),
        facing,
        pose: pose(motion, state.controls),
    }
}

fn scene(state: &State, run: &Run) -> Scene {
    let level = &state.levels[run.level];
    let Cavern {
        tiles,
        items,
        guardians,
        latch,
        charges,
        cord,
        air,
        tick,
        player: _,
    } = &run.cavern;
    Scene {
        level: run.level,
        level_count: state.levels.len(),
        name: level.name.clone(),
        theme: level.theme,
        culture: level.culture,
        space: level.space,
        cols: level.space.cols(),
        rows: level.space.rows(),
        depths: (0..level.space.rows())
            .map(|row| level.space.depth_of_row(row))
            .collect(),
        tiles: tiles.iter().map(tile_code).collect(),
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
        player: player_view(state, level, &run.cavern),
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
        works: level.works,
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
        powder: powder_view(level, *cord, *tick),
        breath: breath_view(*tick),
        crane: level
            .crane
            .map_or(CraneView::None, |c| crane_view(c, *tick)),
        engine: level
            .engine
            .map_or(EngineView::None, |e| engine_view(e, *tick)),
        hammers: level
            .hammers
            .iter()
            .map(|&h| hammer_view(h, *tick))
            .collect(),
        air: *air,
        air_max: level.air,
        score: run.score,
        lives: run.lives,
        tick: *tick,
    }
}
