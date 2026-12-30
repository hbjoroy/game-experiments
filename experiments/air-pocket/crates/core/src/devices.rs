//! Things in a cavern that react to the player: levers and gates on a timed latch, dynamite,
//! and powder barrels on a cord.

use crate::model::{
    BEAT_TICKS, BLAST_REACH, Blow, CORD_TICKS, Charge, Controls, Cord, Door, Effect, Engine,
    FUSE_TICKS, Grid, Guardian, Hammer, LATCH_TICKS, Latch, Motion, Player, Point, Powder,
    REST_TICKS, SHIFT_TICKS, Space, TICKS_PER_SECOND, TILE, Tile, VOLLEY_TICKS, Works,
};
use crate::physics::{Rect, cells_of, guardian_rect, meet, player_rect};

pub const fn tile_rect(p: Point) -> Rect {
    Rect {
        x: p.x,
        y: p.y,
        w: TILE,
        h: TILE,
    }
    .inset(1)
}

// ── Levers, gates and conveyors ─────────────────────────────────────────────

fn touches_lever(space: Space, levers: &[Point], player: &Player) -> bool {
    levers.iter().any(|&lever| {
        meet(space, tile_rect(lever), player_rect(player))
            && space.within_reach(space.depth_of_row(lever.y / TILE), player.depth)
    })
}

/// Open or shut every gate, or turn every conveyor round.
fn work(tiles: Grid, works: Works, door: Door) -> (Grid, Effect) {
    let worked = tiles.map(|t| match (t, works) {
        (Tile::Gate(_), Works::Gates) => Tile::Gate(door),
        (Tile::Conveyor(dir), Works::Belts) => Tile::Conveyor(dir.opposite()),
        (other, Works::Gates | Works::Belts) => other,
    });
    let effect = match (works, door) {
        (Works::Gates, Door::Open) => Effect::GatesOpened,
        (Works::Gates, Door::Shut) => Effect::GatesShut,
        (Works::Belts, Door::Open) => Effect::BeltsTurned,
        (Works::Belts, Door::Shut) => Effect::BeltsBack,
    };
    (worked, effect)
}

fn overlaps_tile(tiles: &Grid, rect: Rect, wanted: fn(Tile) -> bool) -> bool {
    cells_of(rect).any(|(col, row)| wanted(tiles.at(col, row)))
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

/// Touching a lever opens every gate, or turns every conveyor round; the countdown starts on letting
/// go. A gate waits for whoever is in it.
pub fn step_latch(
    latch: Latch,
    tiles: Grid,
    (levers, works): (&[Point], Works),
    player: &Player,
) -> (Latch, Grid, Option<Effect>) {
    let full = Latch::Open {
        ticks_left: LATCH_TICKS,
    };
    match (touches_lever(tiles.space(), levers, player), latch) {
        (true, Latch::Shut) => {
            let (tiles, effect) = work(tiles, works, Door::Open);
            (full, tiles, Some(effect))
        }
        (true, Latch::Open { .. }) => (full, tiles, None),
        (false, Latch::Shut) => (latch, tiles, None),
        (false, Latch::Open { ticks_left: 0 | 1 }) => {
            let in_the_way =
                overlaps_tile(&tiles, player_rect(player), |t| matches!(t, Tile::Gate(_)));
            if in_the_way {
                (latch, tiles, None)
            } else {
                let (tiles, effect) = work(tiles, works, Door::Shut);
                (Latch::Shut, tiles, Some(effect))
            }
        }
        (false, Latch::Open { ticks_left }) => {
            let ticks_left = ticks_left - 1;
            (Latch::Open { ticks_left }, tiles, latch_tick(ticks_left))
        }
    }
}

// ── Machines ────────────────────────────────────────────────────────────────

/// What the machines of a mine are heard doing at `tick`.
pub fn machines(engine: Option<Engine>, hammers: &[Hammer], tick: u32) -> Vec<Effect> {
    let sets_off = engine.is_some() && tick % SHIFT_TICKS == REST_TICKS;
    let struck = hammers
        .iter()
        .filter(|h| h.blow(tick) == Blow::Down(0))
        .map(|h| Effect::HammerFell {
            at: Point { x: h.x, y: h.floor },
        });
    sets_off
        .then_some(Effect::EngineMoved)
        .into_iter()
        .chain(struck)
        .collect()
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

fn pushes_rubble(tiles: &Grid, player: &Player, controls: Controls) -> bool {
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
    tiles: &Grid,
    player: &Player,
    controls: Controls,
) -> (Option<Charge>, Option<Effect>) {
    match charge {
        Charge::Stowed(at) if meet(tiles.space(), tile_rect(at), player_rect(player)) => {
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
    tiles: &Grid,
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

// ── Powder barrels ──────────────────────────────────────────────────────────

/// How many barrels have gone off by `tick`, if the first does at tick `first`.
pub const fn gone_off(first: u32, tick: u32) -> usize {
    if tick < first {
        0
    } else {
        ((tick - first) / VOLLEY_TICKS) as usize + 1
    }
}

/// The beats on which the next barrel is counted in.
fn cord_tick(first: u32, tick: u32) -> Option<Effect> {
    let next = first + gone_off(first, tick) as u32 * VOLLEY_TICKS;
    let left = next - tick;
    let beats = left / BEAT_TICKS;
    (left.is_multiple_of(BEAT_TICKS) && beats <= 3).then_some(Effect::CordTick { beats })
}

/// Touching the plunger lights the cord. From then on the barrels go off by themselves, on the beat.
pub fn step_cord(
    cord: Cord,
    tick: u32,
    space: Space,
    powder: Option<&Powder>,
    player: &Player,
) -> (Cord, Option<Effect>) {
    let Some(Powder { plunger, kegs }) = powder else {
        return (cord, None);
    };
    match cord {
        Cord::Whole if meet(space, tile_rect(*plunger), player_rect(player)) => {
            let first = (tick + CORD_TICKS).next_multiple_of(VOLLEY_TICKS);
            (Cord::Burning { lit: tick, first }, Some(Effect::CordLit))
        }
        Cord::Burning { first, .. }
            if tick >= first && (tick - first).is_multiple_of(VOLLEY_TICKS) =>
        {
            let gone = gone_off(first, tick);
            let left = if gone < kegs.len() { cord } else { Cord::Burnt };
            (left, kegs.get(gone - 1).map(|&at| Effect::Blast { at }))
        }
        Cord::Burning { first, .. } => (cord, cord_tick(first, tick)),
        Cord::Whole | Cord::Burnt => (cord, None),
    }
}

// ── Blasts ──────────────────────────────────────────────────────────────────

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

pub fn in_blast(space: Space, blasts: &[Rect], rect: Rect) -> bool {
    blasts.iter().any(|&b| meet(space, b, rect))
}

/// Blow up the rubble and the ice that the blasts reach.
pub fn clear_rubble(tiles: Grid, blasts: &[Rect]) -> Grid {
    if blasts.is_empty() {
        return tiles;
    }
    let blown: Vec<(i32, i32)> = blasts.iter().copied().flat_map(cells_of).collect();
    tiles.map_at(&blown, |t| match t {
        Tile::Rubble | Tile::Ice => Tile::Empty,
        other => other,
    })
}

pub fn clear_guardians(space: Space, guardians: Vec<Guardian>, blasts: &[Rect]) -> Vec<Guardian> {
    guardians
        .into_iter()
        .filter(|g| !in_blast(space, blasts, guardian_rect(g)))
        .collect()
}
