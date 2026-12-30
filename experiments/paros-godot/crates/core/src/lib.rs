//! Pure game rules for `paros`: a stroll through Parikia built on real OpenStreetMap data.
//!
//! The contract: load a [`World`] once, [`init`] a [`State`], feed it [`Event`]s through
//! [`update`], and let the shell carry out the returned [`Effect`]s. No I/O, no clock, no
//! global RNG. The gameplay on top of the stroll (the first day's errands) is in [`day`], its
//! words in [`script`].

mod clock;
pub mod day;
mod geom;
pub mod home;
mod model;
pub mod movement;
mod rng;
mod rules;
pub mod script;
mod shore;
pub mod social;
mod view;
mod world;

#[cfg(test)]
mod day_tests;
#[cfg(test)]
mod home_tests;
#[cfg(test)]
mod tests;

pub use clock::{FixedStep, fixed_steps};
pub use home::{Home, Room, Setting};
pub use model::{
    Activity, Effect, Event, Explore, Familiarity, Gait, Intent, Motion, Pace, Phase, Player,
    State, Turn,
};
pub use rng::Rng;
pub use rules::{init, start, update, update_all};
pub use shore::{SHORE_SNAP, Shore, Side};
pub use view::{DayView, NoteView, OptionView, Prompt, Summary, SummaryLine, View, view};
pub use world::{
    BARRIER_PIECE, BarrierKind, BarrierPiece, Berth, Boat, BoatKind, Building, BuildingKind,
    CRADLE, Chunk, ChunkId, Contact, Cover, Ground, HullShape, Lines, Person, PersonId, Place,
    PlaceId, QUAY_LEVEL, RoofPart, RoofPartKind, SEA_LEVEL, Solid, Spawn, TILE, Tree, TreeKind,
    Vehicle, VehicleKind, World, WorldError,
};
