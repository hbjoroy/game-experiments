//! The inside of the main character's home: a hollow building made of upright boxes to stand on,
//! walk into and pass under, and the rooms between them. Loaded from `home.json`
//! (`assets/scripts/home_interior.py`, `docs/home.md`) with [`crate::World::with_home`].

use glam::{Vec2, Vec3};
use serde::{Deserialize, Serialize};

use crate::geom;

/// Which part of the home a spot is in.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Serialize, Deserialize)]
pub enum Room {
    Bedroom,
    SecondBedroom,
    Corridor,
    Bathroom,
    Kitchen,
    LivingRoom,
    EntranceHall,
    /// The house's shared stairs: from the street door past the apartment to the roof terrace.
    Stairwell,
}

/// Where the player is, as far as manners and the camera care.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(tag = "kind")]
pub enum Setting {
    Outdoors,
    Indoors { room: Room },
}

/// An upright box: solid from `bottom` to `top` (absolute heights) over its footprint.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Block {
    pub footprint: Vec<Vec2>,
    pub bottom: f32,
    pub top: f32,
}

/// The air of a room: feet inside it are indoors.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct RoomSpace {
    pub room: Room,
    pub footprint: Vec<Vec2>,
    pub bottom: f32,
    pub top: f32,
}

/// The bed the game begins in.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Bed {
    /// Where the body lies: on top of the mattress, under the hips.
    pub lie: Vec3,
    /// Where the feet land when getting up.
    pub beside: Vec3,
    /// The way the feet point when lying.
    pub heading: f32,
    /// The way you face once up: towards the balcony door.
    pub look: f32,
}

/// The street door, seen from outside.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Door {
    /// On the street in front of it.
    pub pos: Vec2,
    pub facing: f32,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Home {
    /// The building the solids stand in for (its roof parts stay).
    pub building: i64,
    pub bed: Bed,
    pub door: Door,
    pub rooms: Vec<RoomSpace>,
    pub solids: Vec<Block>,
}

impl Home {
    /// The room whose air the feet at `pos` are in, if any.
    #[must_use]
    pub fn room_at(&self, pos: Vec3) -> Option<Room> {
        self.rooms
            .iter()
            .find(|r| {
                (r.bottom..r.top).contains(&pos.z) && geom::contains(&r.footprint, pos.truncate())
            })
            .map(|r| r.room)
    }
}
