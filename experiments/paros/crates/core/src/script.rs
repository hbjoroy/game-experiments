//! The words of the first day: what people say when the day gives them something to say, and
//! the text of objectives, choices, notebook entries and the terrace card.
//!
//! Kept apart from the rules in [`crate::day`] so that the writing can change without touching
//! them. When there are a few more days like this one, this is what should move into data.

use crate::day::{
    Carrying, Cast, Choice, Cook, Day, Dinner, Dish, Fact, Heard, Spot, Stage, Verdict, WaterSource,
};

/// What someone says because of where the day stands, and what it leaves you with. When this is
/// `None` they fall back on their everyday lines (by familiarity, from the world file).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Speech {
    pub lines: &'static [&'static str],
    pub then: Heard,
}

const KATERINA_KIOSK: &[&str] = &[
    "Kalimera! You are the new ones at number five. Welcome, welcome.",
    "Water? Not from the tap, paidi mou. It will not kill you, but nobody drinks it.",
    "Go down to the sea road. Past the little green restaurant there is a blue machine by the water works. Ten cents a litre, good water.",
    "Take your empty bottles from the house. Everybody here does it.",
];

const KATERINA_TEASE: &[&str] = &[
    "Ah, you carried all that from Giorgos? Four euros fifty, eh? He is a good boy, but he has a shop.",
    "Next time take your empty bottles to the blue machine by the water works, on the sea road. Ten cents a litre.",
    "Now you know. Next week you will be telling the tourists.",
];

const GIORGOS_WATER: &[&str] = &[
    "Kalimera! New in the neighbourhood? Welcome.",
    "Water? Of course. Six big bottles, four fifty. Everybody needs water.",
];

const VANGELIS_EVENING: &[&str] = &[
    "Kalispera! A table by the sea? Sit, sit.",
    "Tonight I recommend the swordfish. Very nice, very fresh.",
    "Or go and look at the counter first. Kyra Rena will show you.",
];

const RENA_COUNTER: &[&str] = &[
    "You want to see before you eat? Good. Most people only read the menu.",
    "The barbounia, the red mullet: this morning, from Stelios's boat. Look at the eyes, clear like glass.",
    "The swordfish... is from the freezer. It is for the people who do not ask.",
];

const RENA_AFTER_MULLET: &[&str] = &[
    "You had the barbounia. You asked first, I saw. Bravo.",
    "You have the house up the street? When something breaks, and it will, do not call the big sign on the port road.",
    "Ask for Nikos the electrician. Tell him Rena sent you.",
];

const RENA_AFTER_SWORDFISH: &[&str] = &[
    "The swordfish, eh. Thank you, but next time come to the counter first.",
    "You have the house up the street? When something breaks, and it will, do not call the big sign on the port road.",
    "Ask for Nikos the electrician. Tell him Rena sent you.",
];

const RENA_AFTER_SALAD: &[&str] = &[
    "Only the salad? It was a good salad. Next time you eat fish, I choose it for you.",
    "You have the house up the street? When something breaks, and it will, do not call the big sign on the port road.",
    "Ask for Nikos the electrician. Tell him Rena sent you.",
];

#[must_use]
pub fn speech(day: &Day, cast: Cast) -> Option<Speech> {
    match (cast, day.stage) {
        (
            Cast::Katerina,
            Stage::Thirsty {
                carrying: Carrying::Nothing | Carrying::EmptyBottles,
            },
        ) if !day.knows(Fact::WaterKiosk) => Some(Speech {
            lines: KATERINA_KIOSK,
            then: Heard::Learn(Fact::WaterKiosk),
        }),
        (
            Cast::Katerina,
            Stage::Thirsty {
                carrying:
                    Carrying::Water {
                        source: WaterSource::Bottled,
                    },
            },
        ) if !day.knows(Fact::WaterKiosk) => Some(Speech {
            lines: KATERINA_TEASE,
            then: Heard::Learn(Fact::WaterKiosk),
        }),
        (
            Cast::Giorgos,
            Stage::Thirsty {
                carrying: Carrying::Nothing | Carrying::EmptyBottles,
            },
        ) => Some(Speech {
            lines: GIORGOS_WATER,
            then: Heard::Nothing,
        }),
        (
            Cast::Vangelis,
            Stage::Evening {
                dinner: Dinner::NotYet,
                ..
            },
        ) => Some(Speech {
            lines: VANGELIS_EVENING,
            then: Heard::Nothing,
        }),
        (
            Cast::Rena,
            Stage::Evening {
                dinner: Dinner::NotYet,
                ..
            },
        ) if !day.knows(Fact::FreshCatch) => Some(Speech {
            lines: RENA_COUNTER,
            then: Heard::Learn(Fact::FreshCatch),
        }),
        (
            Cast::Rena,
            Stage::Evening {
                dinner:
                    Dinner::Eaten {
                        dish,
                        cook: Cook::Unthanked,
                    },
                ..
            },
        ) => Some(Speech {
            lines: match dish {
                Dish::RedMullet => RENA_AFTER_MULLET,
                Dish::Swordfish => RENA_AFTER_SWORDFISH,
                Dish::Salad => RENA_AFTER_SALAD,
            },
            then: Heard::Thanks,
        }),
        (
            Cast::Katerina | Cast::Giorgos | Cast::Vangelis | Cast::Rena,
            Stage::Thirsty { .. } | Stage::Evening { .. } | Stage::Night { .. },
        ) => None,
    }
}

/// What to do next, in a line.
#[must_use]
pub fn objective(day: &Day) -> &'static str {
    match day.stage {
        Stage::Thirsty {
            carrying: Carrying::Nothing,
        } => {
            if day.knows(Fact::WaterKiosk) {
                "Fetch the empty bottles from your kitchen, or buy water at the mini-market."
            } else {
                "There is no drinking water in the house. Ask around, or look for a shop."
            }
        }
        Stage::Thirsty {
            carrying: Carrying::EmptyBottles,
        } => "Fill your bottles at the blue water machine on the sea road.",
        Stage::Thirsty {
            carrying: Carrying::Water { .. },
        } => "Carry the water home, up to your kitchen.",
        Stage::Evening {
            dinner: Dinner::NotYet,
            ..
        } => {
            "Evening. Go out to eat: the new taverna on the sea road, just past Trata. Or stay in."
        }
        Stage::Evening {
            dinner:
                Dinner::Eaten {
                    cook: Cook::Unthanked,
                    ..
                },
            ..
        } => "A good cook likes to hear it. Or go home and end the day on the terrace.",
        Stage::Evening {
            dinner:
                Dinner::Eaten {
                    cook: Cook::Thanked,
                    ..
                },
            ..
        } => "Go home and end the day on the terrace.",
        Stage::Night { .. } => "The day is over. The town is yours to wander.",
    }
}

/// What using a spot is called in the prompt.
#[must_use]
pub const fn spot_name(spot: Spot) -> &'static str {
    match spot {
        Spot::Door => "your front door",
        Spot::Kitchen => "the kitchen",
        Spot::Kiosk => "the water machine",
    }
}

/// The heading over a list of choices.
#[must_use]
pub fn heading(day: &Day, choices: &[Choice]) -> &'static str {
    match choices.first() {
        Some(Choice::TakeBottles) => "The kitchen. A crate of empty bottles stands on the worktop.",
        Some(Choice::StoreWater) => "The kitchen, and water at last.",
        Some(Choice::EndDay) => match day.stage {
            Stage::Evening {
                dinner: Dinner::NotYet,
                ..
            } => "Home. The evening is still young.",
            Stage::Thirsty { .. } | Stage::Evening { .. } | Stage::Night { .. } => {
                "Home. The terrace is still warm from the sun."
            }
        },
        Some(Choice::FillBottles) => "The water machine. Ten cents a litre.",
        Some(Choice::BuyBottledWater) => "The mini-market.",
        Some(Choice::Order { .. }) => "A table at the new taverna.",
        Some(Choice::NotNow) | None => "",
    }
}

#[must_use]
pub fn label(day: &Day, choice: Choice) -> &'static str {
    match choice {
        Choice::TakeBottles => "Take the empty bottles",
        Choice::BuyBottledWater => "Buy a six-pack of water",
        Choice::FillBottles => "Fill your bottles",
        Choice::StoreWater => "Put the water on the worktop",
        Choice::Order {
            dish: Dish::Swordfish,
        } => "The swordfish, as he recommends",
        Choice::Order {
            dish: Dish::RedMullet,
        } => "The red mullet (barbounia)",
        Choice::Order { dish: Dish::Salad } => "A Greek salad and a carafe of house wine",
        Choice::EndDay => match day.stage {
            Stage::Evening {
                dinner: Dinner::NotYet,
                ..
            } => "Stay in tonight (end the day)",
            Stage::Thirsty { .. } | Stage::Evening { .. } | Stage::Night { .. } => {
                "Sit down on the terrace (end the day)"
            }
        },
        Choice::NotNow => "Not now",
    }
}

/// A notebook entry: title and text.
#[must_use]
pub const fn note(fact: Fact) -> (&'static str, &'static str) {
    match fact {
        Fact::WaterKiosk => (
            "The water machine",
            "The blue kiosk by the water works on the sea road. Ten cents a litre; bring your own bottles. The mini-market charges €4.50 for six.",
        ),
        Fact::FreshCatch => (
            "Ask at the counter",
            "At the new taverna past Trata, Kyra Rena shows you what came in that morning. Today the red mullet was fresh and the swordfish frozen, whatever the waiter said.",
        ),
        Fact::Electrician => (
            "Nikos the electrician",
            "When something breaks: not the big sign on the port road. Ask for Nikos, and say Rena sent you.",
        ),
    }
}

/// A line of the terrace card.
#[must_use]
pub const fn verdict(verdict: Verdict) -> &'static str {
    match verdict {
        Verdict::Home => "Your own terrace, and the sound of the sea.",
        Verdict::LocalWater => "A glass of cold water from the machine, like everybody here.",
        Verdict::TouristWater => {
            "Six plastic bottles in the kitchen. There is a cheaper way; somebody knows it."
        }
        Verdict::FreshFish => "Red mullet off this morning's boat. You asked first.",
        Verdict::FrozenFish => {
            "The swordfish was dear and a little dry. Somebody in that kitchen knows what is fresh."
        }
        Verdict::PlainSupper => "A salad and house wine: honest, cheap, forgettable.",
        Verdict::NoSupper => "Bread and cheese at home. The tavernas are right there.",
        Verdict::KnowsTheCook => {
            "The cook at the new taverna knows your face, and you know who to call."
        }
        Verdict::KeptToYourself => "You ate and left. The kitchen never saw you.",
        Verdict::KnownFaces => "People in the street know who you are now.",
        Verdict::FewFaces => "Hardly anybody here knows you yet. Talk to people.",
    }
}
