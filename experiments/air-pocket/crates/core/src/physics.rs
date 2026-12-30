//! Pure movement and collision rules. Nothing here knows about phases, score or lives.

use std::cmp::Ordering;
use std::ops::ControlFlow;

use crate::level::Level;
use crate::model::{
    BELL_AHEAD, Blow, Breath, Button, CRUMBLE_LIFE, Controls, Crane, DEPTH_SPEED, Dir, Drift,
    Engine, FALL_SPEED, FATAL_DROP, Grid, Guardian, HAMMER_H, HAMMER_W, HOP_ARC, HORN_DEPTH_SPEED,
    Hammer, JUMP_FALL_CREDIT, Ledge, Motion, PLAYER_H, PLAYER_W, Patrol, Player, Point, STEP_UP,
    Space, TILE, Thrust, Tile, Way,
};

// ── What there is to stand on ───────────────────────────────────────────────

/// The cavern at one moment, as far as moving about is concerned.
#[derive(Debug, Clone, Copy)]
pub struct Ground<'a> {
    pub tiles: &'a Grid,
    pub crane: Option<Crane>,
    pub engine: Option<Engine>,
    pub breath: Breath,
    pub tick: u32,
}

impl<'a> Ground<'a> {
    /// Only what is on the map.
    #[cfg(test)]
    pub const fn still(tiles: &'a Grid) -> Self {
        Self {
            tiles,
            crane: None,
            engine: None,
            breath: Breath::Rest,
            tick: 0,
        }
    }

    pub fn at(level: &Level, tiles: &'a Grid, tick: u32) -> Self {
        Self {
            tiles,
            crane: level.crane,
            engine: level.engine,
            breath: Breath::at(tick),
            tick,
        }
    }

    fn bucket(self) -> Option<Ledge> {
        self.crane.map(|crane| crane.bucket(self.tick))
    }

    fn steps(self) -> impl Iterator<Item = Ledge> {
        self.engine
            .into_iter()
            .flat_map(move |engine| engine.steps(self.tick))
    }

    /// Every catwalk that moves.
    fn ledges(self) -> impl Iterator<Item = Ledge> {
        self.bucket().into_iter().chain(self.steps())
    }
}

impl Ledge {
    const fn is_below(self, x: i32) -> bool {
        x < self.x + self.w && self.x < x + PLAYER_W
    }

    /// The same a tick ago.
    const fn before(self) -> Self {
        Self {
            x: self.x - self.dx,
            y: self.y - self.dy,
            ..self
        }
    }

    /// Whether a player at `pos` stands on it.
    const fn holds(self, pos: Point) -> bool {
        pos.y + PLAYER_H == self.y && self.is_below(pos.x)
    }
}

// ── Tile queries ────────────────────────────────────────────────────────────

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
fn under_feet(tiles: &Grid, pos: Point) -> impl Iterator<Item = (i32, i32, Tile)> + '_ {
    let feet = pos.y + PLAYER_H;
    let row = (feet % TILE == 0).then_some(feet / TILE);
    row.into_iter()
        .flat_map(move |row| span(pos.x, PLAYER_W).map(move |col| (col, row, tiles.at(col, row))))
}

fn on_tiles(tiles: &Grid, pos: Point) -> bool {
    under_feet(tiles, pos).any(|(_, _, t)| t.is_standable())
}

pub fn is_supported(ground: Ground, pos: Point) -> bool {
    on_tiles(ground.tiles, pos) || ground.ledges().any(|l| l.holds(pos))
}

fn hits_wall(tiles: &Grid, pos: Point) -> bool {
    cells(pos.x, pos.y, PLAYER_W, PLAYER_H).any(|(c, r)| tiles.at(c, r).is_solid())
}

/// Standing on nothing but catwalk, so there is a front edge to hop off.
fn on_catwalk(tiles: &Grid, pos: Point) -> bool {
    on_tiles(tiles, pos) && under_feet(tiles, pos).all(|(_, _, t)| !t.is_solid())
}

/// The first row at or below map row `from` that would hold a player at `x`.
fn floor_below(tiles: &Grid, x: i32, from: i32) -> Option<i32> {
    (from..tiles.space().rows())
        .find(|&row| span(x, PLAYER_W).any(|col| tiles.at(col, row).is_standable()))
}

/// The top of what the player stands on or is above, and how far in that is.
fn surface_under(ground: Ground, player: &Player) -> (i32, i32) {
    let space = ground.tiles.space();
    let from = match player.motion {
        Motion::Hopping { from_y, .. } => from_y + PLAYER_H + 1,
        Motion::Grounded | Motion::Jumping { .. } | Motion::Falling { .. } => {
            player.pos.y + PLAYER_H
        }
    };
    let row = (from + TILE - 1).div_euclid(TILE);
    let floor = floor_below(ground.tiles, player.pos.x, row).unwrap_or(space.rows() - 1);
    let in_row = |y: i32| (y, space.depth_of_row(y / TILE));
    let below = |l: &Ledge| l.is_below(player.pos.x) && l.y >= from;
    // The rods of the man engine follow the slope, so its steps do too.
    let steps = ground.steps().filter(below);
    let bucket = ground.bucket().filter(below);
    std::iter::once(in_row(floor * TILE))
        .chain(bucket.map(|b| in_row(b.y)))
        .chain(steps.map(|s| (s.y, space.depth_of_flight(s.y))))
        .min_by_key(|&(y, _)| y)
        .unwrap_or_default()
}

/// The top of what the player stands on or is above: where the shadow falls.
pub fn ground_under(ground: Ground, player: &Player) -> i32 {
    surface_under(ground, player).0
}

/// Move in or out of the screen towards the catwalk the player is over. A jump stays in front of a
/// higher catwalk until the feet are above it, and does not lean out over a gap on the way.
pub fn settle_depth(ground: Ground, player: Player) -> Player {
    let (ground, depth) = surface_under(ground, &player);
    let target = match player.motion {
        Motion::Jumping { take_off_y, .. } if ground > take_off_y + PLAYER_H => player.depth,
        Motion::Grounded
        | Motion::Jumping { .. }
        | Motion::Hopping { .. }
        | Motion::Falling { .. } => depth,
    };
    let speed = match player.motion {
        Motion::Jumping {
            thrust: Thrust::Horn,
            ..
        } => HORN_DEPTH_SPEED,
        Motion::Grounded
        | Motion::Jumping { .. }
        | Motion::Hopping { .. }
        | Motion::Falling { .. } => DEPTH_SPEED,
    };
    Player {
        depth: player.depth + (target - player.depth).clamp(-speed, speed),
        ..player
    }
}

fn conveyor_under(tiles: &Grid, pos: Point) -> Option<Dir> {
    under_feet(tiles, pos).find_map(|(_, _, t)| match t {
        Tile::Conveyor(dir) => Some(dir),
        Tile::Empty
        | Tile::Floor
        | Tile::Wall
        | Tile::Crumble { .. }
        | Tile::Hazard
        | Tile::Rubble
        | Tile::Ice
        | Tile::Gate(_)
        | Tile::Horn
        | Tile::Molten
        | Tile::Cylinder => None,
    })
}

/// Standing with the middle of the feet over a horn that blows.
fn is_blown(ground: Ground, pos: Point) -> bool {
    let feet = pos.y + PLAYER_H;
    matches!(ground.breath, Breath::Blow(_))
        && feet % TILE == 0
        && ground.tiles.at((pos.x + PLAYER_W / 2) / TILE, feet / TILE) == Tile::Horn
}

/// Standing on a ledge as it was a tick ago takes the player along: the one that most of them is over.
/// Someone with one foot on a catwalk stays there until that is a ledge.
fn carried(ground: Ground, player: Player) -> Player {
    let holding = || ground.ledges().filter(|l| l.before().holds(player.pos));
    let middle = |l: &Ledge| (0..l.w).contains(&(player.pos.x + PLAYER_W / 2 - l.before().x));
    let aside = || {
        holding()
            .next()
            .filter(|_| !on_tiles(ground.tiles, player.pos))
    };
    holding()
        .find(middle)
        .or_else(aside)
        .map_or(player, |l| Player {
            pos: Point {
                y: player.pos.y + l.dy,
                ..slide(ground.tiles, player.pos, l.dx)
            },
            ..player
        })
}

/// A ledge on its way up picks up whoever it meets in the air.
fn picked_up(ground: Ground, before: &Player, after: &Player) -> Option<Player> {
    let (above, below) = (before.pos.y + PLAYER_H, after.pos.y + PLAYER_H);
    ground
        .ledges()
        .filter(|l| l.dy < 0 && l.is_below(after.pos.x))
        .find(|l| above <= l.y - l.dy && below > l.y)
        .map(|l| Player {
            pos: Point {
                y: l.y - PLAYER_H,
                ..after.pos
            },
            motion: Motion::Grounded,
            ..*after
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

/// Whether two boxes overlap in a cavern: in a round one also where the right edge meets the left.
pub fn meet(space: Space, a: Rect, b: Rect) -> bool {
    match space {
        Space::Flat | Space::Terraced { .. } | Space::Tall { .. } => a.overlaps(b),
        Space::Round { .. } => [-space.width(), 0, space.width()]
            .into_iter()
            .any(|lap| a.overlaps(Rect { x: b.x + lap, ..b })),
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

pub fn touches_hazard(tiles: &Grid, p: &Player) -> bool {
    let space = tiles.space();
    let r = player_rect(p).inset(1);
    cells(r.x, r.y, r.w, r.h).any(|(c, row)| match tiles.at(c, row) {
        Tile::Hazard => space.within_reach(space.depth_of_row(row), p.depth),
        Tile::Molten => true,
        _ => false,
    })
}

/// The head of a steam hammer.
pub const fn hammer_rect(hammer: Hammer, tick: u32) -> Rect {
    Rect {
        x: hammer.x,
        y: hammer.floor - hammer.lift(tick) - HAMMER_H,
        w: HAMMER_W,
        h: HAMMER_H,
    }
}

/// Under a hammer that comes down, or against one that has just struck. Being drawn up it is harmless.
pub fn is_hammered(space: Space, hammers: &[Hammer], tick: u32, p: &Player) -> bool {
    hammers.iter().any(|&h| {
        matches!(h.blow(tick), Blow::Fall(_) | Blow::Down(_))
            && hammer_rect(h, tick)
                .inset(1)
                .overlaps(player_rect(p).inset(1))
            && space.within_reach(space.depth_of_row(h.floor / TILE), p.depth)
    })
}

// ── Player ──────────────────────────────────────────────────────────────────

/// What happened to the player during one step, besides moving.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome {
    Moved,
    Jumped,
    Hopped,
    /// Thrown up by a horn.
    Blown,
    FatalFall,
}

/// Where a downward move ended.
enum Descent {
    Landed(i32),
    Airborne(i32),
}

/// Move down up to `dy` pixels, stopping on the first standable surface.
fn descend(ground: Ground, x: i32, y: i32, dy: i32) -> Descent {
    let support = |y| is_supported(ground, Point { x, y });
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
fn ascend(tiles: &Grid, x: i32, y: i32, dy: i32) -> (i32, Bump) {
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

fn slide(tiles: &Grid, pos: Point, dx: i32) -> Point {
    let moved = Point {
        x: tiles.space().wrap(pos.x + dx),
        ..pos
    };
    if dx == 0 || hits_wall(tiles, moved) {
        pos
    } else {
        moved
    }
}

/// Walk `dx` pixels. Between ledges and catwalks that are nearly level the player steps up.
fn walk(ground: Ground, pos: Point, dx: i32) -> Point {
    let from = |up: i32| Point {
        y: pos.y - up,
        ..pos
    };
    (0..=STEP_UP)
        .map(|up| (from(up), slide(ground.tiles, from(up), dx)))
        .find(|(from, to)| from.x != to.x && is_supported(ground, *to))
        .map_or_else(|| slide(ground.tiles, pos, dx), |(_, to)| to)
}

/// Touch down at `y`; the fall is measured from `fall_ref_y`. The steps of the man engine give, so
/// nobody gets hurt on those.
fn land(ground: Ground, player: Player, y: i32, fall_ref_y: i32) -> (Player, Outcome) {
    let landed = Player {
        pos: Point { y, ..player.pos },
        motion: Motion::Grounded,
        ..player
    };
    let soft = ground.steps().any(|s| s.holds(landed.pos));
    let outcome = if y - fall_ref_y >= FATAL_DROP && !soft {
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
pub fn step_player(ground: Ground, player: Player, controls: Controls) -> (Player, Outcome) {
    let (next, outcome) = match player.motion {
        Motion::Grounded => step_grounded(ground, carried(ground, player), controls),
        Motion::Jumping {
            thrust,
            drift,
            frame,
            take_off_y,
        } => step_jump(ground, player, (thrust, drift), frame, take_off_y),
        Motion::Hopping { frame, from_y } => step_hop(ground, player, frame, from_y),
        Motion::Falling { from_y } => step_fall(ground, player, from_y),
    };
    match next.motion {
        Motion::Grounded => (next, outcome),
        Motion::Jumping { .. } | Motion::Hopping { .. } | Motion::Falling { .. } => {
            picked_up(ground, &player, &next).map_or((next, outcome), |p| (p, Outcome::Moved))
        }
    }
}

const fn above(pos: Point) -> Point {
    Point {
        y: pos.y - 1,
        ..pos
    }
}

/// Leave the ground upwards, moving at once.
fn take_off(ground: Ground, player: Player, thrust: Thrust, drift: Drift) -> (Player, Outcome) {
    let (next, outcome) = step_jump(ground, player, (thrust, drift), 0, player.pos.y);
    let started = match thrust {
        Thrust::Legs => Outcome::Jumped,
        Thrust::Horn => Outcome::Blown,
    };
    (
        next,
        if outcome == Outcome::Moved {
            started
        } else {
            outcome
        },
    )
}

fn step_grounded(ground: Ground, player: Player, controls: Controls) -> (Player, Outcome) {
    let tiles = ground.tiles;
    let belt = conveyor_under(tiles, player.pos);
    // On a belt you are carried; pushing against it only holds you in place.
    let drift = match belt {
        Some(dir) if controls.drift == Drift::from_dir(dir.opposite()) => Drift::Still,
        Some(dir) => Drift::from_dir(dir),
        None => controls.drift,
    };
    let facing = facing(player.facing, controls.drift);

    if is_blown(ground, player.pos) {
        let player = Player { facing, ..player };
        return take_off(ground, player, Thrust::Horn, controls.drift);
    }
    match (controls.jump, controls.hop) {
        (Button::Released, Button::Held) if on_catwalk(tiles, player.pos) => {
            let from_y = player.pos.y;
            let (next, _) = step_hop(ground, Player { facing, ..player }, 0, from_y);
            (next, Outcome::Hopped)
        }
        // With the head against the roof there is no jumping.
        (Button::Held, _) if !hits_wall(tiles, above(player.pos)) => {
            let drift = match (controls.drift, belt) {
                (Drift::Still, Some(dir)) => Drift::from_dir(dir),
                (drift, _) => drift,
            };
            take_off(ground, Player { facing, ..player }, Thrust::Legs, drift)
        }
        (Button::Held | Button::Released, _) => {
            let pos = self::walk(ground, player.pos, drift.dx());
            let motion = if is_supported(ground, pos) {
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
    ground: Ground,
    player: Player,
    (thrust, drift): (Thrust, Drift),
    frame: u8,
    take_off_y: i32,
) -> (Player, Outcome) {
    let Some(&dy) = thrust.arc().get(usize::from(frame)) else {
        return step_fall(
            ground,
            Player {
                motion: Motion::Falling {
                    from_y: take_off_y - JUMP_FALL_CREDIT,
                },
                ..player
            },
            take_off_y - JUMP_FALL_CREDIT,
        );
    };
    let pos = slide(ground.tiles, player.pos, drift.dx());
    let next_frame = Motion::Jumping {
        thrust,
        drift,
        frame: frame + 1,
        take_off_y,
    };

    match dy.cmp(&0) {
        Ordering::Less => match ascend(ground.tiles, pos.x, pos.y, -dy) {
            (y, Bump::Clear) => (
                Player {
                    pos: Point { y, ..pos },
                    motion: next_frame,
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
        Ordering::Greater => match descend(ground, pos.x, pos.y, dy) {
            Descent::Landed(y) => {
                let from_y = take_off_y - JUMP_FALL_CREDIT;
                land(ground, Player { pos, ..player }, y, from_y)
            }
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
fn step_hop(ground: Ground, player: Player, frame: u8, from_y: i32) -> (Player, Outcome) {
    let Some(&dy) = HOP_ARC.get(usize::from(frame)) else {
        return step_fall(ground, player, from_y);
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
        airborne(ascend(ground.tiles, x, y, -dy).0)
    } else if y + dy <= from_y {
        airborne(y + dy)
    } else {
        let start = y.max(from_y + 1);
        match descend(ground, x, start, y + dy - start) {
            Descent::Landed(y) => land(ground, player, y, from_y),
            Descent::Airborne(y) => airborne(y),
        }
    }
}

fn step_fall(ground: Ground, player: Player, from_y: i32) -> (Player, Outcome) {
    match descend(ground, player.pos.x, player.pos.y, FALL_SPEED) {
        Descent::Landed(y) => land(ground, player, y, from_y),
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
pub fn wear_floor(tiles: Grid, player: &Player) -> Grid {
    if player.motion != Motion::Grounded {
        return tiles;
    }
    let worn: Vec<(i32, i32)> = under_feet(&tiles, player.pos)
        .map(|(col, row, _)| (col, row))
        .collect();
    tiles.map_at(&worn, |t| match t {
        Tile::Crumble { wear } if wear + 1 >= CRUMBLE_LIFE => Tile::Empty,
        Tile::Crumble { wear } => Tile::Crumble { wear: wear + 1 },
        other => other,
    })
}

// ── Guardians ───────────────────────────────────────────────────────────────

pub fn step_guardian(g: Guardian, tick: u32) -> Guardian {
    if !tick.is_multiple_of(u32::from(g.period.max(1))) {
        return g;
    }
    let (way, at) = match g.patrol {
        Patrol::Horizontal { min, max, .. } | Patrol::Vertical { min, max, .. } => {
            let way = match g.way {
                Way::Forward if g.at >= max => Way::Back,
                Way::Back if g.at <= min => Way::Forward,
                way => way,
            };
            (way, (g.at + way.step()).clamp(min, max))
        }
        Patrol::Round { lap, .. } => (g.way, (g.at + g.way.step()).rem_euclid(lap)),
    };
    Guardian { at, way, ..g }
}

/// How far an ore cart still has to go to the player, in the direction it is rolling.
fn on_its_way(space: Space, g: &Guardian, player: &Player) -> Option<i32> {
    match g.patrol {
        Patrol::Round { .. } => Some(space.wrap((player.pos.x - g.at) * g.way.step())),
        Patrol::Horizontal { .. } | Patrol::Vertical { .. } => None,
    }
}

/// Whether an ore cart came within earshot on the way to the player during this tick.
pub fn rings(space: Space, before: (&Guardian, &Player), after: (&Guardian, &Player)) -> bool {
    let [far, near] = [before, after].map(|(g, player)| on_its_way(space, g, player));
    far.is_some_and(|d| d > BELL_AHEAD) && near.is_some_and(|d| d <= BELL_AHEAD)
}

pub const fn guardian_pos(g: &Guardian) -> Point {
    match g.patrol {
        Patrol::Horizontal { y, .. } | Patrol::Round { y, .. } => Point { x: g.at, y },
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
        Patrol::Horizontal { .. } | Patrol::Round { .. } => space.depth_of_row((y + h) / TILE),
        Patrol::Vertical { .. } => space.depth_of_flight(y + h),
    }
}

pub fn hits_guardian(space: Space, player: &Player, guardians: &[Guardian]) -> bool {
    let p = player_rect(player).inset(1);
    guardians.iter().any(|g| {
        meet(space, guardian_rect(g).inset(1), p)
            && space.within_reach(guardian_depth(space, g), player.depth)
    })
}
