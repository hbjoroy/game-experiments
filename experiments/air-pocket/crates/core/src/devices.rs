//! Things in a cavern that react to the player: levers and gates on a timed latch, and dynamite.

use crate::model::{
    BLAST_REACH, Charge, Controls, Door, Effect, FUSE_TICKS, Guardian, LATCH_TICKS, Latch, Motion,
    Player, Point, Space, TICKS_PER_SECOND, TILE, Tile,
};
use crate::physics::{Rect, cells_of, guardian_rect, player_rect, tile_at, within_reach};

pub const fn tile_rect(p: Point) -> Rect {
    Rect {
        x: p.x,
        y: p.y,
        w: TILE,
        h: TILE,
    }
    .inset(1)
}

// ── Levers and gates ────────────────────────────────────────────────────────

fn touches_lever(space: Space, levers: &[Point], player: &Player) -> bool {
    levers.iter().any(|&lever| {
        tile_rect(lever).overlaps(player_rect(player))
            && within_reach(space.depth_of_row(lever.y / TILE), player.depth)
    })
}

fn set_gates(tiles: Vec<Tile>, door: Door) -> Vec<Tile> {
    tiles
        .into_iter()
        .map(|t| match t {
            Tile::Gate(_) => Tile::Gate(door),
            other => other,
        })
        .collect()
}

fn overlaps_tile(tiles: &[Tile], rect: Rect, wanted: fn(Tile) -> bool) -> bool {
    cells_of(rect).any(|(col, row)| wanted(tile_at(tiles, col, row)))
}

/// Once a second, then four times a second for the last two.
fn latch_tick(left: u32) -> Option<Effect> {
    let every = if left > 2 * TICKS_PER_SECOND {
        TICKS_PER_SECOND
    } else {
        TICKS_PER_SECOND / 4
    };
    left.is_multiple_of(every)
        .then_some(Effect::LatchTick { left })
}

/// Touching a lever opens every gate; the countdown starts on letting go. A gate waits for whoever
/// is in it.
pub fn step_latch(
    latch: Latch,
    tiles: Vec<Tile>,
    space: Space,
    levers: &[Point],
    player: &Player,
) -> (Latch, Vec<Tile>, Option<Effect>) {
    let full = Latch::Open {
        ticks_left: LATCH_TICKS,
    };
    match (touches_lever(space, levers, player), latch) {
        (true, Latch::Shut) => (
            full,
            set_gates(tiles, Door::Open),
            Some(Effect::GatesOpened),
        ),
        (true, Latch::Open { .. }) => (full, tiles, None),
        (false, Latch::Shut) => (latch, tiles, None),
        (false, Latch::Open { ticks_left: 0 | 1 }) => {
            let in_the_way =
                overlaps_tile(&tiles, player_rect(player), |t| matches!(t, Tile::Gate(_)));
            if in_the_way {
                (latch, tiles, None)
            } else {
                let shut = set_gates(tiles, Door::Shut);
                (Latch::Shut, shut, Some(Effect::GatesShut))
            }
        }
        (false, Latch::Open { ticks_left }) => {
            let ticks_left = ticks_left - 1;
            (Latch::Open { ticks_left }, tiles, latch_tick(ticks_left))
        }
    }
}

// ── Dynamite ────────────────────────────────────────────────────────────────

/// Everything a blast at `at` reaches: wide, but no higher than a player, so a catwalk up is safe.
pub const fn blast_rect(at: Point) -> Rect {
    Rect {
        x: at.x + TILE / 2 - BLAST_REACH,
        y: at.y - TILE - 6,
        w: 2 * BLAST_REACH,
        h: 2 * TILE + 6,
    }
}

fn pushes_rubble(tiles: &[Tile], player: &Player, controls: Controls) -> bool {
    let body = player_rect(player);
    let ahead = Rect {
        x: body.x + controls.drift.dx(),
        ..body
    };
    player.motion == Motion::Grounded && overlaps_tile(tiles, ahead, |t| t == Tile::Rubble)
}

/// One tick for one stick of dynamite: what becomes of it, and what to tell the world.
fn step_charge(
    charge: Charge,
    tiles: &[Tile],
    player: &Player,
    controls: Controls,
) -> (Option<Charge>, Option<Effect>) {
    match charge {
        Charge::Stowed(at) if tile_rect(at).overlaps(player_rect(player)) => {
            (Some(Charge::Carried), Some(Effect::ChargeTaken))
        }
        Charge::Carried if pushes_rubble(tiles, player, controls) => {
            let at = Point {
                y: player.pos.y + TILE,
                ..player.pos
            };
            let lit = Charge::Lit {
                at,
                fuse: FUSE_TICKS,
            };
            (Some(lit), Some(Effect::FuseLit))
        }
        Charge::Lit { at, fuse: 0 } => (None, Some(Effect::Blast { at })),
        Charge::Lit { at, fuse } => (Some(Charge::Lit { at, fuse: fuse - 1 }), None),
        Charge::Stowed(_) | Charge::Carried => (Some(charge), None),
    }
}

pub fn step_charges(
    charges: Vec<Charge>,
    tiles: &[Tile],
    player: &Player,
    controls: Controls,
) -> (Vec<Charge>, Vec<Effect>) {
    let (charges, effects): (Vec<_>, Vec<_>) = charges
        .into_iter()
        .map(|c| step_charge(c, tiles, player, controls))
        .unzip();
    (
        charges.into_iter().flatten().collect(),
        effects.into_iter().flatten().collect(),
    )
}

/// What this tick's effects blew up.
pub fn blasts(effects: &[Effect]) -> Vec<Rect> {
    effects
        .iter()
        .filter_map(|e| match e {
            Effect::Blast { at } => Some(blast_rect(*at)),
            _ => None,
        })
        .collect()
}

pub fn in_blast(blasts: &[Rect], rect: Rect) -> bool {
    blasts.iter().any(|b| b.overlaps(rect))
}

pub fn clear_rubble(tiles: Vec<Tile>, blasts: &[Rect]) -> Vec<Tile> {
    if blasts.is_empty() {
        return tiles;
    }
    let blown: Vec<(i32, i32)> = blasts.iter().copied().flat_map(cells_of).collect();
    let gone = |i: usize| {
        let (col, row) = (i as i32 % crate::model::COLS, i as i32 / crate::model::COLS);
        blown.contains(&(col, row))
    };
    tiles
        .into_iter()
        .enumerate()
        .map(|(i, t)| match t {
            Tile::Rubble if gone(i) => Tile::Empty,
            other => other,
        })
        .collect()
}

pub fn clear_guardians(guardians: Vec<Guardian>, blasts: &[Rect]) -> Vec<Guardian> {
    guardians
        .into_iter()
        .filter(|g| !in_blast(blasts, guardian_rect(g)))
        .collect()
}
