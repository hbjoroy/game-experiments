//! The first day, played through on the test world and checked against the real neighbourhood.

use glam::Vec2;
use proptest::prelude::*;

use crate::day::{
    self, Carrying, Cast, Cents, Choice, Cook, Day, Dinner, Dish, Fact, Heard, POCKET_MONEY, Spot,
    Stage, Venue, Verdict, WaterSource,
};
use crate::script;
use crate::tests::{explore, exploring_at, inside_any_wall, map_explore, real_world, test_world};
use crate::view::Prompt;
use crate::{
    Activity, Effect, Event, Explore, Gait, Ground, Motion, Pace, State, World, update, view,
};

const NEIGHBOURHOOD_JSON: &str = include_str!("../../../assets/source/neighbourhood.json");

/// The test world with the cast on the flat ground south-east of the houses and the machine
/// west of them. The street door is the spawn, at (-5, 3), and the kitchen a room further along.
fn world() -> World {
    let person = |id: &str, x: f32, y: f32| {
        format!(
            r#"{{ "id": "{id}", "name": "{id}", "pos": [{x}, {y}], "facing": 0,
                 "lines": {{ "stranger": ["hello"], "acquainted": ["again"], "friend": ["friend"] }} }}"#
        )
    };
    let people = [
        person("katerina", 15.0, -15.0),
        person("giorgos", 22.0, -15.0),
        person("vangelis", 15.0, -20.0),
        person("rena", 22.0, -20.0),
    ]
    .join(",");
    let home = r#"{ "building": 99,
        "bed": { "lie": [-5, -12, 0.5], "beside": [-5, -11, 0], "heading": 0, "look": 0 },
        "door": { "pos": [-5, 3], "facing": 0 },
        "rooms": [{ "room": "Kitchen", "footprint": [[-7,-7],[-4,-7],[-4,-4],[-7,-4]], "bottom": -0.1, "top": 3 }],
        "solids": [] }"#;
    test_world()
        .with_home(home)
        .expect("test home parses")
        .with_neighbourhood(&format!(
            r#"{{ "people": [{people}], "kiosk": {{ "pos": [8, -18] }} }}"#
        ))
        .expect("test neighbourhood parses")
}

const DOOR: Vec2 = Vec2::new(-5.0, 3.0);
const KITCHEN: Vec2 = Vec2::new(-5.0, -5.0);
const KIOSK: Vec2 = Vec2::new(8.0, -18.0);

fn beside(world: &World, cast: Cast) -> Vec2 {
    world
        .person_ids()
        .filter_map(|id| world.person(id))
        .find(|p| p.id == cast.id())
        .map(|p| p.pos - Vec2::new(1.5, 0.0))
        .expect("the cast is in the world")
}

fn stand(state: State, at: Vec2) -> State {
    map_explore(state, |e| Explore {
        player: crate::Player {
            pos: at.extend(0.0),
            motion: Motion::Grounded { gait: Gait::Idle },
            ..e.player
        },
        ..e
    })
}

/// Press interact until the talking is over (or once, at a spot).
fn interact(world: &World, state: State) -> (State, Vec<Effect>) {
    let (state, effects) = update(world, state, Event::Interact);
    std::iter::successors(Some((state, effects)), |(state, effects)| {
        matches!(explore(state).activity, Activity::Talking { .. }).then(|| {
            let (next, more) = update(world, state.clone(), Event::Interact);
            (next, effects.iter().copied().chain(more).collect())
        })
    })
    .last()
    .expect("at least the first press")
}

fn talk_to(world: &World, state: State, cast: Cast) -> (State, Vec<Effect>) {
    interact(world, stand(state, beside(world, cast)))
}

fn pick(world: &World, state: State, choice: Choice) -> (State, Vec<Effect>) {
    let Activity::Choosing { venue } = explore(&state).activity else {
        panic!("no choices are open: {:?}", explore(&state).activity);
    };
    let index = day::options(&explore(&state).day, venue)
        .iter()
        .position(|&c| c == choice)
        .unwrap_or_else(|| panic!("{choice:?} is not on offer"));
    update(
        world,
        state,
        Event::Choose {
            index: u8::try_from(index).expect("few options"),
        },
    )
}

fn today(state: &State) -> &Day {
    &explore(state).day
}

fn morning(world: &World) -> State {
    stand(exploring_at(world, DOOR.x, DOOR.y, 0.0), DOOR)
}

// --- the two ways through the day ---------------------------------------------------------------

#[test]
fn the_local_way_earns_every_star() {
    let world = world();
    let state = morning(&world);
    // The empty bottles are no use until somebody has told you about the machine.
    let (state, effects) = interact(&world, stand(state, KITCHEN));
    assert_eq!(effects, vec![]);
    assert_eq!(explore(&state).activity, Activity::Roaming);

    let (state, effects) = talk_to(&world, state, Cast::Katerina);
    assert!(effects.contains(&Effect::Learned {
        fact: Fact::WaterKiosk
    }));
    assert_eq!(explore(&state).activity, Activity::Roaming);

    let (state, _) = interact(&world, stand(state, KITCHEN));
    let (state, effects) = pick(&world, state, Choice::TakeBottles);
    assert_eq!(effects, vec![Effect::TookBottles]);

    let (state, _) = interact(&world, stand(state, KIOSK - Vec2::X));
    let (state, effects) = pick(&world, state, Choice::FillBottles);
    assert_eq!(
        effects,
        vec![
            Effect::Paid { amount: Cents(50) },
            Effect::GotWater {
                source: WaterSource::Filtered
            }
        ]
    );

    let (state, _) = interact(&world, stand(state, KITCHEN));
    let (state, effects) = pick(&world, state, Choice::StoreWater);
    assert_eq!(effects, vec![Effect::EveningFell]);

    let (state, effects) = talk_to(&world, state, Cast::Rena);
    assert!(effects.contains(&Effect::Learned {
        fact: Fact::FreshCatch
    }));

    let (state, _) = talk_to(&world, state, Cast::Vangelis);
    let (state, effects) = pick(
        &world,
        state,
        Choice::Order {
            dish: Dish::RedMullet,
        },
    );
    assert_eq!(
        effects,
        vec![
            Effect::Paid {
                amount: Cents(1600)
            },
            Effect::Ate {
                dish: Dish::RedMullet
            }
        ]
    );

    let (state, effects) = talk_to(&world, state, Cast::Rena);
    assert!(effects.contains(&Effect::Learned {
        fact: Fact::Electrician
    }));

    let (state, _) = interact(&world, stand(state, DOOR));
    let (state, effects) = pick(&world, state, Choice::EndDay);
    assert_eq!(effects, vec![Effect::DayEnded { stars: 5 }]);
    assert_eq!(today(&state).purse, Cents(4000 - 50 - 1600));
    assert_eq!(
        today(&state).notebook,
        vec![Fact::WaterKiosk, Fact::FreshCatch, Fact::Electrician]
    );
    assert!(matches!(today(&state).stage, Stage::Night { met: 3, .. }));

    let summary = view(&world, &state)
        .day
        .and_then(|d| d.summary)
        .expect("the terrace card is up");
    assert_eq!(summary.stars, 5);
    assert_eq!(summary.spent, Cents(1650));
    assert!(summary.lines.iter().all(|l| l.star && !l.text.is_empty()));
    // The day is over: home has nothing more to offer.
    let (state, effects) = interact(&world, stand(state, DOOR));
    assert_eq!(effects, vec![]);
    assert_eq!(explore(&state).activity, Activity::Roaming);
}

#[test]
fn the_tourist_way_still_ends_on_the_terrace() {
    let world = world();
    let (state, effects) = talk_to(&world, morning(&world), Cast::Giorgos);
    assert!(!effects.iter().any(|e| matches!(e, Effect::Learned { .. })));
    let (state, effects) = pick(&world, state, Choice::BuyBottledWater);
    assert_eq!(
        effects,
        vec![
            Effect::Paid { amount: Cents(450) },
            Effect::GotWater {
                source: WaterSource::Bottled
            }
        ]
    );
    let (state, _) = interact(&world, stand(state, KITCHEN));
    let (state, _) = pick(&world, state, Choice::StoreWater);
    let (state, _) = talk_to(&world, state, Cast::Vangelis);
    let (state, _) = pick(
        &world,
        state,
        Choice::Order {
            dish: Dish::Swordfish,
        },
    );
    let (state, _) = interact(&world, stand(state, DOOR));
    let (state, effects) = pick(&world, state, Choice::EndDay);
    assert_eq!(effects, vec![Effect::DayEnded { stars: 1 }]);
    assert_eq!(today(&state).purse, Cents(4000 - 450 - 2200));
    assert_eq!(
        day::verdict(today(&state).stage),
        vec![
            Verdict::Home,
            Verdict::TouristWater,
            Verdict::FrozenFish,
            Verdict::KeptToYourself,
            Verdict::FewFaces
        ]
    );
}

#[test]
fn the_neighbour_teases_you_about_the_six_pack_and_tells_you_anyway() {
    let world = world();
    let (state, _) = talk_to(&world, morning(&world), Cast::Giorgos);
    let (state, _) = pick(&world, state, Choice::BuyBottledWater);
    let (state, effects) = talk_to(&world, state, Cast::Katerina);
    assert!(effects.contains(&Effect::Learned {
        fact: Fact::WaterKiosk
    }));
    assert!(matches!(
        today(&state).stage,
        Stage::Thirsty {
            carrying: Carrying::Water {
                source: WaterSource::Bottled
            }
        }
    ));
}

#[test]
fn finding_the_machine_yourself_teaches_you_about_it() {
    let world = world();
    let (state, effects) = interact(&world, stand(morning(&world), KIOSK - Vec2::X));
    assert_eq!(
        effects,
        vec![Effect::Learned {
            fact: Fact::WaterKiosk
        }]
    );
    // No bottles yet, so nothing to choose; and it has nothing more to tell.
    assert_eq!(explore(&state).activity, Activity::Roaming);
    let (_, effects) = interact(&world, state);
    assert_eq!(effects, vec![]);
}

#[test]
fn staying_in_is_allowed() {
    let world = world();
    let (state, _) = talk_to(&world, morning(&world), Cast::Giorgos);
    let (state, _) = pick(&world, state, Choice::BuyBottledWater);
    let (state, _) = interact(&world, stand(state, KITCHEN));
    let (state, _) = pick(&world, state, Choice::StoreWater);
    let (state, _) = interact(&world, state);
    let (state, effects) = pick(&world, state, Choice::EndDay);
    assert_eq!(effects, vec![Effect::DayEnded { stars: 1 }]);
    assert!(day::verdict(today(&state).stage).contains(&Verdict::NoSupper));
}

#[test]
fn the_water_goes_in_the_kitchen_not_on_the_doorstep() {
    let world = world();
    let (state, _) = talk_to(&world, morning(&world), Cast::Giorgos);
    let (state, _) = pick(&world, state, Choice::BuyBottledWater);
    let at_the_door = stand(state.clone(), DOOR);
    assert_eq!(view(&world, &at_the_door).prompt, Prompt::Nothing);
    let (after, effects) = interact(&world, at_the_door);
    assert_eq!(effects, vec![]);
    assert!(matches!(today(&after).stage, Stage::Thirsty { .. }));
    let kitchen = Prompt::Use {
        spot: Spot::Kitchen,
        name: "the kitchen",
    };
    assert_eq!(view(&world, &stand(state.clone(), KITCHEN)).prompt, kitchen);
    // Neither from the street under it nor from the roof over it.
    for z in [-3.0, 3.3] {
        let outside = map_explore(stand(state.clone(), KITCHEN), |e| Explore {
            player: crate::Player {
                pos: KITCHEN.extend(z),
                ..e.player
            },
            ..e
        });
        assert_eq!(view(&world, &outside).prompt, Prompt::Nothing);
    }
}

// --- choosing -----------------------------------------------------------------------------------

fn at_the_mini_market(world: &World) -> State {
    let (state, _) = talk_to(world, morning(world), Cast::Giorgos);
    assert_eq!(
        explore(&state).activity,
        Activity::Choosing {
            venue: Venue::With {
                cast: Cast::Giorgos
            }
        }
    );
    state
}

#[test]
fn a_choice_that_is_not_there_does_nothing() {
    let world = world();
    let state = at_the_mini_market(&world);
    let (after, effects) = update(&world, state.clone(), Event::Choose { index: 7 });
    assert_eq!(effects, vec![]);
    assert_eq!(after, state);
    // And with no choices open, choosing is ignored.
    let roaming = morning(&world);
    let (after, effects) = update(&world, roaming.clone(), Event::Choose { index: 0 });
    assert_eq!(effects, vec![]);
    assert_eq!(after, roaming);
}

#[test]
fn not_now_and_walking_off_cost_nothing() {
    let world = world();
    let state = at_the_mini_market(&world);
    let (declined, effects) = pick(&world, state.clone(), Choice::NotNow);
    assert_eq!(effects, vec![]);
    assert_eq!(explore(&declined).activity, Activity::Roaming);
    assert_eq!(today(&declined).purse, POCKET_MONEY);

    let walk = Event::Move {
        x: -1.0,
        y: 0.0,
        pace: Pace::Walk,
    };
    let (walked, effects) = update(&world, state, walk);
    assert_eq!(effects, vec![]);
    assert_eq!(explore(&walked).activity, Activity::Roaming);
    assert_eq!(today(&walked), &Day::default());
}

#[test]
fn nobody_moves_while_choosing() {
    let world = world();
    let state = at_the_mini_market(&world);
    let before = explore(&state).player.pos;
    let (state, _) = crate::update_all(
        &world,
        state,
        std::iter::repeat_n(Event::Tick { dt: 1.0 / 60.0 }, 30),
    );
    assert_eq!(explore(&state).player.pos, before);
}

#[test]
fn an_empty_purse_buys_nothing() {
    let poor = Day {
        purse: Cents(100),
        ..Day::default()
    };
    let (after, effects) = day::choose(poor.clone(), Choice::BuyBottledWater, 0);
    assert_eq!(effects, vec![Effect::CannotAfford]);
    assert_eq!(after, poor);
}

#[test]
fn thanking_the_cook_only_counts_after_dinner() {
    let (day, effects) = day::heard(Day::default(), Heard::Thanks);
    assert_eq!(effects, vec![]);
    assert_eq!(day, Day::default());
}

// --- the view and the words ---------------------------------------------------------------------

#[test]
fn the_view_shows_what_is_said_and_what_can_be_chosen() {
    let world = world();
    let state = stand(morning(&world), beside(&world, Cast::Giorgos));
    let (state, _) = update(&world, state, Event::Interact);
    let shown = view(&world, &state);
    assert!(shown.speech.is_some_and(|s| s.contains("Kalimera")));
    let state = at_the_mini_market(&world);
    let day = view(&world, &state).day.expect("exploring has a day");
    assert_eq!(day.purse, POCKET_MONEY);
    assert_eq!(day.options.len(), 2);
    assert_eq!(day.options[0].cost, Cents(450));
    assert!(!day.heading.is_empty() && !day.objective.is_empty());
    assert!(day.summary.is_none());
}

fn every_stage() -> Vec<Stage> {
    let waters = [WaterSource::Bottled, WaterSource::Filtered];
    let dishes = [Dish::Swordfish, Dish::RedMullet, Dish::Salad];
    let dinners: Vec<Dinner> = std::iter::once(Dinner::NotYet)
        .chain(dishes.into_iter().flat_map(|dish| {
            [Cook::Unthanked, Cook::Thanked].map(|cook| Dinner::Eaten { dish, cook })
        }))
        .collect();
    let carrying = [Carrying::Nothing, Carrying::EmptyBottles]
        .into_iter()
        .chain(waters.map(|source| Carrying::Water { source }));
    carrying
        .map(|carrying| Stage::Thirsty { carrying })
        .chain(waters.into_iter().flat_map(|water| {
            dinners.clone().into_iter().flat_map(move |dinner| {
                [
                    Stage::Evening { water, dinner },
                    Stage::Night {
                        water,
                        dinner,
                        met: 0,
                    },
                    Stage::Night {
                        water,
                        dinner,
                        met: 5,
                    },
                ]
            })
        }))
        .collect()
}

fn every_venue() -> Vec<Venue> {
    [Spot::Door, Spot::Kitchen, Spot::Kiosk]
        .map(|spot| Venue::At { spot })
        .into_iter()
        .chain(Cast::ALL.map(|cast| Venue::With { cast }))
        .collect()
}

const FACTS: [Fact; 3] = [Fact::WaterKiosk, Fact::FreshCatch, Fact::Electrician];

#[test]
fn nothing_is_left_without_words() {
    let notebooks = [vec![], FACTS.to_vec()];
    every_stage()
        .into_iter()
        .flat_map(|stage| {
            notebooks.clone().map(|notebook| Day {
                stage,
                notebook,
                ..Day::default()
            })
        })
        .for_each(|day| {
            assert_ne!(script::objective(&day), "");
            for venue in every_venue() {
                let options = day::options(&day, venue);
                assert!(
                    options.is_empty() || !script::heading(&day, &options).is_empty(),
                    "no heading for {options:?}"
                );
                assert!(options.iter().all(|&c| !script::label(&day, c).is_empty()));
                // Every offer can be taken: choosing it is never a silent no-op, except "not now".
                options
                    .iter()
                    .filter(|&&c| c != Choice::NotNow)
                    .for_each(|&c| {
                        let (after, effects) = day::choose(day.clone(), c, 0);
                        assert!(
                            !effects.is_empty() && after != day,
                            "{c:?} did nothing at {:?}",
                            day.stage
                        );
                    });
            }
            for cast in Cast::ALL {
                assert!(script::speech(&day, cast).is_none_or(|s| !s.lines.is_empty()));
            }
            let lines = day::verdict(day.stage);
            assert!(lines.iter().all(|&v| !script::verdict(v).is_empty()));
            assert_eq!(matches!(day.stage, Stage::Night { .. }), !lines.is_empty());
        });
    for fact in FACTS {
        let (title, text) = script::note(fact);
        assert!(!title.is_empty() && !text.is_empty());
    }
}

// --- invariants ---------------------------------------------------------------------------------

#[derive(Debug, Clone, Copy)]
enum Step {
    Choose(Choice),
    Visit(Spot),
    Hear(Heard),
}

fn arb_step() -> impl Strategy<Value = Step> {
    let dish = prop_oneof![
        Just(Dish::Swordfish),
        Just(Dish::RedMullet),
        Just(Dish::Salad)
    ];
    let choice = prop_oneof![
        Just(Choice::TakeBottles),
        Just(Choice::BuyBottledWater),
        Just(Choice::FillBottles),
        Just(Choice::StoreWater),
        dish.prop_map(|dish| Choice::Order { dish }),
        Just(Choice::EndDay),
        Just(Choice::NotNow),
    ];
    let heard = prop_oneof![
        Just(Heard::Nothing),
        Just(Heard::Thanks),
        Just(Heard::Learn(Fact::WaterKiosk)),
        Just(Heard::Learn(Fact::FreshCatch)),
    ];
    prop_oneof![
        4 => choice.prop_map(Step::Choose),
        1 => prop_oneof![Just(Spot::Door), Just(Spot::Kitchen), Just(Spot::Kiosk)].prop_map(Step::Visit),
        2 => heard.prop_map(Step::Hear),
    ]
}

const fn rank(stage: Stage) -> u8 {
    match stage {
        Stage::Thirsty { .. } => 0,
        Stage::Evening { .. } => 1,
        Stage::Night { .. } => 2,
    }
}

proptest! {
    #[test]
    fn the_day_only_moves_forward_and_money_only_goes_out(
        steps in proptest::collection::vec(arb_step(), 0..60),
        met in 0u8..8,
    ) {
        let end = steps.into_iter().try_fold(Day::default(), |day, step| {
            let (next, effects) = match step {
                Step::Choose(choice) => day::choose(day.clone(), choice, met),
                Step::Visit(spot) => day::visit(day.clone(), spot),
                Step::Hear(heard) => day::heard(day.clone(), heard),
            };
            let paid: u32 = effects
                .iter()
                .map(|e| match e {
                    Effect::Paid { amount } => amount.0,
                    _ => 0,
                })
                .sum();
            prop_assert_eq!(next.purse.0 + paid, day.purse.0);
            prop_assert!(rank(next.stage) >= rank(day.stage));
            prop_assert!(next.notebook.starts_with(&day.notebook));
            prop_assert!(FACTS.iter().all(|f| next.notebook.iter().filter(|n| *n == f).count() <= 1));
            // After the terrace nothing is bought or undone (you can still learn things).
            if matches!(day.stage, Stage::Night { .. }) {
                prop_assert_eq!((next.stage, next.purse), (day.stage, day.purse));
            }
            Ok(next)
        })?;
        let stars = day::stars(end.stage);
        if matches!(end.stage, Stage::Night { .. }) {
            prop_assert!((1..=5).contains(&stars));
        } else {
            prop_assert_eq!(stars, 0);
        }
    }
}

// --- the real neighbourhood ---------------------------------------------------------------------

fn real_neighbourhood() -> World {
    real_world()
        .with_neighbourhood(NEIGHBOURHOOD_JSON)
        .expect("neighbourhood.json parses")
}

#[test]
fn the_real_neighbourhood_is_walkable_and_close_to_home() {
    let town = real_world();
    let world = real_neighbourhood();
    let home = world.spawn.pos;
    // Nobody already in town changes id.
    assert!(
        town.person_ids()
            .all(|id| town.person(id).map(|p| &p.id) == world.person(id).map(|p| &p.id))
    );
    let cast: Vec<Vec2> = Cast::ALL
        .into_iter()
        .map(|cast| beside(&world, cast) + Vec2::new(1.5, 0.0))
        .collect();
    let kiosk = world.kiosk.expect("the machine has a place");
    let clear = |p: Vec2| {
        let z = world.land_height(p);
        matches!(world.ground_at(p), Ground::Land(_))
            && !inside_any_wall(&world, p.extend(z + 0.1))
            && !inside_any_wall(&world, p.extend(z + 1.5))
    };
    cast.iter().chain([&kiosk, &home]).for_each(|&p| {
        assert!(clear(p), "{p} is not open ground");
        // Room to stand around it.
        let around = (0..8)
            .map(|i| p + Vec2::from_angle(std::f32::consts::FRAC_PI_4 * i as f32) * 1.2)
            .filter(|&q| clear(q))
            .count();
        assert!(around >= 5, "{p} is hemmed in ({around}/8 clear)");
        assert!(p.distance(home) < 110.0, "{p} is outside the circle");
    });
    // Nobody stands where talking to them and using a spot (or each other) get mixed up.
    let apart = 2.0 * crate::social::TALK_RANGE;
    let everybody: Vec<Vec2> = world
        .person_ids()
        .filter_map(|id| world.person(id))
        .map(|p| p.pos)
        .collect();
    everybody.iter().enumerate().for_each(|(i, &a)| {
        everybody
            .iter()
            .skip(i + 1)
            .for_each(|&b| assert!(a.distance(b) > apart, "{a} and {b} crowd each other"));
        for s in [kiosk, home] {
            assert!(a.distance(s) > apart, "{a} crowds the spot at {s}");
        }
    });
}

#[test]
fn the_real_morning_starts_at_the_front_door() {
    let world = real_neighbourhood();
    let (state, _) = update(&world, crate::init(1), Event::Start);
    assert_eq!(
        day::spot_near(&world, &explore(&state).player),
        Some(Spot::Door)
    );
    assert_eq!(today(&state), &Day::default());
}
