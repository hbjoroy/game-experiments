//! Pure movement and collision rules. Nothing here knows about phases, score or lives.

use std::cmp::Ordering;
use std::ops::ControlFlow;

use crate::model::{
    Button, COLS, CRUMBLE_LIFE, Controls, DEPTH_REACH, DEPTH_SPEED, Dir, Drift, FALL_SPEED,
    FATAL_DROP, Guardian, HOP_ARC, JUMP_ARC, JUMP_FALL_CREDIT, Motion, PLAYER_H, PLAYER_W, Patrol,
    Player, Point, ROWS, Space, TILE, Tile, Way,
};

// ── Tile queries ────────────────────────────────────────────────────────────

/// Outside the map counts as wall, so nothing ever leaves the cavern.
pub fn tile_at(tiles: &[Tile], col: i32, row: i32) -> Tile {
    if (0..COLS).contains(&col) && (0..ROWS).contains(&row) {
        tiles
            .get((row * COLS + col) as usize)
            .copied()
            .unwrap_or(Tile::Wall)
    } else {
        Tile::Wall
    }
}

fn span(start: i32, len: i32) -> std::ops::RangeInclusive<i32> {
    start.div_euclid(TILE)..=(start + len - 1).div_euclid(TILE)
}

/// Every (col, row) a box overlaps.
fn cells(x: i32, y: i32, w: i32, h: i32) -> impl Iterator<Item = (i32, i32)> {
    span(y, h).flat_map(move |row| span(x, w).map(move |col| (col, row)))
}

pub fn cells_of(r: Rect) -> impl Iterator<Item = (i32, i32)> {
    cells(r.x, r.y, r.w, r.h)
}

/// Tiles directly under the feet of a player at `pos`, if the feet are exactly on a tile boundary.
fn under_feet(tiles: &[Tile], pos: Point) -> impl Iterator<Item = (i32, i32, Tile)> + '_ {
    let feet = pos.y + PLAYER_H;
    let row = (feet % TILE == 0).then_some(feet / TILE);
    row.into_iter().flat_map(move |row| {
        span(pos.x, PLAYER_W).map(move |col| (col, row, tile_at(tiles, col, row)))
    })
}

pub fn is_supported(tiles: &[Tile], pos: Point) -> bool {
    under_feet(tiles, pos).any(|(_, _, t)| t.is_standable())
}

fn hits_wall(tiles: &[Tile], pos: Point) -> bool {
    cells(pos.x, pos.y, PLAYER_W, PLAYER_H).any(|(c, r)| tile_at(tiles, c, r).is_solid())
}

/// Standing on nothing but catwalk, so there is a front edge to hop off.
fn on_catwalk(tiles: &[Tile], pos: Point) -> bool {
    is_supported(tiles, pos) && under_feet(tiles, pos).all(|(_, _, t)| !t.is_solid())
}

/// The first row at or below map row `from` that would hold a player at `x`.
fn floor_below(tiles: &[Tile], x: i32, from: i32) -> Option<i32> {
    (from..ROWS).find(|&row| span(x, PLAYER_W).any(|col| tile_at(tiles, col, row).is_standable()))
}

/// The row under the feet, or the next one down when they are between two.
const fn feet_row(y: i32) -> i32 {
    (y + PLAYER_H + TILE - 1).div_euclid(TILE)
}

/// The top of what the player stands on or is above: where the shadow falls.
pub fn ground_under(tiles: &[Tile], player: &Player) -> i32 {
    let from = match player.motion {
        Motion::Hopping { from_y, .. } => feet_row(from_y) + 1,
        Motion::Grounded | Motion::Jumping { .. } | Motion::Falling { .. } => {
            feet_row(player.pos.y)
        }
    };
    floor_below(tiles, player.pos.x, from).unwrap_or(ROWS - 1) * TILE
}

/// Move in or out of the screen towards the catwalk the player is over. A jump stays in front of a
/// higher catwalk until the feet are above it, and does not lean out over a gap on the way.
pub fn settle_depth(space: Space, tiles: &[Tile], player: Player) -> Player {
    let ground = ground_under(tiles, &player);
    let target = match player.motion {
        Motion::Jumping { take_off_y, .. } if ground > take_off_y + PLAYER_H => player.depth,
        Motion::Grounded
        | Motion::Jumping { .. }
        | Motion::Hopping { .. }
        | Motion::Falling { .. } => space.depth_of_row(ground / TILE),
    };
    Player {
        depth: player.depth + (target - player.depth).clamp(-DEPTH_SPEED, DEPTH_SPEED),
        ..player
    }
}

pub const fn within_reach(a: i32, b: i32) -> bool {
    (a - b).abs() < DEPTH_REACH
}

fn conveyor_under(tiles: &[Tile], pos: Point) -> Option<Dir> {
    under_feet(tiles, pos).find_map(|(_, _, t)| match t {
        Tile::Conveyor(dir) => Some(dir),
        Tile::Empty
        | Tile::Floor
        | Tile::Wall
        | Tile::Crumble { .. }
        | Tile::Hazard
        | Tile::Rubble
        | Tile::Gate(_) => None,
    })
}

// ── Boxes ───────────────────────────────────────────────────────────────────

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: i32,
    pub h: i32,
}

impl Rect {
    pub const fn overlaps(self, other: Rect) -> bool {
        self.x < other.x + other.w
            && other.x < self.x + self.w
            && self.y < other.y + other.h
            && other.y < self.y + self.h
    }

    /// Shrink by `n` pixels on every side: makes collisions feel fair.
    #[must_use]
    pub const fn inset(self, n: i32) -> Rect {
        Rect {
            x: self.x + n,
            y: self.y + n,
            w: self.w - 2 * n,
            h: self.h - 2 * n,
        }
    }
}

pub const fn player_rect(p: &Player) -> Rect {
    Rect {
        x: p.pos.x,
        y: p.pos.y,
        w: PLAYER_W,
        h: PLAYER_H,
    }
}

pub fn touches_hazard(space: Space, tiles: &[Tile], p: &Player) -> bool {
    let r = player_rect(p).inset(1);
    cells(r.x, r.y, r.w, r.h).any(|(c, row)| {
        tile_at(tiles, c, row) == Tile::Hazard && within_reach(space.depth_of_row(row), p.depth)
    })
}

// ── Player ──────────────────────────────────────────────────────────────────

/// What happened to the player during one step, besides moving.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome {
    Moved,
    Jumped,
    Hopped,
    FatalFall,
}

/// Where a downward move ended.
enum Descent {
    Landed(i32),
    Airborne(i32),
}

/// Move down up to `dy` pixels, stopping on the first standable surface.
fn descend(tiles: &[Tile], x: i32, y: i32, dy: i32) -> Descent {
    let support = |y| is_supported(tiles, Point { x, y });
    match (0..dy).try_fold(y, |y, _| {
        if support(y) {
            ControlFlow::Break(y)
        } else {
            ControlFlow::Continue(y + 1)
        }
    }) {
        ControlFlow::Break(y) => Descent::Landed(y),
        ControlFlow::Continue(y) if support(y) => Descent::Landed(y),
        ControlFlow::Continue(y) => Descent::Airborne(y),
    }
}

/// Move up to `dy` pixels upwards (`dy > 0`); stops below a wall. Returns the new y and whether we bumped.
fn ascend(tiles: &[Tile], x: i32, y: i32, dy: i32) -> (i32, Bump) {
    match (0..dy).try_fold(y, |y, _| {
        if hits_wall(tiles, Point { x, y: y - 1 }) {
            ControlFlow::Break(y)
        } else {
            ControlFlow::Continue(y - 1)
        }
    }) {
        ControlFlow::Break(y) => (y, Bump::Head),
        ControlFlow::Continue(y) => (y, Bump::Clear),
    }
}

enum Bump {
    Clear,
    Head,
}

fn slide(tiles: &[Tile], pos: Point, dx: i32) -> Point {
    let moved = Point {
        x: pos.x + dx,
        ..pos
    };
    if dx == 0 || hits_wall(tiles, moved) {
        pos
    } else {
        moved
    }
}

/// Touch down at `y`; the fall is measured from `fall_ref_y`.
fn land(player: Player, y: i32, fall_ref_y: i32) -> (Player, Outcome) {
    let landed = Player {
        pos: Point { y, ..player.pos },
        motion: Motion::Grounded,
        ..player
    };
    let outcome = if y - fall_ref_y >= FATAL_DROP {
        Outcome::FatalFall
    } else {
        Outcome::Moved
    };
    (landed, outcome)
}

fn facing(current: Dir, drift: Drift) -> Dir {
    drift.dir().unwrap_or(current)
}

/// Advance the player by one tick.
pub fn step_player(tiles: &[Tile], player: Player, controls: Controls) -> (Player, Outcome) {
    match player.motion {
        Motion::Grounded => step_grounded(tiles, player, controls),
        Motion::Jumping {
            drift,
            frame,
            take_off_y,
        } => step_jump(tiles, player, drift, frame, take_off_y),
        Motion::Hopping { frame, from_y } => step_hop(tiles, player, frame, from_y),
        Motion::Falling { from_y } => step_fall(tiles, player, from_y),
    }
}

fn step_grounded(tiles: &[Tile], player: Player, controls: Controls) -> (Player, Outcome) {
    let belt = conveyor_under(tiles, player.pos);
    // On a belt you are carried; pushing against it only holds you in place.
    let walk = match belt {
        Some(dir) if controls.drift == Drift::from_dir(dir.opposite()) => Drift::Still,
        Some(dir) => Drift::from_dir(dir),
        None => controls.drift,
    };
    let facing = facing(player.facing, controls.drift);

    match (controls.jump, controls.hop) {
        (Button::Released, Button::Held) if on_catwalk(tiles, player.pos) => {
            let from_y = player.pos.y;
            let (next, _) = step_hop(tiles, Player { facing, ..player }, 0, from_y);
            (next, Outcome::Hopped)
        }
        (Button::Held, _) => {
            let drift = match (controls.drift, belt) {
                (Drift::Still, Some(dir)) => Drift::from_dir(dir),
                (drift, _) => drift,
            };
            let jumping = Player {
                facing,
                motion: Motion::Jumping {
                    drift,
                    frame: 0,
                    take_off_y: player.pos.y,
                },
                ..player
            };
            let (next, outcome) = step_player(tiles, jumping, Controls::default());
            (
                next,
                if outcome == Outcome::Moved {
                    Outcome::Jumped
                } else {
                    outcome
                },
            )
        }
        (Button::Released, _) => {
            let pos = slide(tiles, player.pos, walk.dx());
            let motion = if is_supported(tiles, pos) {
                Motion::Grounded
            } else {
                Motion::Falling { from_y: pos.y }
            };
            (
                Player {
                    pos,
                    facing,
                    motion,
                    ..player
                },
                Outcome::Moved,
            )
        }
    }
}

fn step_jump(
    tiles: &[Tile],
    player: Player,
    drift: Drift,
    frame: u8,
    take_off_y: i32,
) -> (Player, Outcome) {
    let Some(&dy) = JUMP_ARC.get(usize::from(frame)) else {
        return step_fall(
            tiles,
            Player {
                motion: Motion::Falling {
                    from_y: take_off_y - JUMP_FALL_CREDIT,
                },
                ..player
            },
            take_off_y - JUMP_FALL_CREDIT,
        );
    };
    let pos = slide(tiles, player.pos, drift.dx());
    let next_frame = Motion::Jumping {
        drift,
        frame: frame + 1,
        take_off_y,
    };

    match dy.cmp(&0) {
        Ordering::Less => match ascend(tiles, pos.x, pos.y, -dy) {
            (y, Bump::Clear) => (
                Player {
                    pos: Point { y, ..pos },
                    motion: Motion::Jumping {
                        drift,
                        frame: frame + 1,
                        take_off_y,
                    },
                    ..player
                },
                Outcome::Moved,
            ),
            (y, Bump::Head) => (
                Player {
                    pos: Point { y, ..pos },
                    motion: Motion::Falling { from_y: y },
                    ..player
                },
                Outcome::Moved,
            ),
        },
        Ordering::Equal => (
            Player {
                pos,
                motion: next_frame,
                ..player
            },
            Outcome::Moved,
        ),
        Ordering::Greater => match descend(tiles, pos.x, pos.y, dy) {
            Descent::Landed(y) => land(Player { pos, ..player }, y, take_off_y - JUMP_FALL_CREDIT),
            Descent::Airborne(y) => (
                Player {
                    pos: Point { y, ..pos },
                    motion: next_frame,
                    ..player
                },
                Outcome::Moved,
            ),
        },
    }
}

/// Straight up and over the front edge. The catwalk left behind does not catch the player again.
fn step_hop(tiles: &[Tile], player: Player, frame: u8, from_y: i32) -> (Player, Outcome) {
    let Some(&dy) = HOP_ARC.get(usize::from(frame)) else {
        return step_fall(tiles, player, from_y);
    };
    let Point { x, y } = player.pos;
    let airborne = |y| {
        (
            Player {
                pos: Point { x, y },
                motion: Motion::Hopping {
                    frame: frame + 1,
                    from_y,
                },
                ..player
            },
            Outcome::Moved,
        )
    };
    if dy <= 0 {
        airborne(ascend(tiles, x, y, -dy).0)
    } else if y + dy <= from_y {
        airborne(y + dy)
    } else {
        let start = y.max(from_y + 1);
        match descend(tiles, x, start, y + dy - start) {
            Descent::Landed(y) => land(player, y, from_y),
            Descent::Airborne(y) => airborne(y),
        }
    }
}

fn step_fall(tiles: &[Tile], player: Player, from_y: i32) -> (Player, Outcome) {
    match descend(tiles, player.pos.x, player.pos.y, FALL_SPEED) {
        Descent::Landed(y) => land(player, y, from_y),
        Descent::Airborne(y) => (
            Player {
                pos: Point { y, ..player.pos },
                motion: Motion::Falling { from_y },
                ..player
            },
            Outcome::Moved,
        ),
    }
}

// ── Crumbling floors ────────────────────────────────────────────────────────

/// Wear down every crumbling tile the (grounded) player stands on; worn-out tiles vanish.
pub fn wear_floor(tiles: Vec<Tile>, player: &Player) -> Vec<Tile> {
    if player.motion != Motion::Grounded {
        return tiles;
    }
    let worn: Vec<usize> = under_feet(&tiles, player.pos)
        .filter(|(_, _, t)| matches!(t, Tile::Crumble { .. }))
        .map(|(c, r, _)| (r * COLS + c) as usize)
        .collect();
    tiles
        .into_iter()
        .enumerate()
        .map(|(i, t)| match t {
            Tile::Crumble { wear } if worn.contains(&i) => {
                if wear + 1 >= CRUMBLE_LIFE {
                    Tile::Empty
                } else {
                    Tile::Crumble { wear: wear + 1 }
                }
            }
            other => other,
        })
        .collect()
}

// ── Guardians ───────────────────────────────────────────────────────────────

pub fn step_guardian(g: Guardian, tick: u32) -> Guardian {
    if !tick.is_multiple_of(u32::from(g.period.max(1))) {
        return g;
    }
    let (min, max) = match g.patrol {
        Patrol::Horizontal { min, max, .. } | Patrol::Vertical { min, max, .. } => (min, max),
    };
    let way = match g.way {
        Way::Forward if g.at >= max => Way::Back,
        Way::Back if g.at <= min => Way::Forward,
        way => way,
    };
    let at = match way {
        Way::Forward => g.at + 1,
        Way::Back => g.at - 1,
    };
    Guardian {
        at: at.clamp(min, max),
        way,
        ..g
    }
}

pub const fn guardian_pos(g: &Guardian) -> Point {
    match g.patrol {
        Patrol::Horizontal { y, .. } => Point { x: g.at, y },
        Patrol::Vertical { x, .. } => Point { x, y: g.at },
    }
}

pub const fn guardian_rect(g: &Guardian) -> Rect {
    let Point { x, y } = guardian_pos(g);
    let (w, h) = g.look.size();
    Rect { x, y, w, h }
}

/// Walkers are on their catwalk; flyers cross from terrace to terrace.
pub const fn guardian_depth(space: Space, g: &Guardian) -> i32 {
    let Rect { y, h, .. } = guardian_rect(g);
    match g.patrol {
        Patrol::Horizontal { .. } => space.depth_of_row((y + h) / TILE),
        Patrol::Vertical { .. } => space.depth_of_flight(y + h),
    }
}

pub fn hits_guardian(space: Space, player: &Player, guardians: &[Guardian]) -> bool {
    let p = player_rect(player).inset(1);
    guardians.iter().any(|g| {
        guardian_rect(g).inset(1).overlaps(p)
            && within_reach(guardian_depth(space, g), player.depth)
    })
}
