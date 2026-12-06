//! Pure movement and collision rules. Nothing here knows about phases, score or lives.

use std::cmp::Ordering;
use std::ops::ControlFlow;

use crate::model::{
    Button, COLS, CRUMBLE_LIFE, Controls, Dir, Drift, FALL_SPEED, FATAL_DROP, Guardian, JUMP_ARC,
    JUMP_FALL_CREDIT, Motion, PLAYER_H, PLAYER_W, Patrol, Player, Point, ROWS, TILE, Tile, Way,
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
    cells(pos.x, pos.y, PLAYER_W, PLAYER_H).any(|(c, r)| tile_at(tiles, c, r) == Tile::Wall)
}

fn conveyor_under(tiles: &[Tile], pos: Point) -> Option<Dir> {
    under_feet(tiles, pos).find_map(|(_, _, t)| match t {
        Tile::Conveyor(dir) => Some(dir),
        Tile::Empty | Tile::Floor | Tile::Wall | Tile::Crumble { .. } | Tile::Hazard => None,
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

pub fn touches_hazard(tiles: &[Tile], p: &Player) -> bool {
    let r = player_rect(p).inset(1);
    cells(r.x, r.y, r.w, r.h).any(|(c, row)| tile_at(tiles, c, row) == Tile::Hazard)
}

// ── Player ──────────────────────────────────────────────────────────────────

/// What happened to the player during one step, besides moving.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome {
    Moved,
    Jumped,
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

    match controls.jump {
        Button::Held => {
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
        Button::Released => {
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

pub fn hits_guardian(player: &Player, guardians: &[Guardian]) -> bool {
    let p = player_rect(player).inset(1);
    guardians
        .iter()
        .any(|g| guardian_rect(g).inset(1).overlaps(p))
}
