//! The first day as a home owner: no drinking water in the morning, dinner out in the evening,
//! and the terrace at night, where the day is scored.
//!
//! The same need has a tourist way and a local way, and the difference is who you talked to.
//! Everything here is pure: a [`Day`] goes in, the next [`Day`] and some [`Effect`]s come out.
//! Who stands where is the world's business (`neighbourhood.json`); this module only knows the
//! cast by their ids. The words people say are in [`crate::script`].

use glam::{Vec2, Vec3Swizzles};
use serde::{Deserialize, Serialize};

use crate::home::{Room, Setting};
use crate::model::{Effect, Familiarity, Motion, Player};
use crate::world::{PersonId, World};

/// Money, in euro cents.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Default, Serialize, Deserialize)]
pub struct Cents(pub u32);

impl Cents {
    /// What is left after paying `cost`, if there is enough.
    #[must_use]
    pub const fn pay(self, cost: Cents) -> Option<Cents> {
        match self.0.checked_sub(cost.0) {
            Some(left) => Some(Cents(left)),
            None => None,
        }
    }
}

/// What you set out with on the first morning.
pub const POCKET_MONEY: Cents = Cents(4000);

/// How close you must stand to a spot to use it.
pub const SPOT_RANGE: f32 = 2.4;

/// People met (no longer strangers) that make a day feel like you belong a little.
const FACES_FOR_A_STAR: usize = 3;

#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Day {
    pub stage: Stage,
    pub purse: Cents,
    /// What you have learned, in the order you learned it.
    pub notebook: Vec<Fact>,
}

impl Default for Day {
    fn default() -> Day {
        Day {
            stage: Stage::Thirsty {
                carrying: Carrying::Nothing,
            },
            purse: POCKET_MONEY,
            notebook: Vec::new(),
        }
    }
}

impl Day {
    #[must_use]
    pub fn knows(&self, fact: Fact) -> bool {
        self.notebook.contains(&fact)
    }
}

/// Where the day has got to. It only ever moves forward.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Stage {
    /// Morning: there is no drinking water in the house.
    Thirsty { carrying: Carrying },
    /// The water is home and the evening is free.
    Evening { water: WaterSource, dinner: Dinner },
    /// On the terrace: the day is over and scored.
    Night {
        water: WaterSource,
        dinner: Dinner,
        /// People who were no longer strangers when the day ended.
        met: u8,
    },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Carrying {
    Nothing,
    EmptyBottles,
    Water { source: WaterSource },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum WaterSource {
    /// A six-pack from the mini-market.
    Bottled,
    /// Your own bottles, filled at the machine.
    Filtered,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Dinner {
    NotYet,
    Eaten { dish: Dish, cook: Cook },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Dish {
    /// What the waiter recommends: the dearest thing on the menu, and frozen.
    Swordfish,
    /// What came off the boat this morning.
    RedMullet,
    /// Salad and a carafe of house wine: honest and cheap.
    Salad,
}

/// Whether you went to the kitchen afterwards.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Cook {
    Unthanked,
    Thanked,
}

/// Something worth knowing. These are the real progress.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Fact {
    /// The filtered-water machine by the water works.
    WaterKiosk,
    /// At the fish taverna, ask at the counter what came in today.
    FreshCatch,
    /// Who to call when something breaks.
    Electrician,
}

/// The people the first day turns on, by their ids in `neighbourhood.json`.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Cast {
    /// The neighbour across the lane.
    Katerina,
    /// Keeps the mini-market on the corner.
    Giorgos,
    /// Waits tables at the fish taverna.
    Vangelis,
    /// Cooks there, and keeps the fish counter.
    Rena,
}

impl Cast {
    pub const ALL: [Cast; 4] = [Cast::Katerina, Cast::Giorgos, Cast::Vangelis, Cast::Rena];

    #[must_use]
    pub const fn id(self) -> &'static str {
        match self {
            Cast::Katerina => "katerina",
            Cast::Giorgos => "giorgos",
            Cast::Vangelis => "vangelis",
            Cast::Rena => "rena",
        }
    }

    /// The part a person plays, if any.
    #[must_use]
    pub fn of(world: &World, person: PersonId) -> Option<Cast> {
        let id = world.person(person)?.id.as_str();
        Cast::ALL.into_iter().find(|c| c.id() == id)
    }
}

/// A place where something can be done without anybody there.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Spot {
    /// Your own front door, on the street: home for the night.
    Door,
    /// Your own kitchen, upstairs: anywhere in the room will do.
    Kitchen,
    /// The water machine.
    Kiosk,
}

/// Who or what is offering the choices.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Venue {
    At { spot: Spot },
    With { cast: Cast },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind", rename_all_fields = "camelCase")]
pub enum Choice {
    /// Pick up the crate of empty bottles in the kitchen.
    TakeBottles,
    /// A six-pack at the mini-market.
    BuyBottledWater,
    /// Fill your own bottles at the machine.
    FillBottles,
    /// Put the water in the kitchen: the morning's errand is done.
    StoreWater,
    Order {
        dish: Dish,
    },
    /// Sit down on the terrace (or stay in): the day ends.
    EndDay,
    NotNow,
}

impl Choice {
    #[must_use]
    pub const fn cost(self) -> Cents {
        match self {
            Choice::BuyBottledWater => Cents(450),
            Choice::FillBottles => Cents(50),
            Choice::Order { dish } => match dish {
                Dish::Swordfish => Cents(2200),
                Dish::RedMullet => Cents(1600),
                Dish::Salad => Cents(1100),
            },
            Choice::TakeBottles | Choice::StoreWater | Choice::EndDay | Choice::NotNow => Cents(0),
        }
    }
}

/// What a conversation leaves you with once the last line is said.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Heard {
    Nothing,
    Learn(Fact),
    /// You thanked the cook, and she told you something.
    Thanks,
}

/// The spot the player could use right now, if any. The kitchen is a room you are in; the others,
/// like talking, take standing on the street beside them.
#[must_use]
pub fn spot_near(world: &World, player: &Player) -> Option<Spot> {
    let here = player.pos.xy();
    let near = |pos: Vec2| pos.distance(here) <= SPOT_RANGE;
    match (player.motion, world.setting(player.pos)) {
        (
            Motion::Grounded { .. },
            Setting::Indoors {
                room: Room::Kitchen,
            },
        ) => Some(Spot::Kitchen),
        (Motion::Grounded { .. }, _) if player.pos.z < world.land_height(here) + 1.0 => world
            .kiosk
            .filter(|&k| near(k))
            .map(|_| Spot::Kiosk)
            .or_else(|| near(world.spawn.pos).then_some(Spot::Door)),
        _ => None,
    }
}

/// What is on offer. An empty list means there is nothing to do there now.
#[must_use]
pub fn options(day: &Day, venue: Venue) -> Vec<Choice> {
    match (venue, day.stage) {
        (
            Venue::At {
                spot: Spot::Kitchen,
            },
            Stage::Thirsty {
                carrying: Carrying::Nothing,
            },
        ) if day.knows(Fact::WaterKiosk) => vec![Choice::TakeBottles, Choice::NotNow],
        (
            Venue::At {
                spot: Spot::Kitchen,
            },
            Stage::Thirsty {
                carrying: Carrying::Water { .. },
            },
        ) => vec![Choice::StoreWater],
        (
            Venue::At {
                spot: Spot::Door | Spot::Kitchen,
            },
            Stage::Evening { .. },
        ) => vec![Choice::EndDay, Choice::NotNow],
        (
            Venue::At { spot: Spot::Kiosk },
            Stage::Thirsty {
                carrying: Carrying::EmptyBottles,
            },
        ) => vec![Choice::FillBottles, Choice::NotNow],
        (
            Venue::With {
                cast: Cast::Giorgos,
            },
            Stage::Thirsty {
                carrying: Carrying::Nothing | Carrying::EmptyBottles,
            },
        ) => vec![Choice::BuyBottledWater, Choice::NotNow],
        (
            Venue::With {
                cast: Cast::Vangelis,
            },
            Stage::Evening {
                dinner: Dinner::NotYet,
                ..
            },
        ) => vec![
            Choice::Order {
                dish: Dish::Swordfish,
            },
            Choice::Order {
                dish: Dish::RedMullet,
            },
            Choice::Order { dish: Dish::Salad },
            Choice::NotNow,
        ],
        (
            Venue::At {
                spot: Spot::Door | Spot::Kitchen | Spot::Kiosk,
            }
            | Venue::With {
                cast: Cast::Katerina | Cast::Giorgos | Cast::Vangelis | Cast::Rena,
            },
            Stage::Thirsty { .. } | Stage::Evening { .. } | Stage::Night { .. },
        ) => vec![],
    }
}

/// Walking up to a spot and looking at it: the machine explains itself, if you find it.
#[must_use]
pub fn visit(day: Day, spot: Spot) -> (Day, Vec<Effect>) {
    match spot {
        Spot::Kiosk => learn(day, Fact::WaterKiosk),
        Spot::Door | Spot::Kitchen => (day, vec![]),
    }
}

/// Whether using the spot would do anything at all.
#[must_use]
pub fn worth_visiting(day: &Day, spot: Spot) -> bool {
    let news = match spot {
        Spot::Kiosk => !day.knows(Fact::WaterKiosk),
        Spot::Door | Spot::Kitchen => false,
    };
    news || !options(day, Venue::At { spot }).is_empty()
}

/// What hearing someone out leaves you with.
#[must_use]
pub fn heard(day: Day, heard: Heard) -> (Day, Vec<Effect>) {
    match (heard, day.stage) {
        (Heard::Nothing, _) => (day, vec![]),
        (Heard::Learn(fact), _) => learn(day, fact),
        (
            Heard::Thanks,
            Stage::Evening {
                water,
                dinner: Dinner::Eaten { dish, .. },
            },
        ) => learn(
            Day {
                stage: Stage::Evening {
                    water,
                    dinner: Dinner::Eaten {
                        dish,
                        cook: Cook::Thanked,
                    },
                },
                ..day
            },
            Fact::Electrician,
        ),
        (Heard::Thanks, Stage::Thirsty { .. } | Stage::Evening { .. } | Stage::Night { .. }) => {
            (day, vec![])
        }
    }
}

/// Make a choice. `met` is how many people are no longer strangers (it only matters at the end
/// of the day). A choice that is not on offer changes nothing.
#[must_use]
pub fn choose(day: Day, choice: Choice, met: u8) -> (Day, Vec<Effect>) {
    let cost = choice.cost();
    let Some(purse) = day.purse.pay(cost) else {
        return (day, vec![Effect::CannotAfford]);
    };
    let paid = (cost > Cents(0)).then_some(Effect::Paid { amount: cost });
    let (stage, done) = match (day.stage, choice) {
        (
            Stage::Thirsty {
                carrying: Carrying::Nothing,
            },
            Choice::TakeBottles,
        ) => (
            Stage::Thirsty {
                carrying: Carrying::EmptyBottles,
            },
            Some(Effect::TookBottles),
        ),
        (
            Stage::Thirsty {
                carrying: Carrying::Nothing | Carrying::EmptyBottles,
            },
            Choice::BuyBottledWater,
        ) => got_water(WaterSource::Bottled),
        (
            Stage::Thirsty {
                carrying: Carrying::EmptyBottles,
            },
            Choice::FillBottles,
        ) => got_water(WaterSource::Filtered),
        (
            Stage::Thirsty {
                carrying: Carrying::Water { source },
            },
            Choice::StoreWater,
        ) => (
            Stage::Evening {
                water: source,
                dinner: Dinner::NotYet,
            },
            Some(Effect::EveningFell),
        ),
        (
            Stage::Evening {
                water,
                dinner: Dinner::NotYet,
            },
            Choice::Order { dish },
        ) => (
            Stage::Evening {
                water,
                dinner: Dinner::Eaten {
                    dish,
                    cook: Cook::Unthanked,
                },
            },
            Some(Effect::Ate { dish }),
        ),
        (Stage::Evening { water, dinner }, Choice::EndDay) => {
            let night = Stage::Night { water, dinner, met };
            (
                night,
                Some(Effect::DayEnded {
                    stars: stars(night),
                }),
            )
        }
        // Not on offer at this stage (or "not now"): nothing happens, and nothing is paid.
        (
            stage @ (Stage::Thirsty { .. } | Stage::Evening { .. } | Stage::Night { .. }),
            Choice::TakeBottles
            | Choice::BuyBottledWater
            | Choice::FillBottles
            | Choice::StoreWater
            | Choice::Order { .. }
            | Choice::EndDay
            | Choice::NotNow,
        ) => return (Day { stage, ..day }, vec![]),
    };
    (
        Day {
            stage,
            purse,
            ..day
        },
        paid.into_iter().chain(done).collect(),
    )
}

const fn got_water(source: WaterSource) -> (Stage, Option<Effect>) {
    (
        Stage::Thirsty {
            carrying: Carrying::Water { source },
        },
        Some(Effect::GotWater { source }),
    )
}

fn learn(day: Day, fact: Fact) -> (Day, Vec<Effect>) {
    if day.knows(fact) {
        (day, vec![])
    } else {
        (
            Day {
                notebook: day.notebook.into_iter().chain([fact]).collect(),
                ..day
            },
            vec![Effect::Learned { fact }],
        )
    }
}

/// How many people are no longer strangers.
#[must_use]
pub fn met(familiarity: &[Familiarity]) -> u8 {
    let count = familiarity
        .iter()
        .filter(|&&f| f != Familiarity::Stranger)
        .count();
    u8::try_from(count).unwrap_or(u8::MAX)
}

/// What the evening on the terrace earned, one reason each. The stars are the lines that count.
#[must_use]
pub fn verdict(stage: Stage) -> Vec<Verdict> {
    match stage {
        Stage::Night { water, dinner, met } => {
            let dish = match dinner {
                Dinner::Eaten { dish, .. } => Some(dish),
                Dinner::NotYet => None,
            };
            let thanked = matches!(
                dinner,
                Dinner::Eaten {
                    cook: Cook::Thanked,
                    ..
                }
            );
            vec![
                Verdict::Home,
                match water {
                    WaterSource::Filtered => Verdict::LocalWater,
                    WaterSource::Bottled => Verdict::TouristWater,
                },
                match dish {
                    Some(Dish::RedMullet) => Verdict::FreshFish,
                    Some(Dish::Swordfish) => Verdict::FrozenFish,
                    Some(Dish::Salad) => Verdict::PlainSupper,
                    None => Verdict::NoSupper,
                },
                if thanked {
                    Verdict::KnowsTheCook
                } else {
                    Verdict::KeptToYourself
                },
                if usize::from(met) >= FACES_FOR_A_STAR {
                    Verdict::KnownFaces
                } else {
                    Verdict::FewFaces
                },
            ]
        }
        Stage::Thirsty { .. } | Stage::Evening { .. } => vec![],
    }
}

/// One line of the terrace card.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub enum Verdict {
    /// You are on your own terrace on a Greek island: that is always worth one.
    Home,
    LocalWater,
    TouristWater,
    FreshFish,
    FrozenFish,
    PlainSupper,
    NoSupper,
    KnowsTheCook,
    KeptToYourself,
    KnownFaces,
    FewFaces,
}

impl Verdict {
    /// Whether this line earns a star.
    #[must_use]
    pub const fn star(self) -> bool {
        match self {
            Verdict::Home
            | Verdict::LocalWater
            | Verdict::FreshFish
            | Verdict::KnowsTheCook
            | Verdict::KnownFaces => true,
            Verdict::TouristWater
            | Verdict::FrozenFish
            | Verdict::PlainSupper
            | Verdict::NoSupper
            | Verdict::KeptToYourself
            | Verdict::FewFaces => false,
        }
    }
}

/// The evening's score: one to five.
#[must_use]
pub fn stars(stage: Stage) -> u8 {
    let earned = verdict(stage).into_iter().filter(|v| v.star()).count();
    u8::try_from(earned).unwrap_or(u8::MAX)
}
