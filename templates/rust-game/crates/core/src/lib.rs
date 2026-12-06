//! Pure game rules for `template_game`.
//!
//! The whole contract is: [`init`] a [`State`], feed it [`Event`]s through [`update`],
//! and let the shell carry out the returned [`Effect`]s. No I/O, no clock, no global RNG.

mod clock;
mod model;
mod rng;
mod rules;

pub use clock::{FixedStep, fixed_steps};
pub use model::{
    ARENA_HALF_SIZE, Effect, Event, PICKUP_RADIUS, PLAYER_SPEED, Phase, ROUND_SECONDS, Round, State,
};
pub use rng::Rng;
pub use rules::{init, update, update_all};
