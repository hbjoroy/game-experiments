//! Third-person free-running movement, in the spirit of open-world parkour games:
//! jog by default, walk when asked, and in sprint ("high profile") run up walls, pull
//! yourself onto roofs and leap from one roof to the next.
//!
//! Every function here is `fn(&World, Player, …) -> (Player, Vec<Effect>)`.

use glam::{Vec2, Vec3, Vec3Swizzles};

use crate::geom::{self, Contact};
use crate::home::Setting;
use crate::model::{Effect, Gait, Intent, Motion, Pace, Player, Turn};
use crate::world::{Ground, SEA_LEVEL, World};

/// How big people are drawn and walk, against life size. The rooms and streets are life size, but the
/// camera follows from behind: at full size a body fills a room and catches on its furniture.
pub const BODY: f32 = 0.9;
pub const RADIUS: f32 = 0.32 * BODY;
/// Room for the head: lintels, ceilings and balconies lower than this over the feet are walked into.
pub const HEIGHT: f32 = 1.75 * BODY;
/// Kerbs, steps and low thresholds are walked over without climbing.
pub const STEP_UP: f32 = 0.55;
pub const WALK_SPEED: f32 = 1.6;
pub const RUN_SPEED: f32 = 3.9;
pub const SPRINT_SPEED: f32 = 6.6;
pub const SWIM_SPEED: f32 = 1.5;
pub const GRAVITY: f32 = 18.0;
pub const JUMP_SPEED: f32 = 5.8;
pub const CLIMB_SPEED: f32 = 2.4;
pub const CLIMB_SIDE_SPEED: f32 = 1.3;
/// Walls up to this height (above the feet) can be climbed.
pub const MAX_CLIMB: f32 = 11.0;
/// Low walls and roofs up to this height are vaulted in one move.
pub const VAULT_HEIGHT: f32 = 1.5;
/// While airborne, a ledge this far above the feet can still be grabbed.
pub const LEDGE_REACH: f32 = 2.0;
/// Feet height while swimming: head and shoulders above the surface.
pub const SWIM_Z: f32 = SEA_LEVEL - 1.25 * BODY;
const GROUND_ACCEL: f32 = 10.0;
const AIR_ACCEL: f32 = 1.5;
const SWIM_ACCEL: f32 = 3.0;
const TURN_RATE: f32 = 12.0;
/// Seconds per metre of height for a mantle, plus a base time.
const MANTLE_BASE: f32 = 0.3;
const MANTLE_PER_METRE: f32 = 0.12;
/// A fall of more than this from a sprint becomes an automatic leap.
const LEAP_DROP: f32 = 1.0;
/// Where a mantle onto a thin wall puts the body's centre: this far behind the wall's face.
const MANTLE_ON_WALL: f32 = 0.15;
const PERSON_RADIUS: f32 = 0.35 * BODY;
/// Seconds from lying in bed to standing beside it.
const GET_UP: f32 = 2.2;
/// Steepest downhill slope (rise over run) walked without leaving the ground.
const GROUND_SNAP_SLOPE: f32 = 0.8;

/// What is under the feet.
#[derive(Debug, Clone, Copy, PartialEq)]
enum Surface {
    Floor(f32),
    Water,
}

/// A wall the body ran into, with the height of its top.
#[derive(Debug, Clone, Copy, PartialEq)]
struct Hit {
    contact: Contact,
    top: f32,
}

/// Advance the body by `dt` under the given intent.
pub fn step(world: &World, player: Player, intent: Intent, dt: f32) -> (Player, Vec<Effect>) {
    let setting = world.setting(player.pos);
    let intent = Intent {
        dir: intent.dir.clamp_length_max(1.0),
        pace: pace_in(setting, intent.pace),
    };
    match player.motion {
        Motion::Lying { .. } if intent.dir.length() > 0.5 => (get_up(player), vec![]),
        Motion::Lying { .. } => (player, vec![]),
        Motion::GettingUp { from, to, turn, t } => getting_up(player, from, to, turn, t, dt),
        Motion::Grounded { .. } => grounded(world, player, intent, dt),
        Motion::Airborne { vel_z } => airborne(world, player, vel_z, intent, dt),
        Motion::Climbing { normal, top } => climbing(world, player, normal, top, intent, dt),
        Motion::Mantling { from, to, t } => (mantling(player, from, to, t, dt), vec![]),
        Motion::Swimming => swimming(world, player, intent, dt),
    }
}

/// Nobody free-runs between the kitchen and the sofa: indoors a jog is a walk, and a sprint a jog.
const fn pace_in(setting: Setting, pace: Pace) -> Pace {
    match (setting, pace) {
        (Setting::Outdoors, pace) => pace,
        (Setting::Indoors { .. }, Pace::Walk | Pace::Run) => Pace::Walk,
        (Setting::Indoors { .. }, Pace::Sprint) => Pace::Run,
    }
}

/// Start getting out of bed (nothing happens to someone who is up).
pub fn get_up(player: Player) -> Player {
    match player.motion {
        Motion::Lying { beside, look } => Player {
            motion: Motion::GettingUp {
                from: player.pos,
                to: beside,
                turn: Turn {
                    from: player.heading,
                    to: player.heading + angle_between(player.heading, look),
                },
                t: 0.0,
            },
            ..player
        },
        Motion::GettingUp { .. }
        | Motion::Grounded { .. }
        | Motion::Airborne { .. }
        | Motion::Climbing { .. }
        | Motion::Mantling { .. }
        | Motion::Swimming => player,
    }
}

fn getting_up(
    p: Player,
    from: Vec3,
    to: Vec3,
    turn: Turn,
    t: f32,
    dt: f32,
) -> (Player, Vec<Effect>) {
    let t = t + dt / GET_UP;
    if t >= 1.0 {
        return (
            Player {
                pos: to,
                vel: Vec2::ZERO,
                heading: turn.to,
                motion: Motion::Grounded { gait: Gait::Idle },
            },
            vec![Effect::GotUp],
        );
    }
    // Sit up first, then swing round to the edge of the bed, then stand.
    let swing = smoothstep(((t - 0.25) / 0.4).clamp(0.0, 1.0));
    (
        Player {
            pos: from.lerp(to, swing),
            heading: turn.from + (turn.to - turn.from) * swing,
            motion: Motion::GettingUp { from, to, turn, t },
            ..p
        },
        vec![],
    )
}

/// Jump from the ground, or kick off a wall.
pub fn jump(player: Player, intent: Intent) -> (Player, Vec<Effect>) {
    match player.motion {
        Motion::Grounded { .. } => {
            let boost = match intent.pace {
                Pace::Sprint => 1.1,
                Pace::Walk | Pace::Run => 1.0,
            };
            (
                Player {
                    vel: player.vel * boost,
                    motion: Motion::Airborne { vel_z: JUMP_SPEED },
                    ..player
                },
                vec![Effect::Jumped],
            )
        }
        Motion::Climbing { normal, .. } => (
            Player {
                vel: normal * 3.5,
                heading: angle(normal),
                motion: Motion::Airborne {
                    vel_z: JUMP_SPEED * 0.75,
                },
                ..player
            },
            vec![Effect::Jumped],
        ),
        Motion::Lying { .. } => (get_up(player), vec![]),
        Motion::GettingUp { .. }
        | Motion::Airborne { .. }
        | Motion::Mantling { .. }
        | Motion::Swimming => (player, vec![]),
    }
}

/// Let go of a wall.
pub fn drop(player: Player) -> Player {
    match player.motion {
        Motion::Climbing { normal, .. } => Player {
            vel: normal * 0.8,
            motion: Motion::Airborne { vel_z: 0.0 },
            ..player
        },
        Motion::Lying { .. }
        | Motion::GettingUp { .. }
        | Motion::Grounded { .. }
        | Motion::Airborne { .. }
        | Motion::Mantling { .. }
        | Motion::Swimming => player,
    }
}

/// Speed for a pace.
pub const fn speed(pace: Pace) -> f32 {
    match pace {
        Pace::Walk => WALK_SPEED,
        Pace::Run => RUN_SPEED,
        Pace::Sprint => SPRINT_SPEED,
    }
}

fn gait_for(speed: f32) -> Gait {
    match speed {
        s if s < 0.3 => Gait::Idle,
        s if s < f32::midpoint(WALK_SPEED, RUN_SPEED) => Gait::Walk,
        s if s < f32::midpoint(RUN_SPEED, SPRINT_SPEED) => Gait::Run,
        _ => Gait::Sprint,
    }
}

fn grounded(world: &World, p: Player, intent: Intent, dt: f32) -> (Player, Vec<Effect>) {
    let vel = approach(p.vel, intent.dir * speed(intent.pace), GROUND_ACCEL * dt);
    let heading = turn(p.heading, intent.dir, TURN_RATE * dt);
    let z = p.pos.z;
    let (xy, hit) = collide(world, p.pos.xy() + vel * dt, z + STEP_UP, z);
    let into_wall = |h: &Hit| intent.dir.dot(-h.contact.normal) > 0.5;
    let climbs = match world.setting(p.pos) {
        Setting::Outdoors => hit.filter(into_wall),
        Setting::Indoors { .. } => None,
    };
    let wall_move = climbs.and_then(|h| {
        let rise = h.top - z;
        match intent.pace {
            Pace::Run | Pace::Sprint if rise <= VAULT_HEIGHT => mantle_onto(world, p.pos, h),
            Pace::Sprint if rise <= MAX_CLIMB => Some(start_climb(h)),
            Pace::Walk | Pace::Run | Pace::Sprint => None,
        }
    });
    if let Some((motion, effects)) = wall_move {
        return (
            Player {
                pos: p.pos.with_xy(xy),
                vel: Vec2::ZERO,
                heading: hit.map_or(heading, |h| angle(-h.contact.normal)),
                motion,
            },
            effects,
        );
    }
    let vel = hit.map_or(vel, |h| slide(vel, h.contact.normal));
    // Stay glued to the ground going downhill: allow a drop proportional to the distance moved.
    let snap = 0.05 + vel.length() * dt * GROUND_SNAP_SLOPE;
    match surface(world, xy, z + STEP_UP) {
        Surface::Floor(f) if f >= z - snap => (
            Player {
                pos: Vec3::new(xy.x, xy.y, f),
                vel,
                heading,
                motion: Motion::Grounded {
                    gait: gait_for(vel.length()),
                },
            },
            vec![],
        ),
        Surface::Floor(_) | Surface::Water => {
            let drop = z - floor_height(surface(world, xy, z));
            let leap = intent.pace == Pace::Sprint && vel.length() > RUN_SPEED && drop > LEAP_DROP;
            let (vel, vel_z, effects) = if leap {
                (vel * 1.1, JUMP_SPEED * 0.8, vec![Effect::Jumped])
            } else {
                (vel, 0.0, vec![])
            };
            (
                Player {
                    pos: p.pos.with_xy(xy),
                    vel,
                    heading,
                    motion: Motion::Airborne { vel_z },
                },
                effects,
            )
        }
    }
}

fn airborne(
    world: &World,
    p: Player,
    vel_z: f32,
    intent: Intent,
    dt: f32,
) -> (Player, Vec<Effect>) {
    let control = intent.dir * speed(intent.pace).max(p.vel.length());
    let vel = approach(p.vel, control, AIR_ACCEL * dt);
    let z = p.pos.z;
    let (xy, hit) = collide(world, p.pos.xy() + vel * dt, z, z);
    let outdoors = world.setting(p.pos) == Setting::Outdoors;
    let grab = hit
        .filter(|_| outdoors)
        .filter(|h| intent.dir.dot(-h.contact.normal) > 0.3)
        .filter(|h| h.top - z <= LEDGE_REACH && h.top > z);
    if let Some(h) = grab {
        let at = Vec3::new(xy.x, xy.y, z);
        let (motion, effects) = start_climb(h);
        return (
            Player {
                pos: at,
                vel: Vec2::ZERO,
                heading: angle(-h.contact.normal),
                motion,
            },
            effects,
        );
    }
    let vel = hit.map_or(vel, |h| slide(vel, h.contact.normal));
    let falling = vel_z - GRAVITY * dt;
    // The head meets a ceiling: no higher, and down from there.
    let (vel_z, new_z) = match world.ceiling_over(xy, z + 0.5 * HEIGHT) {
        Some(c) if falling > 0.0 && z + falling * dt + HEIGHT > c => (0.0, z.min(c - HEIGHT)),
        Some(_) | None => (falling, z + falling * dt),
    };
    match surface(world, xy, z + 0.05) {
        Surface::Floor(f) if new_z <= f => (
            Player {
                pos: Vec3::new(xy.x, xy.y, f),
                vel,
                heading: p.heading,
                motion: Motion::Grounded {
                    gait: gait_for(vel.length()),
                },
            },
            vec![Effect::Landed { speed: -vel_z }],
        ),
        Surface::Water if new_z <= SWIM_Z => (
            Player {
                pos: Vec3::new(xy.x, xy.y, SWIM_Z),
                vel: vel * 0.3,
                heading: p.heading,
                motion: Motion::Swimming,
            },
            vec![Effect::Splashed],
        ),
        Surface::Floor(_) | Surface::Water => (
            Player {
                pos: Vec3::new(xy.x, xy.y, new_z),
                vel,
                heading: p.heading,
                motion: Motion::Airborne { vel_z },
            },
            vec![],
        ),
    }
}

fn climbing(
    world: &World,
    p: Player,
    normal: Vec2,
    top: f32,
    intent: Intent,
    dt: f32,
) -> (Player, Vec<Effect>) {
    let tangent = normal.perp();
    let up = intent.dir.dot(-normal);
    let side = intent.dir.dot(tangent);
    // Up to the top, or to where a balcony stops the head.
    let ceiling = world
        .ceiling_over(p.pos.xy(), p.pos.z + 0.5 * HEIGHT)
        .map_or(f32::INFINITY, |c| (c - HEIGHT).max(p.pos.z));
    let z = (p.pos.z + up * CLIMB_SPEED * dt).min(top).min(ceiling);
    let floor = floor_height(surface(world, p.pos.xy(), p.pos.z + 0.05));
    if up < 0.0 && z <= floor {
        return (
            Player {
                pos: p.pos.with_z(floor),
                vel: Vec2::ZERO,
                heading: angle(normal),
                motion: Motion::Grounded { gait: Gait::Idle },
            },
            vec![],
        );
    }
    let slid = p.pos.xy() + tangent * side * CLIMB_SIDE_SPEED * dt;
    let (xy, _) = collide(world, slid, z, z);
    // Still on a wall? Probe a little further out than the body.
    let Some(wall) = probe_wall(world, xy, z, normal) else {
        return (
            Player {
                pos: Vec3::new(xy.x, xy.y, z),
                vel: Vec2::ZERO,
                heading: p.heading,
                motion: Motion::Airborne { vel_z: 0.0 },
            },
            vec![],
        );
    };
    let pos = Vec3::new(xy.x, xy.y, z);
    let near_top = z + 1.1 >= wall.top;
    match near_top.then(|| mantle_onto(world, pos, wall)).flatten() {
        Some((motion, effects)) => (
            Player {
                pos,
                vel: Vec2::ZERO,
                heading: angle(-wall.contact.normal),
                motion,
            },
            effects,
        ),
        None => (
            Player {
                pos: pos.with_z(z.min(wall.top - 1.1)),
                vel: Vec2::ZERO,
                heading: angle(-wall.contact.normal),
                motion: Motion::Climbing {
                    normal: wall.contact.normal,
                    top: wall.top,
                },
            },
            vec![],
        ),
    }
}

fn mantling(p: Player, from: Vec3, to: Vec3, t: f32, dt: f32) -> Player {
    let duration = MANTLE_BASE + MANTLE_PER_METRE * (to.z - from.z).abs();
    let t = t + dt / duration;
    if t >= 1.0 {
        return Player {
            pos: to,
            vel: Vec2::ZERO,
            motion: Motion::Grounded { gait: Gait::Idle },
            ..p
        };
    }
    // Rise first, then step forward over the lip.
    let rise = smoothstep((t / 0.6).min(1.0));
    let over = smoothstep(((t - 0.4) / 0.6).clamp(0.0, 1.0));
    Player {
        pos: Vec3::new(
            from.x + (to.x - from.x) * over,
            from.y + (to.y - from.y) * over,
            from.z + (to.z - from.z) * rise,
        ),
        motion: Motion::Mantling { from, to, t },
        ..p
    }
}

fn swimming(world: &World, p: Player, intent: Intent, dt: f32) -> (Player, Vec<Effect>) {
    let vel = approach(p.vel, intent.dir * SWIM_SPEED, SWIM_ACCEL * dt);
    let heading = turn(p.heading, intent.dir, TURN_RATE * 0.5 * dt);
    let ahead = p.pos.xy() + intent.dir * (RADIUS + 0.3);
    let climb_out = intent.dir.length() > 0.5
        && matches!(world.ground_at(ahead), Ground::Land(_) | Ground::Pier)
        && world.roof_under(ahead, f32::INFINITY).is_none();
    if climb_out {
        let to = Vec3::new(ahead.x, ahead.y, world.land_height(ahead));
        return (
            Player {
                vel: Vec2::ZERO,
                heading,
                motion: Motion::Mantling {
                    from: p.pos,
                    to,
                    t: 0.0,
                },
                ..p
            },
            vec![],
        );
    }
    let (xy, _) = collide(world, p.pos.xy() + vel * dt, f32::NEG_INFINITY, SWIM_Z);
    let xy = match world.ground_at(xy) {
        Ground::Sea => xy,
        Ground::Land(_) | Ground::Pier => p.pos.xy(),
    };
    (
        Player {
            pos: Vec3::new(xy.x, xy.y, SWIM_Z),
            vel,
            heading,
            motion: Motion::Swimming,
        },
        vec![],
    )
}

// --- helpers ----------------------------------------------------------------------------------

fn start_climb(h: Hit) -> (Motion, Vec<Effect>) {
    (
        Motion::Climbing {
            normal: h.contact.normal,
            top: h.top,
        },
        vec![Effect::StartedClimbing],
    )
}

/// A mantle onto the top of the wall in `h`, if there is room to stand up there: a step past
/// its face, or else (a thin wall, a roof terrace's parapet, with lower ground behind it) on the
/// wall's own top just behind its face.
fn mantle_onto(world: &World, from: Vec3, h: Hit) -> Option<(Motion, Vec<Effect>)> {
    let lands = |target: Vec2| {
        world
            .roof_under(target, h.top + 0.01)
            .is_some_and(|roof| (roof - h.top).abs() < 0.05)
            && world
                .ceiling_over(target, h.top)
                .is_none_or(|c| c >= h.top + HEIGHT)
    };
    [RADIUS + 0.45, RADIUS + MANTLE_ON_WALL]
        .into_iter()
        .map(|reach| from.xy() - h.contact.normal * reach)
        .find(|&target| lands(target))
        .map(|target| {
            (
                Motion::Mantling {
                    from,
                    to: Vec3::new(target.x, target.y, h.top),
                    t: 0.0,
                },
                vec![],
            )
        })
}

/// Move to `want`, pushed out of everything solid that is taller than `solid_above` and hangs lower
/// than the head (walls, vehicles, lintels), every person and tree
/// trunk (when low enough to meet them) and the map edge. Returns the first wall hit.
fn collide(world: &World, want: Vec2, solid_above: f32, feet: f32) -> (Vec2, Option<Hit>) {
    let resolve = |(p, hit): (Vec2, Option<Hit>)| {
        let (p, hit) = world
            .solids_near(p)
            .filter(|s| s.top > solid_above && s.bottom < feet + HEIGHT)
            .fold((p, hit), |(p, hit), s| {
                match geom::push_out(s.footprint, p, RADIUS) {
                    Some(contact) => (
                        p + contact.push,
                        hit.or(Some(Hit {
                            contact,
                            top: s.top,
                        })),
                    ),
                    None => (p, hit),
                }
            });
        let ground = world.land_height(p);
        let p = if feet < ground + 1.0 {
            world
                .people
                .iter()
                .fold(p, |p, person| push_off_circle(p, person.pos, PERSON_RADIUS))
        } else {
            p
        };
        let p = world
            .trees_near(p)
            .filter(|t| feet < ground + t.trunk_height())
            .fold(p, |p, t| push_off_circle(p, t.pos, t.trunk));
        (p.clamp(world.min, world.max), hit)
    };
    // Two passes settle corners where two walls meet.
    resolve(resolve((want, None)))
}

/// Keep the player's circle outside a round obstacle.
fn push_off_circle(p: Vec2, centre: Vec2, radius: f32) -> Vec2 {
    let away = p - centre;
    let gap = RADIUS + radius;
    match away.length() {
        d if d < gap && d > 1e-4 => centre + away / d * gap,
        _ => p,
    }
}

/// The wall right in front of a climber, found by touching with a slightly larger radius.
fn probe_wall(world: &World, p: Vec2, z: f32, normal: Vec2) -> Option<Hit> {
    let reach = p - normal * 0.12;
    world
        .solids_near(reach)
        .filter(|s| s.top > z && s.bottom < z + HEIGHT)
        .filter_map(|s| {
            geom::push_out(s.footprint, reach, RADIUS).map(|contact| Hit {
                contact,
                top: s.top,
            })
        })
        .filter(|h| h.contact.normal.dot(normal) > 0.3)
        .max_by(|a, b| a.contact.push.length().total_cmp(&b.contact.push.length()))
}

fn surface(world: &World, p: Vec2, max_z: f32) -> Surface {
    match (world.roof_under(p, max_z), world.ground_at(p)) {
        (Some(roof), _) => Surface::Floor(roof),
        (None, Ground::Land(_) | Ground::Pier) => Surface::Floor(world.land_height(p)),
        (None, Ground::Sea) => Surface::Water,
    }
}

fn floor_height(s: Surface) -> f32 {
    match s {
        Surface::Floor(f) => f,
        Surface::Water => SWIM_Z,
    }
}

/// Remove the part of `vel` that pushes into a wall.
fn slide(vel: Vec2, normal: Vec2) -> Vec2 {
    vel - normal * vel.dot(normal).min(0.0)
}

/// Exponential approach: frame-rate independent smoothing toward `target`.
fn approach(v: Vec2, target: Vec2, k: f32) -> Vec2 {
    v + (target - v) * (1.0 - (-k).exp())
}

/// The shortest turn from one heading to another, in -PI..=PI.
fn angle_between(from: f32, to: f32) -> f32 {
    (to - from + std::f32::consts::PI).rem_euclid(std::f32::consts::TAU) - std::f32::consts::PI
}

fn angle(v: Vec2) -> f32 {
    v.y.atan2(v.x)
}

/// Turn `heading` toward the direction of `dir` by at most `max` radians.
fn turn(heading: f32, dir: Vec2, max: f32) -> f32 {
    if dir.length_squared() < 0.01 {
        return heading;
    }
    let diff = angle_between(heading, angle(dir));
    heading + diff.clamp(-max, max)
}

fn smoothstep(t: f32) -> f32 {
    t * t * (3.0 - 2.0 * t)
}
