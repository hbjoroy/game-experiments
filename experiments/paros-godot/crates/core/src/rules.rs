//! Behaviour: pure transitions `World × State × Event → State × [Effect]`.
//!
//! The [`World`] is static (map, people) and passed by reference; everything that changes lives
//! in [`State`].

use glam::{Vec2, Vec3, Vec3Swizzles};

use crate::day::{self, Day};
use crate::model::{
    Activity, Effect, Event, Explore, Familiarity, Gait, Intent, Motion, Phase, Player, State,
};
use crate::rng::Rng;
use crate::world::World;
use crate::{movement, social};

/// Longest step the rules accept; protects against huge `dt` after a stalled tab.
const MAX_DT: f32 = 0.1;

pub fn init(seed: u64) -> State {
    State {
        phase: Phase::Title,
        rng: Rng::new(seed),
        tick: 0,
    }
}

/// A fresh day: you wake up in your bed, or without a home to wake up in, stand at the spawn point.
pub fn start(world: &World) -> Explore {
    let player = match &world.home {
        Some(home) => Player {
            pos: home.bed.lie,
            vel: Vec2::ZERO,
            heading: home.bed.heading,
            motion: Motion::Lying {
                beside: home.bed.beside,
                look: home.bed.look,
            },
        },
        None => Player {
            pos: Vec3::new(
                world.spawn.pos.x,
                world.spawn.pos.y,
                world.land_height(world.spawn.pos),
            ),
            vel: Vec2::ZERO,
            heading: world.spawn.facing,
            motion: Motion::Grounded { gait: Gait::Idle },
        },
    };
    Explore {
        player,
        activity: Activity::Roaming,
        intent: Intent::NONE,
        familiarity: world.people.iter().map(|_| Familiarity::Stranger).collect(),
        journal: Vec::new(),
        day: Day::default(),
    }
}

pub fn update(world: &World, state: State, event: Event) -> (State, Vec<Effect>) {
    let State { phase, rng, tick } = state;
    let (phase, effects, tick) = match (phase, event) {
        (Phase::Title, Event::Start) => {
            (Phase::Exploring(start(world)), vec![Effect::Started], tick)
        }
        (Phase::Exploring(explore), event) => {
            let tick = match event {
                Event::Tick { .. } => tick + 1,
                Event::Move { .. }
                | Event::Jump
                | Event::Drop
                | Event::Interact
                | Event::Choose { .. }
                | Event::Start
                | Event::Teleport { .. } => tick,
            };
            let (explore, effects) = explore_event(world, explore, event);
            (Phase::Exploring(explore), effects, tick)
        }
        // Explicit no-op: the title card only listens for Start.
        (
            phase @ Phase::Title,
            Event::Tick { .. }
            | Event::Move { .. }
            | Event::Jump
            | Event::Drop
            | Event::Interact
            | Event::Choose { .. }
            | Event::Teleport { .. },
        ) => (phase, vec![], tick),
    };
    (State { phase, rng, tick }, effects)
}

/// Apply a batch of events in order, collecting all effects.
pub fn update_all(
    world: &World,
    state: State,
    events: impl IntoIterator<Item = Event>,
) -> (State, Vec<Effect>) {
    events
        .into_iter()
        .fold((state, Vec::new()), |(state, effects), event| {
            let (state, new_effects) = update(world, state, event);
            (state, effects.into_iter().chain(new_effects).collect())
        })
}

fn explore_event(world: &World, explore: Explore, event: Event) -> (Explore, Vec<Effect>) {
    match (&explore.activity, event) {
        (_, Event::Tick { dt }) => tick(world, explore, sanitize_dt(dt)),
        (_, Event::Teleport { x, y, below }) => {
            (teleport(world, explore, Vec2::new(x, y), below), vec![])
        }
        (Activity::Talking { .. }, Event::Move { x, y, pace }) => {
            let intent = Intent {
                dir: sanitize_dir(x, y),
                pace,
            };
            let explore = Explore { intent, ..explore };
            if intent.dir.length() > 0.5 {
                social::walk_away(explore)
            } else {
                (explore, vec![])
            }
        }
        (Activity::Choosing { .. }, Event::Move { x, y, pace }) => {
            let intent = Intent {
                dir: sanitize_dir(x, y),
                pace,
            };
            // Walking off closes the choices: nothing was chosen.
            let activity = if intent.dir.length() > 0.5 {
                Activity::Roaming
            } else {
                explore.activity
            };
            (
                Explore {
                    activity,
                    intent,
                    ..explore
                },
                vec![],
            )
        }
        (Activity::Choosing { venue }, Event::Choose { index }) => {
            match day::options(&explore.day, *venue).get(usize::from(index)) {
                Some(&choice) => {
                    let met = day::met(&explore.familiarity);
                    let (day, effects) = day::choose(explore.day, choice, met);
                    (
                        Explore {
                            day,
                            activity: Activity::Roaming,
                            ..explore
                        },
                        effects,
                    )
                }
                None => (explore, vec![]),
            }
        }
        (Activity::Roaming, Event::Move { x, y, pace }) => (
            Explore {
                intent: Intent {
                    dir: sanitize_dir(x, y),
                    pace,
                },
                ..explore
            },
            vec![],
        ),
        (Activity::Roaming, Event::Jump) => {
            let (player, effects) = movement::jump(explore.player, explore.intent);
            (Explore { player, ..explore }, effects)
        }
        (Activity::Roaming, Event::Drop) => (
            Explore {
                player: movement::drop(explore.player),
                ..explore
            },
            vec![],
        ),
        (Activity::Roaming | Activity::Talking { .. }, Event::Interact) => {
            social::interact(world, explore)
        }
        (Activity::Talking { .. } | Activity::Choosing { .. }, Event::Jump | Event::Drop)
        | (Activity::Choosing { .. }, Event::Interact)
        | (Activity::Roaming | Activity::Talking { .. }, Event::Choose { .. })
        | (
            Activity::Roaming | Activity::Talking { .. } | Activity::Choosing { .. },
            Event::Start,
        ) => (explore, vec![]),
    }
}

fn tick(world: &World, explore: Explore, dt: f32) -> (Explore, Vec<Effect>) {
    let intent = match explore.activity {
        Activity::Roaming => explore.intent,
        Activity::Talking { .. } | Activity::Choosing { .. } => Intent::NONE,
    };
    let before = explore.player.pos.xy();
    let (player, moved) = movement::step(world, explore.player, intent, dt);
    let (player, turned) = keep_near(world, before, player);
    let (explore, found) = social::discover(world, Explore { player, ..explore });
    (
        explore,
        moved.into_iter().chain(turned).chain(found).collect(),
    )
}

/// Keep the player inside the stroll's circle, sliding along its edge, and say so once per visit.
fn keep_near(world: &World, before: Vec2, player: Player) -> (Player, Option<Effect>) {
    match world.stroll {
        Some(stroll) if !stroll.contains(player.pos.xy()) => {
            let kept = stroll.keep(player.pos.xy());
            // On the edge already, the player is only leaning on it.
            let arrived = before.distance(stroll.centre) < stroll.radius - 1e-3;
            (
                Player {
                    pos: kept.extend(player.pos.z),
                    ..player
                },
                arrived.then_some(Effect::TurnedBack),
            )
        }
        Some(_) | None => (player, None),
    }
}

fn teleport(world: &World, explore: Explore, to: Vec2, below: Option<f32>) -> Explore {
    if !to.is_finite() {
        return explore;
    }
    let to = to.clamp(world.min, world.max);
    // Drop in from just above the highest roof there, so nobody lands inside a wall.
    let z = world
        .roof_under(to, below.unwrap_or(f32::INFINITY))
        .unwrap_or_else(|| world.land_height(to))
        + 0.5;
    Explore {
        player: Player {
            pos: Vec3::new(to.x, to.y, z),
            vel: Vec2::ZERO,
            motion: Motion::Airborne { vel_z: 0.0 },
            ..explore.player
        },
        activity: Activity::Roaming,
        ..explore
    }
}

fn sanitize_dt(dt: f32) -> f32 {
    if dt.is_finite() {
        dt.clamp(0.0, MAX_DT)
    } else {
        0.0
    }
}

fn sanitize_dir(x: f32, y: f32) -> Vec2 {
    let v = Vec2::new(x, y);
    if v.is_finite() {
        v.clamp_length_max(1.0)
    } else {
        Vec2::ZERO
    }
}
