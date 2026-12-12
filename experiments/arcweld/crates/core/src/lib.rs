//! Pure, fixed-step rules for Arcweld. Each command consumes one state.
mod clock;
mod model;
mod rng;
mod rules;
#[cfg(test)]
mod tests;

pub use clock::{FixedStep, fixed_steps};
pub use model::*;
pub use rng::Rng;
pub use rules::{init, update, update_all};
