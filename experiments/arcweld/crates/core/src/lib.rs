//! Pure, fixed-step rules for Arcweld. Each command consumes one state.
mod clock;
mod mine;
mod model;
mod rng;
mod rules;
mod storm;
#[cfg(test)]
mod tests;

pub use clock::{FixedStep, fixed_steps};
pub use mine::{MINE_STEP, Mine};
pub use model::*;
pub use rng::Rng;
pub use rules::{init, update, update_all};
pub use storm::{Breed, Storm};
