//! Getting to know Parikia: discovering places and talking to the people who live there.

use glam::{Vec2, Vec3Swizzles};

use crate::day::{self, Cast, Heard, Spot, Venue};
use crate::model::{Activity, Effect, Explore, Familiarity, Gait, Motion, Player};
use crate::movement;
use crate::script::{self, Speech};
use crate::world::{Lines, PersonId, PlaceId, World};

/// How close you must stand to start a conversation.
pub const TALK_RANGE: f32 = 2.6;

/// The person you could talk to right now, if any.
pub fn talk_target(world: &World, player: &Player) -> Option<PersonId> {
    let street = world.land_height(player.pos.xy());
    let standing = matches!(player.motion, Motion::Grounded { .. }) && player.pos.z < street + 1.0;
    standing
        .then(|| {
            world
                .person_ids()
                .filter_map(|id| {
                    world
                        .person(id)
                        .map(|p| (id, p.pos.distance(player.pos.xy())))
                })
                .filter(|&(_, d)| d <= TALK_RANGE)
                .min_by(|a, b| a.1.total_cmp(&b.1))
                .map(|(id, _)| id)
        })
        .flatten()
}

/// The lines a person says at a familiarity level.
pub fn lines_for(lines: &Lines, familiarity: Familiarity) -> &[String] {
    match familiarity {
        Familiarity::Stranger => &lines.stranger,
        Familiarity::Acquainted => &lines.acquainted,
        Familiarity::Friend => &lines.friend,
    }
}

pub fn familiarity_of(explore: &Explore, person: PersonId) -> Familiarity {
    explore
        .familiarity
        .get(usize::from(person.0))
        .copied()
        .unwrap_or(Familiarity::Stranger)
}

/// What a person says right now: what the day gives them to say ([`script::speech`]), or else
/// their everyday lines for how well they know you.
pub fn lines<'a>(world: &'a World, explore: &Explore, person: PersonId) -> Vec<&'a str> {
    match speech(world, explore, person) {
        Some(speech) => speech.lines.to_vec(),
        None => world.person(person).map_or_else(Vec::new, |p| {
            lines_for(&p.lines, familiarity_of(explore, person))
                .iter()
                .map(String::as_str)
                .collect()
        }),
    }
}

fn speech(world: &World, explore: &Explore, person: PersonId) -> Option<Speech> {
    Cast::of(world, person).and_then(|cast| script::speech(&explore.day, cast))
}

/// Start, continue or finish a conversation; or, with nobody to talk to, use the spot you are at.
pub fn interact(world: &World, explore: Explore) -> (Explore, Vec<Effect>) {
    match explore.activity {
        Activity::Roaming if matches!(explore.player.motion, Motion::Lying { .. }) => (
            Explore {
                player: movement::get_up(explore.player),
                ..explore
            },
            vec![],
        ),
        Activity::Roaming => match talk_target(world, &explore.player) {
            Some(person) => {
                let player = face(explore.player, world.person(person).map(|p| p.pos));
                (
                    Explore {
                        player: Player {
                            vel: Vec2::ZERO,
                            motion: Motion::Grounded { gait: Gait::Idle },
                            ..player
                        },
                        activity: Activity::Talking { person, line: 0 },
                        ..explore
                    },
                    vec![Effect::ConversationStarted { person }],
                )
            }
            None => match day::spot_near(world, &explore.player) {
                Some(spot) => use_spot(explore, spot),
                None => (explore, vec![]),
            },
        },
        Activity::Talking { person, line } => {
            if line + 1 < lines(world, &explore, person).len() {
                (
                    Explore {
                        activity: Activity::Talking {
                            person,
                            line: line + 1,
                        },
                        ..explore
                    },
                    vec![],
                )
            } else {
                heard_out(world, explore, person)
            }
        }
        Activity::Choosing { .. } => (explore, vec![]),
    }
}

/// The last line is said: they know you a little better, you keep what you were told, and if
/// they have something to offer, the choices come up.
fn heard_out(world: &World, explore: Explore, person: PersonId) -> (Explore, Vec<Effect>) {
    let cast = Cast::of(world, person);
    let then = speech(world, &explore, person).map_or(Heard::Nothing, |s| s.then);
    let familiarity = familiarity_of(&explore, person).next();
    let (explore, ended) = finish(explore, person, familiarity);
    let (day, learned) = day::heard(explore.day, then);
    let venue = cast.map(|cast| Venue::With { cast });
    let activity = match venue {
        Some(venue) if !day::options(&day, venue).is_empty() => Activity::Choosing { venue },
        Some(_) | None => Activity::Roaming,
    };
    (
        Explore {
            activity,
            day,
            ..explore
        },
        ended.into_iter().chain(learned).collect(),
    )
}

fn use_spot(explore: Explore, spot: Spot) -> (Explore, Vec<Effect>) {
    let (day, effects) = day::visit(explore.day, spot);
    let venue = Venue::At { spot };
    if day::options(&day, venue).is_empty() {
        (Explore { day, ..explore }, effects)
    } else {
        (
            Explore {
                day,
                player: Player {
                    vel: Vec2::ZERO,
                    motion: Motion::Grounded { gait: Gait::Idle },
                    ..explore.player
                },
                activity: Activity::Choosing { venue },
                ..explore
            },
            effects,
        )
    }
}

/// Walk away mid-conversation: no harm done, but they don't get to know you better.
pub fn walk_away(explore: Explore) -> (Explore, Vec<Effect>) {
    match explore.activity {
        Activity::Talking { person, .. } => {
            let familiarity = familiarity_of(&explore, person);
            finish(explore, person, familiarity)
        }
        Activity::Roaming | Activity::Choosing { .. } => (explore, vec![]),
    }
}

fn finish(explore: Explore, person: PersonId, familiarity: Familiarity) -> (Explore, Vec<Effect>) {
    let index = usize::from(person.0);
    let levels = explore
        .familiarity
        .iter()
        .enumerate()
        .map(|(i, &f)| if i == index { familiarity } else { f })
        .collect();
    (
        Explore {
            activity: Activity::Roaming,
            familiarity: levels,
            ..explore
        },
        vec![Effect::ConversationEnded {
            person,
            familiarity,
        }],
    )
}

/// Record every place the player is standing in for the first time.
pub fn discover(world: &World, explore: Explore) -> (Explore, Vec<Effect>) {
    let here = explore.player.pos.xy();
    let found: Vec<PlaceId> = world
        .place_ids()
        .filter(|id| !explore.journal.contains(id))
        .filter(|&id| {
            world
                .place(id)
                .is_some_and(|p| p.pos.distance(here) <= p.radius)
        })
        .collect();
    let effects = found
        .iter()
        .map(|&place| Effect::Discovered { place })
        .collect();
    (
        Explore {
            journal: explore.journal.into_iter().chain(found).collect(),
            ..explore
        },
        effects,
    )
}

fn face(player: Player, target: Option<Vec2>) -> Player {
    match target.map(|t| t - player.pos.xy()) {
        Some(d) if d.length_squared() > 1e-4 => Player {
            heading: d.y.atan2(d.x),
            ..player
        },
        Some(_) | None => player,
    }
}
