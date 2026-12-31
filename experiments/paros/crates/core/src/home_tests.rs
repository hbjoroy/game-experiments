//! The home, walked through on the real world: out of bed, through the rooms, down to the street,
//! up to the roof terrace and out on the balcony. Points are in the house's own frame, as in
//! `assets/source/home-interior.json`: x along the street wall, y into the house, z above the
//! apartment's floor.

use glam::{Vec2, Vec3, Vec3Swizzles};
use serde::Deserialize;

use crate::day::{Carrying, Day, Spot, Stage, WaterSource};
use crate::home::{Room, Setting};
use crate::model::{Effect, Event, Explore, Motion, Pace, Phase, Player, State};
use crate::movement::{HEIGHT, RADIUS};
use crate::rules::{init, update};
use crate::tests::map_explore;
use crate::view::{Prompt, view};
use crate::world::World;

const HOME_JSON: &str = include_str!("../../../assets/export/home.json");
const WORLD_JSON: &str = include_str!("../../../assets/export/world.json");
const STEP: f32 = 1.0 / 60.0;

#[derive(Deserialize)]
struct Frame {
    origin: Vec2,
    x: Vec2,
    y: Vec2,
}

#[derive(Deserialize)]
struct Placed {
    frame: Frame,
    floor: f32,
}

impl Placed {
    fn new() -> Placed {
        serde_json::from_str(HOME_JSON).expect("home.json has its frame")
    }

    fn at(&self, x: f32, y: f32) -> Vec2 {
        self.frame.origin + self.frame.x * x + self.frame.y * y
    }

    /// The player's feet in the house's frame.
    fn local(&self, pos: Vec3) -> Vec3 {
        let d = pos.xy() - self.frame.origin;
        Vec3::new(d.dot(self.frame.x), d.dot(self.frame.y), pos.z - self.floor)
    }
}

fn home_world() -> World {
    World::from_json(WORLD_JSON)
        .and_then(|w| w.with_home(HOME_JSON))
        .expect("the world and the home parse")
}

fn player(state: &State) -> Player {
    match &state.phase {
        Phase::Exploring(e) => e.player,
        Phase::Title => panic!("not exploring"),
    }
}

fn waking(world: &World) -> State {
    update(world, init(1), Event::Start).0
}

fn wait(world: &World, state: State, seconds: f32) -> (State, Vec<Effect>) {
    (0..(seconds / STEP) as usize).fold((state, vec![]), |(s, seen), _| {
        let (s, new) = update(world, s, Event::Tick { dt: STEP });
        (s, seen.into_iter().chain(new).collect())
    })
}

/// Out of bed and standing beside it.
fn up(world: &World) -> State {
    let (state, _) = update(world, waking(world), Event::Interact);
    wait(world, state, 3.0).0
}

/// Head for each point in turn, giving up after `10 s`; every step must keep the body whole
/// (never airborne, never out of the rooms while `inside`).
fn walk(world: &World, home: &Placed, state: State, pace: Pace, points: &[(f32, f32)]) -> State {
    points.iter().fold(state, |state, &(x, y)| {
        let goal = home.at(x, y);
        let end = (0..600).try_fold(state, |s, _| {
            let to = goal - player(&s).pos.xy();
            if to.length() < 0.08 {
                return Err(Box::new(s));
            }
            let dir = to.normalize_or_zero();
            let (s, _) = update(
                world,
                s,
                Event::Move {
                    x: dir.x,
                    y: dir.y,
                    pace,
                },
            );
            Ok(update(world, s, Event::Tick { dt: STEP }).0)
        });
        match end {
            Err(there) => {
                let p = player(&there);
                assert!(
                    matches!(p.motion, Motion::Grounded { .. }),
                    "{:?} at ({x}, {y})",
                    p.motion
                );
                *there
            }
            Ok(stuck) => panic!(
                "stuck at {} on the way to ({x}, {y})",
                home.local(player(&stuck).pos)
            ),
        }
    })
}

/// From beside the bed to the hall inside the apartment's door.
const TO_THE_HALL: &[(f32, f32)] = &[
    (0.9, 7.0),
    (2.05, 7.0),
    (2.05, 4.9),
    (3.1, 4.9),
    (5.0, 5.55),
];

#[test]
fn the_day_begins_in_bed() {
    let world = home_world();
    let state = waking(&world);
    let p = player(&state);
    assert!(matches!(p.motion, Motion::Lying { .. }), "{:?}", p.motion);
    assert_eq!(
        world.setting(p.pos),
        Setting::Indoors {
            room: Room::Bedroom
        }
    );
    assert_eq!(view(&world, &state).prompt, Prompt::GetUp);
    // You may lie there as long as you like.
    let (later, effects) = wait(&world, state, 5.0);
    assert!(matches!(player(&later).motion, Motion::Lying { .. }));
    assert_eq!(player(&later).pos, p.pos);
    assert!(effects.is_empty(), "{effects:?}");
}

#[test]
fn getting_up_ends_on_your_feet_beside_the_bed() {
    let world = home_world();
    let home = Placed::new();
    let ways = [
        Event::Interact,
        Event::Jump,
        Event::Move {
            x: 1.0,
            y: 0.0,
            pace: Pace::Run,
        },
    ];
    for event in ways {
        let (state, _) = update(&world, waking(&world), event);
        // One tick for a move to be felt, then stop pushing.
        let (state, first) = update(&world, state, Event::Tick { dt: STEP });
        let (state, _) = update(
            &world,
            state,
            Event::Move {
                x: 0.0,
                y: 0.0,
                pace: Pace::Run,
            },
        );
        assert!(
            matches!(player(&state).motion, Motion::GettingUp { .. }),
            "{event:?}"
        );
        let (state, effects) = wait(&world, state, 3.0);
        let p = player(&state);
        assert!(
            matches!(p.motion, Motion::Grounded { .. }),
            "{event:?}: {:?}",
            p.motion
        );
        assert!(home.local(p.pos).z.abs() < 0.01);
        assert_eq!(
            first
                .iter()
                .chain(&effects)
                .filter(|e| **e == Effect::GotUp)
                .count(),
            1
        );
    }
}

#[test]
fn you_can_walk_from_the_bed_to_the_street() {
    let world = home_world();
    let home = Placed::new();
    let hall = walk(&world, &home, up(&world), Pace::Run, TO_THE_HALL);
    assert_eq!(
        world.setting(player(&hall).pos),
        Setting::Indoors {
            room: Room::EntranceHall
        }
    );
    let landing = walk(&world, &home, hall, Pace::Run, &[(6.2, 5.55), (7.37, 5.6)]);
    assert!(home.local(player(&landing).pos).z.abs() < 0.02);
    let below = walk(
        &world,
        &home,
        landing,
        Pace::Run,
        &[(7.37, 8.45), (6.25, 8.45), (6.25, 5.5), (6.25, 1.2)],
    );
    assert!((home.local(player(&below).pos).z + 2.74).abs() < 0.02);
    let street = walk(&world, &home, below, Pace::Run, &[(6.25, -0.8)]);
    let p = player(&street);
    assert_eq!(world.setting(p.pos), Setting::Outdoors);
    assert!((p.pos.z - world.land_height(p.pos.xy())).abs() < 0.02);
    // And home again, all the way to the bed.
    let back = walk(
        &world,
        &home,
        street,
        Pace::Run,
        &[
            (6.25, 5.5),
            (6.25, 8.45),
            (7.37, 8.45),
            (7.37, 5.6),
            (6.2, 5.55),
            (5.0, 5.55),
        ],
    );
    let bed = walk(
        &world,
        &home,
        back,
        Pace::Run,
        &[(3.1, 4.9), (2.05, 4.9), (2.05, 7.0), (0.9, 7.0)],
    );
    assert!(home.local(player(&bed).pos).z.abs() < 0.02);
}

#[test]
fn the_stairs_are_walked_not_fallen_down_even_in_a_hurry() {
    let world = home_world();
    let home = Placed::new();
    let state = walk(&world, &home, up(&world), Pace::Sprint, TO_THE_HALL);
    let state = walk(
        &world,
        &home,
        state,
        Pace::Sprint,
        &[(6.2, 5.55), (7.37, 5.6)],
    );
    let goal = home.at(7.37, 8.2);
    (0..200).fold(state, |s, _| {
        let to = (goal - player(&s).pos.xy()).clamp_length_max(1.0);
        let (s, _) = update(
            &world,
            s,
            Event::Move {
                x: to.x,
                y: to.y,
                pace: Pace::Sprint,
            },
        );
        let (s, _) = update(&world, s, Event::Tick { dt: STEP });
        assert!(
            matches!(player(&s).motion, Motion::Grounded { .. }),
            "fell at {}",
            home.local(player(&s).pos)
        );
        s
    });
}

#[test]
fn every_room_can_be_visited() {
    let world = home_world();
    let home = Placed::new();
    let visits: &[(Room, &[(f32, f32)])] = &[
        (Room::SecondBedroom, &[(0.9, 7.0), (2.05, 7.0), (3.4, 7.0)]),
        (
            Room::Bathroom,
            &[(0.9, 7.0), (2.05, 7.0), (2.05, 5.4), (1.1, 5.4)],
        ),
        (
            Room::Kitchen,
            &[(0.9, 7.0), (2.05, 7.0), (2.05, 3.0), (1.5, 1.5)],
        ),
        (
            Room::LivingRoom,
            &[(0.9, 7.0), (2.05, 7.0), (2.05, 4.9), (3.2, 4.9), (4.4, 3.2)],
        ),
        (Room::Corridor, &[(0.9, 7.0), (2.05, 6.0)]),
    ];
    let bed = up(&world);
    for (room, points) in visits {
        let there = walk(&world, &home, bed.clone(), Pace::Walk, points);
        assert_eq!(
            world.setting(player(&there).pos),
            Setting::Indoors { room: *room }
        );
    }
}

#[test]
fn the_water_is_carried_up_to_the_kitchen() {
    let world = home_world();
    let home = Placed::new();
    // Back in the street with a six-pack.
    let street = map_explore(up(&world), |e| Explore {
        player: Player {
            pos: world.spawn.pos.extend(world.land_height(world.spawn.pos)),
            ..e.player
        },
        day: Day {
            stage: Stage::Thirsty {
                carrying: Carrying::Water {
                    source: WaterSource::Bottled,
                },
            },
            ..e.day
        },
        ..e
    });
    assert_eq!(view(&world, &street).prompt, Prompt::Nothing);
    let hall = walk(
        &world,
        &home,
        street,
        Pace::Run,
        &[
            (6.25, 5.5),
            (6.25, 8.45),
            (7.37, 8.45),
            (7.37, 5.6),
            (6.2, 5.55),
            (5.0, 5.55),
        ],
    );
    assert_eq!(view(&world, &hall).prompt, Prompt::Nothing);
    let kitchen = walk(
        &world,
        &home,
        hall,
        Pace::Run,
        &[(3.1, 4.9), (2.05, 4.9), (2.05, 3.2)],
    );
    assert!(matches!(
        view(&world, &kitchen).prompt,
        Prompt::Use {
            spot: Spot::Kitchen,
            ..
        }
    ));
    let (asked, _) = update(&world, kitchen, Event::Interact);
    let (stored, effects) = update(&world, asked, Event::Choose { index: 0 });
    assert_eq!(effects, vec![Effect::EveningFell]);
    // Staying in is one press away, without going down to the street again.
    let (asked, _) = update(&world, stored, Event::Interact);
    let (_, effects) = update(&world, asked, Event::Choose { index: 0 });
    assert!(matches!(effects[..], [Effect::DayEnded { .. }]));
}

#[test]
fn the_bedroom_has_its_own_balcony_and_you_do_not_fall_off_it() {
    let world = home_world();
    let home = Placed::new();
    let state = walk(
        &world,
        &home,
        up(&world),
        Pace::Run,
        &[(-0.75, 6.9), (-0.75, 5.8)],
    );
    assert_eq!(world.setting(player(&state).pos), Setting::Outdoors);
    let out = home.at(-0.75, 0.0) - home.at(-0.75, 5.8);
    let dir = out.normalize();
    let pushed = (0..240).fold(state, |s, _| {
        let (s, _) = update(
            &world,
            s,
            Event::Move {
                x: dir.x,
                y: dir.y,
                pace: Pace::Sprint,
            },
        );
        update(&world, s, Event::Tick { dt: STEP }).0
    });
    let at = home.local(player(&pushed).pos);
    assert!(at.y > 5.18 && (at.z + 0.05).abs() < 0.02, "ended at {at}");
}

#[test]
fn the_stairs_go_on_up_to_the_roof_terrace() {
    let world = home_world();
    let home = Placed::new();
    let state = walk(&world, &home, up(&world), Pace::Run, TO_THE_HALL);
    let state = walk(
        &world,
        &home,
        state,
        Pace::Run,
        &[
            (6.25, 5.55),
            (6.25, 8.45),
            (7.37, 8.45),
            (7.35, 5.6),
            (7.35, 3.6),
        ],
    );
    let p = player(&state);
    assert!(
        (home.local(p.pos).z - 3.25).abs() < 0.03,
        "at {}",
        home.local(p.pos)
    );
    assert_eq!(world.setting(p.pos), Setting::Outdoors);
}

#[test]
fn indoors_you_neither_run_nor_climb() {
    let world = home_world();
    let home = Placed::new();
    let state = walk(&world, &home, up(&world), Pace::Walk, &[(0.9, 7.0)]);
    let dir = (home.at(0.9, 10.0) - home.at(0.9, 7.0)).normalize();
    // Against the wardrobe, as hard as you like.
    let state = (0..180).fold(state, |s, _| {
        let (s, _) = update(
            &world,
            s,
            Event::Move {
                x: dir.x,
                y: dir.y,
                pace: Pace::Sprint,
            },
        );
        let (s, _) = update(&world, s, Event::Tick { dt: STEP });
        assert!(player(&s).vel.length() < 4.0);
        s
    });
    let p = player(&state);
    assert!(
        matches!(p.motion, Motion::Grounded { .. }) && home.local(p.pos).z.abs() < 0.01,
        "{:?} at {}",
        p.motion,
        home.local(p.pos)
    );
    // Nor does a jump get your head through the ceiling, or you onto the furniture's far side.
    let (state, _) = update(&world, state, Event::Jump);
    (0..120).fold(state, |s, _| {
        let (s, _) = update(&world, s, Event::Tick { dt: STEP });
        assert!(home.local(player(&s).pos).z + HEIGHT <= 3.0 + 1e-3);
        s
    });
}

#[test]
fn the_front_door_is_on_the_street_and_home_is_there() {
    let world = home_world();
    let home = Placed::new();
    let door = home.local(world.spawn.pos.extend(0.0));
    assert!(
        door.y < -RADIUS && door.y > -1.5,
        "{} m from the wall",
        -door.y
    );
    assert!(world.roof_under(world.spawn.pos, f32::INFINITY).is_none());
}

#[test]
fn from_outside_the_house_is_as_solid_as_before() {
    // Sprinting at the street wall still climbs to the roof terrace, past the windows.
    let world = home_world();
    let home = Placed::new();
    let start = home.at(4.35, -0.8);
    let dir = home.frame.y;
    let (state, _) = update(
        &world,
        up(&world),
        Event::Teleport {
            x: start.x,
            y: start.y,
            below: None,
        },
    );
    let (state, _) = wait(&world, state, 1.0);
    let top = (0..600)
        .try_fold(state, |s, _| {
            let (s, _) = update(
                &world,
                s,
                Event::Move {
                    x: dir.x,
                    y: dir.y,
                    pace: Pace::Sprint,
                },
            );
            let (s, _) = update(&world, s, Event::Tick { dt: STEP });
            assert_eq!(
                world.setting(player(&s).pos),
                Setting::Outdoors,
                "came through the wall at {}",
                home.local(player(&s).pos)
            );
            if home.local(player(&s).pos).z > 3.2 {
                Err(())
            } else {
                Ok(s)
            }
        })
        .is_err();
    assert!(top, "never reached the terrace");
}

#[test]
fn teleporting_below_a_height_lands_in_the_room() {
    let world = home_world();
    let home = Placed::new();
    let to = home.at(4.0, 3.5);
    let (state, _) = update(
        &world,
        up(&world),
        Event::Teleport {
            x: to.x,
            y: to.y,
            below: Some(home.floor + 1.0),
        },
    );
    let (state, _) = wait(&world, state, 1.0);
    let feet = home.local(player(&state).pos);
    assert!(feet.z.abs() < 0.01, "{feet}");
}
