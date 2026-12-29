//! Pure game rules for *Air Pocket*, a single-screen platformer.
//!
//! The whole contract is: [`init`] a [`State`], feed it [`Event`]s through [`update`],
//! let the shell carry out the returned [`Effect`]s and draw [`view`]. No I/O, no clock.

mod clock;
mod devices;
pub mod level;
mod levels;
mod model;
pub mod physics;
mod rules;
#[cfg(test)]
mod tests;
mod view;

pub use clock::{FixedStep, fixed_steps};
pub use levels::LEVELS;
pub use model::*;
pub use rules::{enter, exit_rect, init, update, update_all};
pub use view::{
    BlowView, BreathView, ChargeView, CordView, CraneView, EngineView, ExitView, Going,
    GuardianView, HammerView, LatchView, Lock, PlayerView, Pose, PowderView, Scene, View,
    tile_code, view,
};
