//! A render-friendly projection of the state for the shells.

use serde::Serialize;

use crate::model::{Activity, Phase, State};
use crate::social;
use crate::world::{PersonId, World};

/// What the HUD should offer the player right now.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind")]
pub enum Prompt {
    Nothing,
    Talk { person: PersonId },
    Continue { person: PersonId },
}

#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct View<'a> {
    pub phase: &'a Phase,
    pub prompt: Prompt,
}

pub fn view<'a>(world: &World, state: &'a State) -> View<'a> {
    let prompt = match &state.phase {
        Phase::Title => Prompt::Nothing,
        Phase::Exploring(explore) => match explore.activity {
            Activity::Talking { person, .. } => Prompt::Continue { person },
            Activity::Roaming => social::talk_target(world, &explore.player)
                .map_or(Prompt::Nothing, |person| Prompt::Talk { person }),
        },
    };
    View {
        phase: &state.phase,
        prompt,
    }
}
