//! A render-friendly projection of the state for the shells.

use serde::Serialize;

use crate::day::{self, Cents, Choice, Day, Fact, Spot, Stage, Verdict};
use crate::home::Setting;
use crate::model::{Activity, Explore, Motion, Phase, State};
use crate::world::{PersonId, World};
use crate::{script, social};

/// What the HUD should offer the player right now.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind")]
pub enum Prompt {
    Nothing,
    /// Lying in bed: get up.
    GetUp,
    Talk {
        person: PersonId,
    },
    Continue {
        person: PersonId,
    },
    /// Use the spot you are standing at.
    Use {
        spot: Spot,
        name: &'static str,
    },
    /// Pick from `day.options`.
    Choose,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct View<'a> {
    pub phase: &'a Phase,
    pub prompt: Prompt,
    /// The line being said, while talking.
    pub speech: Option<&'a str>,
    /// The day's errands, in words; `None` on the title card.
    pub day: Option<DayView>,
    /// Out in the town, or in a room of the home: the camera and the light follow.
    pub setting: Setting,
}

/// The first day as the HUD shows it. All the text comes from [`script`].
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DayView {
    pub objective: &'static str,
    pub purse: Cents,
    /// The heading over the choices; empty when there are none.
    pub heading: &'static str,
    /// What is on offer while choosing, in the order [`crate::Event::Choose`] counts them.
    pub options: Vec<OptionView>,
    pub notebook: Vec<NoteView>,
    /// The terrace card, once the day is over.
    pub summary: Option<Summary>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct OptionView {
    pub choice: Choice,
    pub label: &'static str,
    pub cost: Cents,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct NoteView {
    pub fact: Fact,
    pub title: &'static str,
    pub text: &'static str,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct Summary {
    pub stars: u8,
    pub lines: Vec<SummaryLine>,
    pub spent: Cents,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct SummaryLine {
    pub verdict: Verdict,
    pub star: bool,
    pub text: &'static str,
}

pub fn view<'a>(world: &'a World, state: &'a State) -> View<'a> {
    match &state.phase {
        Phase::Title => View {
            phase: &state.phase,
            prompt: Prompt::Nothing,
            speech: None,
            day: None,
            setting: Setting::Outdoors,
        },
        Phase::Exploring(explore) => View {
            phase: &state.phase,
            prompt: prompt(world, explore),
            speech: speech(world, explore),
            day: Some(day_view(explore)),
            setting: world.setting(explore.player.pos),
        },
    }
}

fn prompt(world: &World, explore: &Explore) -> Prompt {
    match explore.activity {
        Activity::Talking { person, .. } => Prompt::Continue { person },
        Activity::Choosing { .. } => Prompt::Choose,
        Activity::Roaming if matches!(explore.player.motion, Motion::Lying { .. }) => Prompt::GetUp,
        Activity::Roaming => social::talk_target(world, &explore.player)
            .map(|person| Prompt::Talk { person })
            .or_else(|| {
                day::spot_near(world, &explore.player)
                    .filter(|&spot| day::worth_visiting(&explore.day, spot))
                    .map(|spot| Prompt::Use {
                        spot,
                        name: script::spot_name(spot),
                    })
            })
            .unwrap_or(Prompt::Nothing),
    }
}

fn speech<'a>(world: &'a World, explore: &Explore) -> Option<&'a str> {
    match explore.activity {
        Activity::Talking { person, line } => {
            social::lines(world, explore, person).get(line).copied()
        }
        Activity::Roaming | Activity::Choosing { .. } => None,
    }
}

fn day_view(explore: &Explore) -> DayView {
    let day = &explore.day;
    let choices = match explore.activity {
        Activity::Choosing { venue } => day::options(day, venue),
        Activity::Roaming | Activity::Talking { .. } => vec![],
    };
    DayView {
        objective: script::objective(day),
        purse: day.purse,
        heading: script::heading(day, &choices),
        options: choices
            .iter()
            .map(|&choice| OptionView {
                choice,
                label: script::label(day, choice),
                cost: choice.cost(),
            })
            .collect(),
        notebook: day
            .notebook
            .iter()
            .map(|&fact| {
                let (title, text) = script::note(fact);
                NoteView { fact, title, text }
            })
            .collect(),
        summary: summary(day),
    }
}

fn summary(day: &Day) -> Option<Summary> {
    match day.stage {
        Stage::Night { .. } => Some(Summary {
            stars: day::stars(day.stage),
            lines: day::verdict(day.stage)
                .into_iter()
                .map(|verdict| SummaryLine {
                    verdict,
                    star: verdict.star(),
                    text: script::verdict(verdict),
                })
                .collect(),
            spent: Cents(day::POCKET_MONEY.0.saturating_sub(day.purse.0)),
        }),
        Stage::Thirsty { .. } | Stage::Evening { .. } => None,
    }
}
