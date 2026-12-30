//! The static world of Parikia: terrain, buildings, places and people.
//!
//! Built from `assets/export/world.json` (generated from OpenStreetMap by
//! `assets/scripts/osm_to_world.py`) or streamed: `base.json` first, then buildings, trees,
//! parked vehicles, moored boats and surveyed walls, hedges and kerbs in 128 m chunks as the
//! player nears them (see `docs/streaming.md`). The rules never change it;
//! the shell swaps chunks in and out with [`World::with_chunk`] and [`World::without_chunk`].
//! Coordinates are metres: `x` east, `y` north, `z` up, origin near the harbour.

use std::collections::BTreeMap;
use std::fmt;

use glam::{Vec2, Vec3};
use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::geom;
use crate::home::{Block, Home, Setting};
use crate::shore::{PierFile, Shore, Side};

/// Height of the sea surface. Heights are metres above sea level; the waterfront is a little above.
pub const SEA_LEVEL: f32 = 0.0;
/// Top of the harbour quays, piers and moles: the converter keeps quays, streets and squares at
/// least this high (beach sand and armour stone run lower, into the water) and lays every pier
/// deck at it; the client draws piers there (`QUAY_LEVEL` in `osm_to_world.py`, `PIER_TOP` in
/// `web/src/types.ts`).
pub const QUAY_LEVEL: f32 = 0.8;
/// Side of a streaming tile (metres).
pub const TILE: f32 = 128.0;
const INDEX_CELL: f32 = 16.0;
/// Buildings are inserted into every index cell their bounds touch, grown by this margin, so a
/// single-cell lookup finds every wall within reach of the player.
const INDEX_MARGIN: f32 = 1.5;

#[derive(Debug, Error)]
pub enum WorldError {
    #[error("world.json is not valid: {0}")]
    Json(#[from] serde_json::Error),
    #[error("chunk {id} is not valid: {source}")]
    Chunk {
        id: ChunkId,
        source: serde_json::Error,
    },
    #[error("terrain row {row} covers {got} cells, expected {expected}")]
    TerrainRow {
        row: usize,
        got: usize,
        expected: usize,
    },
    #[error("terrain has {got} rows, expected {expected}")]
    TerrainRows { got: usize, expected: usize },
    #[error("terrain cell value {0} is not a known ground (0 to 8)")]
    TerrainValue(u32),
    #[error("building {0} has fewer than three corners")]
    Footprint(i64),
    #[error("elevation data is not valid base64")]
    ElevationEncoding,
    #[error("elevation grid holds {got} heights, expected {expected}")]
    ElevationSize { got: usize, expected: usize },
    #[error("{0} has no lines for one of the familiarity levels")]
    Lines(String),
    #[error("barrier {0} has fewer than two points")]
    Barrier(String),
}

/// What the ground is made of at a point.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Ground {
    Sea,
    Land(Cover),
    Pier,
}

/// What covers open land: from OpenStreetMap where it is tagged, inferred elsewhere
/// (paved near streets, yards and gardens inside blocks of houses, scrub beyond).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Cover {
    /// Town ground: squares, lanes, yards, car parks.
    Paved,
    /// Phrygana: dry thyme, sage and thorny burnet on stony earth.
    Scrub,
    /// Parks, gardens, pitches and grassland.
    Grass,
    /// Beaches.
    Sand,
    /// Pine groves.
    Wood,
    /// Armour stone below the seafront road and bare rock: rough, but you can clamber over it.
    Rock,
    /// Bare earth and gravel: the unpaved lots used as car parks.
    Dirt,
    /// A private paved yard or patio between houses, behind a low wall: pale flags or render.
    Courtyard,
    /// A private garden between houses, behind a low wall: soil, shrubs, small trees.
    Garden,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum BuildingKind {
    House,
    Church,
    Windmill,
    Castle,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Building {
    pub id: i64,
    pub kind: BuildingKind,
    /// Absolute height of the flat roof (metres above sea level).
    pub top: f32,
    pub footprint: Vec<Vec2>,
    pub min: Vec2,
    pub max: Vec2,
    /// Solids standing on the roof of a hand-described building (empty for the rest): a roof
    /// terrace's parapet, a rooftop room. Each lies inside the footprint.
    pub parts: Vec<RoofPart>,
}

/// What stands on a hand-described roof (`detail` in a survey file, see `docs/spawn-area.md`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum RoofPartKind {
    /// A solid rendered parapet round a roof terrace: too high to step over, low enough to
    /// hop onto at a jog.
    Parapet,
    /// A room on the roof (a studio, the stair's exit): climbed like a small house.
    Rooftop,
}

/// A solid on a roof: an absolute top over a footprint inside the building's.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct RoofPart {
    pub kind: RoofPartKind,
    /// Absolute height of its top (metres above sea level).
    pub top: f32,
    pub footprint: Vec<Vec2>,
}

impl RoofPart {
    /// The part as a solid standing on a roof at height `roof`.
    fn on(&self, roof: f32) -> Solid<'_> {
        Solid {
            footprint: &self.footprint,
            bottom: roof,
            top: self.top,
        }
    }
}

/// Something solid with a flat top: a building's roof or a parked vehicle's roof. The movement
/// rules see only this, so a car is walked into, vaulted, climbed and stood on like a low wall.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Solid<'a> {
    /// Closed ring without the repeated first point.
    pub footprint: &'a [Vec2],
    /// Absolute height of the underside: you pass under it with room for your head. Everything
    /// but the home's floors, lintels and stairs is solid all the way down (minus infinity).
    pub bottom: f32,
    /// Absolute height of the top (metres above sea level).
    pub top: f32,
}

impl<'a> From<&'a Building> for Solid<'a> {
    fn from(b: &'a Building) -> Solid<'a> {
        Solid {
            footprint: &b.footprint,
            bottom: f32::NEG_INFINITY,
            top: b.top,
        }
    }
}

impl<'a> From<&'a Block> for Solid<'a> {
    fn from(b: &'a Block) -> Solid<'a> {
        Solid {
            footprint: &b.footprint,
            bottom: b.bottom,
            top: b.top,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum VehicleKind {
    /// A small hatchback or saloon (the renderer picks the body style).
    Car,
    /// A small panel van or minibus.
    Van,
    /// A step-through scooter on its stand.
    Scooter,
}

impl VehicleKind {
    /// Body size in metres: length along the heading, width, height. The models in
    /// `assets/scripts/blender_vehicles.py` (`SIZE`) are built to exactly these; change both.
    pub const fn size(self) -> Vec3 {
        match self {
            VehicleKind::Car => Vec3::new(4.2, 1.78, 1.5),
            VehicleKind::Van => Vec3::new(4.5, 1.86, 1.9),
            VehicleKind::Scooter => Vec3::new(1.85, 0.7, 1.15),
        }
    }
}

/// A parked vehicle: a solid box on the ground, its footprint an oriented rectangle.
#[derive(Debug, Clone, PartialEq)]
pub struct Vehicle {
    /// Stable across rebuilds (the renderer hashes it for the body colour).
    pub id: String,
    pub kind: VehicleKind,
    /// Centre of the footprint, on the ground.
    pub pos: Vec2,
    /// Direction of the front, radians counter-clockwise from east (like `Player::heading`).
    pub heading: f32,
    /// Corners, counter-clockwise from the front right.
    pub footprint: [Vec2; 4],
}

impl Vehicle {
    pub fn new(id: String, kind: VehicleKind, pos: Vec2, heading: f32) -> Vehicle {
        let size = kind.size();
        let along = Vec2::from_angle(heading) * size.x / 2.0;
        let across = along.perp().normalize_or_zero() * size.y / 2.0;
        Vehicle {
            id,
            kind,
            pos,
            heading,
            footprint: [
                pos + along - across,
                pos + along + across,
                pos - along + across,
                pos - along - across,
            ],
        }
    }

    /// Axis-aligned bounds of the footprint: `(min, max)`.
    pub fn bounds(&self) -> (Vec2, Vec2) {
        geom::bounds(&self.footprint)
    }
}

/// A surveyed wall, hedge or kerb (`assets/source/spawn-area.json`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum BarrierKind {
    /// A whitewashed garden or yard wall.
    Wall,
    /// A clipped hedge or a dense row of shrubs.
    Hedge,
    /// A raised kerb along a lot or a lane.
    Kerb,
}

/// How a barrier meets someone walking into it.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Contact {
    /// Walked into, vaulted or climbed like any wall (see [`Solid`]).
    Solid,
    /// Lower than a step: walked over.
    StepOver,
}

impl BarrierKind {
    /// Thickness in metres, across the line the survey drew.
    pub const fn thickness(self) -> f32 {
        match self {
            BarrierKind::Wall => 0.45,
            BarrierKind::Hedge => 1.0,
            BarrierKind::Kerb => 0.25,
        }
    }

    pub const fn contact(self) -> Contact {
        match self {
            BarrierKind::Wall | BarrierKind::Hedge => Contact::Solid,
            BarrierKind::Kerb => Contact::StepOver,
        }
    }
}

/// Longest piece a barrier is cut into, metres: each piece's top follows the ground at its own
/// centre, so a long hedge or wall follows a slope in steps too small to see (the client draws
/// the top as one smooth line through the piece centres).
pub const BARRIER_PIECE: f32 = 2.0;

/// A straight piece of a surveyed barrier: an oriented rectangle standing on the ground.
#[derive(Debug, Clone, PartialEq)]
pub struct BarrierPiece {
    pub kind: BarrierKind,
    /// Height above the ground at `centre`.
    pub height: f32,
    pub centre: Vec2,
    /// Corners, counter-clockwise.
    pub footprint: [Vec2; 4],
}

impl BarrierPiece {
    pub const fn contact(&self) -> Contact {
        self.kind.contact()
    }

    /// Axis-aligned bounds of the footprint: `(min, max)`.
    pub fn bounds(&self) -> (Vec2, Vec2) {
        geom::bounds(&self.footprint)
    }
}

/// The pieces of a barrier along its polyline: every segment cut into equal pieces of at most
/// [`BARRIER_PIECE`].
fn barrier_pieces(b: &BarrierFile) -> Result<Vec<BarrierPiece>, WorldError> {
    (b.points.len() >= 2)
        .then(|| {
            b.points
                .windows(2)
                .flat_map(|pair| {
                    let (a, z) = (pair[0], pair[1]);
                    let n = (a.distance(z) / BARRIER_PIECE).ceil().max(1.0) as usize;
                    (0..n).map(move |k| {
                        let p0 = a.lerp(z, k as f32 / n as f32);
                        let p1 = a.lerp(z, (k + 1) as f32 / n as f32);
                        let across =
                            (p1 - p0).perp().normalize_or_zero() * b.kind.thickness() / 2.0;
                        BarrierPiece {
                            kind: b.kind,
                            height: b.height,
                            centre: (p0 + p1) / 2.0,
                            footprint: [p0 - across, p1 - across, p1 + across, p0 + across],
                        }
                    })
                })
                .collect()
        })
        .ok_or_else(|| WorldError::Barrier(b.id.clone()))
}

/// A boat in the harbour (`assets/scripts/blender_boats.py` models each kind; the converter
/// moors them from the imagery survey of every harbour row).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum BoatKind {
    /// Varka: a small open fishing boat with an outboard, 4.5–6.5 m.
    Varka,
    /// Caique (trechantiri): double-ended, raised stem, small wheelhouse aft, 6–12 m.
    Caique,
    /// A rigid inflatable or small sport boat with a console and an outboard.
    Rib,
    /// A sailing yacht with its mast up and sails furled.
    Yacht,
    /// A motor cruiser or day-trip boat with a cabin and a flybridge.
    Cruiser,
}

/// Where a boat lies.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Berth {
    /// Moored or at anchor, floating at sea level.
    Afloat,
    /// Hauled out, on a cradle on the ground.
    Ashore,
}

/// A hull's proportions at a boat kind's reference length (metres). The deck is the top of the
/// gunwale above the waterline (freeboard); the draft is how deep the hull reaches below it.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct HullShape {
    pub length: f32,
    pub beam: f32,
    pub deck: f32,
    pub draft: f32,
    /// Half-width of the stern as a share of the half-beam: a pointed stern is narrow, a
    /// transom wide.
    pub stern: f32,
}

/// Height of a cradle's keel blocks under a hauled-out hull.
pub const CRADLE: f32 = 0.45;

impl BoatKind {
    /// The hull at its reference length; a boat of another length is this shape scaled. The
    /// models in `assets/scripts/blender_boats.py` (`HULL`) and the converter (`BOAT_HULL` in
    /// `osm_to_world.py`) repeat these: change all three.
    pub const fn hull(self) -> HullShape {
        match self {
            BoatKind::Varka => HullShape {
                length: 5.5,
                beam: 2.0,
                deck: 0.6,
                draft: 0.4,
                stern: 0.55,
            },
            BoatKind::Caique => HullShape {
                length: 9.0,
                beam: 3.0,
                deck: 0.85,
                draft: 1.0,
                stern: 0.3,
            },
            BoatKind::Rib => HullShape {
                length: 6.0,
                beam: 2.4,
                deck: 0.65,
                draft: 0.35,
                stern: 0.9,
            },
            BoatKind::Yacht => HullShape {
                length: 13.0,
                beam: 4.0,
                deck: 1.1,
                draft: 2.0,
                stern: 0.85,
            },
            BoatKind::Cruiser => HullShape {
                length: 11.0,
                beam: 3.6,
                deck: 1.3,
                draft: 0.9,
                stern: 0.9,
            },
        }
    }
}

/// A boat: solid like a parked vehicle, its footprint the hull's outline at the deck, so you
/// can drop onto its deck from the quay and stand there; a swimmer is pushed round it.
#[derive(Debug, Clone, PartialEq)]
pub struct Boat {
    /// Stable across rebuilds (the renderer hashes it for colours).
    pub id: String,
    pub kind: BoatKind,
    pub berth: Berth,
    /// Middle of the hull.
    pub pos: Vec2,
    /// Direction of the bow, radians counter-clockwise from east.
    pub heading: f32,
    /// Overall length; beam, freeboard and draft scale with it from [`BoatKind::hull`].
    pub length: f32,
    /// Outline at the deck, counter-clockwise from the bow.
    pub footprint: [Vec2; 7],
}

impl Boat {
    pub fn new(
        id: String,
        kind: BoatKind,
        berth: Berth,
        pos: Vec2,
        heading: f32,
        length: f32,
    ) -> Boat {
        let hull = kind.hull();
        let half_beam = hull.beam * length / hull.length / 2.0;
        let along = Vec2::from_angle(heading);
        let left = along.perp();
        let at = |x: f32, y: f32| pos + along * (x * length) + left * (y * half_beam);
        Boat {
            id,
            kind,
            berth,
            pos,
            heading,
            length,
            footprint: [
                at(0.5, 0.0),
                at(0.28, 0.82),
                at(-0.08, 1.0),
                at(-0.5, hull.stern),
                at(-0.5, -hull.stern),
                at(-0.08, -1.0),
                at(0.28, -0.82),
            ],
        }
    }

    /// How much the reference hull is scaled.
    pub fn scale(&self) -> f32 {
        self.length / self.kind.hull().length
    }

    /// Axis-aligned bounds of the footprint: `(min, max)`.
    pub fn bounds(&self) -> (Vec2, Vec2) {
        geom::bounds(&self.footprint)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum TreeKind {
    /// Aleppo pine: tall trunk, umbrella crown.
    Pine,
    /// Olive: short gnarled trunk, wide crown.
    Olive,
    /// Palm (Phoenix/Washingtonia) along the seafront road: a tall bare trunk, fronds on top.
    Palm,
    /// Tamarisk behind the beaches: a low leaning trunk under a feathery crown.
    Tamarisk,
    /// A big broadleaf shade tree over a terrace or a courtyard (surveyed; species not known): a
    /// stout trunk forking at head height under a wide, dense crown.
    Broadleaf,
    /// Norfolk Island pine (*Araucaria heterophylla*): a straight trunk under tiers of level
    /// branch whorls, a tall green spire (the landmark by the harbour road, surveyed with its
    /// height). Its lowest branches are about 4 m up.
    Araucaria,
}

/// A tree you bump into: its trunk is a solid circle up to `TRUNK_HEIGHT` above the ground.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Tree {
    pub kind: TreeKind,
    pub pos: Vec2,
    /// Trunk radius at the ground (metres).
    pub trunk: f32,
}

impl Tree {
    /// How far above the ground the trunk blocks you: crowns start above this, and you can leap
    /// from a roof over them.
    pub const fn trunk_height(self) -> f32 {
        match self.kind {
            TreeKind::Pine => 4.5,
            TreeKind::Olive => 1.8,
            TreeKind::Palm => 6.0,
            TreeKind::Tamarisk => 1.5,
            TreeKind::Broadleaf => 2.6,
            TreeKind::Araucaria => 4.0,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub struct PlaceId(pub u16);

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub struct PersonId(pub u16);

#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Place {
    pub id: String,
    pub name: String,
    pub pos: Vec2,
    pub radius: f32,
}

/// What a person says, depending on how well they know you.
#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Lines {
    pub stranger: Vec<String>,
    pub acquainted: Vec<String>,
    pub friend: Vec<String>,
}

#[derive(Debug, Clone, PartialEq, Deserialize)]
pub struct Person {
    pub id: String,
    pub name: String,
    pub pos: Vec2,
    pub facing: f32,
    pub lines: Lines,
}

#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Spawn {
    pub pos: Vec2,
    pub facing: f32,
}

#[derive(Debug, Clone, PartialEq)]
struct Terrain {
    cell: f32,
    origin: Vec2,
    cols: usize,
    rows: usize,
    cells: Vec<Ground>,
}

/// Land-surface heights on a regular grid of nodes, interpolated bilinearly.
#[derive(Debug, Clone, PartialEq)]
struct Elevation {
    cell: f32,
    origin: Vec2,
    cols: usize,
    rows: usize,
    heights: Vec<f32>,
}

#[derive(Debug, Clone, PartialEq)]
pub(crate) struct Index {
    origin: Vec2,
    cols: usize,
    rows: usize,
    buckets: Vec<Vec<usize>>,
}

/// A streaming tile: `(floor(x / TILE), floor(y / TILE))`. Written `"<i>_<j>"` in file names.
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, Hash, Serialize, Deserialize)]
pub struct ChunkId {
    pub i: i32,
    pub j: i32,
}

impl ChunkId {
    /// The tile containing `p`.
    pub fn of(p: Vec2) -> ChunkId {
        let t = (p / TILE).floor();
        ChunkId {
            i: t.x as i32,
            j: t.y as i32,
        }
    }

    /// This tile and its eight neighbours: everything whose footprint can reach into it.
    pub fn around(self) -> impl Iterator<Item = ChunkId> {
        (-1..=1).flat_map(move |dj| {
            (-1..=1).map(move |di| ChunkId {
                i: self.i + di,
                j: self.j + dj,
            })
        })
    }
}

impl fmt::Display for ChunkId {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}_{}", self.i, self.j)
    }
}

/// The buildings, trees, parked vehicles, boats and barrier pieces anchored in one tile, with their
/// spatial indexes.
/// Parse one with [`Chunk::from_json`]; [`World::with_chunk`] does both steps at once.
#[derive(Debug, Clone, PartialEq)]
pub struct Chunk {
    buildings: Vec<Building>,
    trees: Vec<Tree>,
    vehicles: Vec<Vehicle>,
    barriers: Vec<BarrierPiece>,
    boats: Vec<Boat>,
    index: Index,
    tree_index: Index,
    vehicle_index: Index,
    barrier_index: Index,
    boat_index: Index,
}

/// Everybody needs something to say at every familiarity level.
fn checked_person(p: Person) -> Result<Person, WorldError> {
    let l = &p.lines;
    if l.stranger.is_empty() || l.acquainted.is_empty() || l.friend.is_empty() {
        Err(WorldError::Lines(p.name))
    } else {
        Ok(p)
    }
}

/// An empty streamed world with no land: only a placeholder for `std::mem::take` in shells.
impl Default for World {
    fn default() -> World {
        World {
            min: Vec2::ZERO,
            max: Vec2::ZERO,
            places: Vec::new(),
            people: Vec::new(),
            spawn: Spawn {
                pos: Vec2::ZERO,
                facing: 0.0,
            },
            kiosk: None,
            home: None,
            stroll: None,
            terrain: Terrain {
                cell: 1.0,
                origin: Vec2::ZERO,
                cols: 0,
                rows: 0,
                cells: Vec::new(),
            },
            elevation: Elevation {
                cell: 1.0,
                origin: Vec2::ZERO,
                cols: 2,
                rows: 2,
                heights: vec![0.0; 4],
            },
            shore: Shore::default(),
            chunks: BTreeMap::new(),
            extent: Extent::Streamed,
        }
    }
}

/// Where the buildings, trees and vehicles come from.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Extent {
    /// Everything came in one `world.json`: the world is always ready.
    Whole,
    /// Built from `base.json`; ready only where the shell has loaded the chunks around a point.
    Streamed,
}

#[derive(Debug, Clone, PartialEq)]
pub struct World {
    pub min: Vec2,
    pub max: Vec2,
    pub places: Vec<Place>,
    pub people: Vec<Person>,
    pub spawn: Spawn,
    /// The filtered-water machine, once the neighbourhood is settled ([`World::with_neighbourhood`]).
    pub kiosk: Option<Vec2>,
    /// The home you can walk into ([`World::with_home`]); without it the house is solid.
    pub home: Option<Home>,
    /// How far this version lets you wander; `None` is the whole map.
    pub stroll: Option<Stroll>,
    terrain: Terrain,
    elevation: Elevation,
    /// The surveyed quay lines and pier outlines, finer than the terrain raster near the water.
    shore: Shore,
    chunks: BTreeMap<ChunkId, Chunk>,
    extent: Extent,
}

/// The part of the town that is drawn in full: a circle the player is gently kept inside.
#[derive(Debug, Clone, Copy, PartialEq, Deserialize)]
pub struct Stroll {
    pub centre: Vec2,
    pub radius: f32,
}

impl Stroll {
    /// The nearest point of the circle to `p`: `p` itself when inside.
    pub fn keep(&self, p: Vec2) -> Vec2 {
        self.centre + (p - self.centre).clamp_length_max(self.radius)
    }

    pub fn contains(&self, p: Vec2) -> bool {
        p.distance(self.centre) <= self.radius
    }
}

// --- file format (only the fields the rules need; the renderer reads the rest) -----------------

#[derive(Deserialize)]
struct WorldFile {
    bounds: BoundsFile,
    terrain: TerrainFile,
    elevation: ElevationFile,
    /// Absent from `base.json`: then the world is streamed.
    buildings: Option<Vec<BuildingFile>>,
    trees: Option<Vec<Tree>>,
    vehicles: Option<Vec<VehicleFile>>,
    barriers: Option<Vec<BarrierFile>>,
    boats: Option<Vec<BoatFile>>,
    /// Quay lines, water on the right of each (absent from older files and test worlds).
    #[serde(default)]
    seawalls: Vec<Vec<Vec2>>,
    #[serde(default)]
    piers: Vec<PierFile>,
    places: Vec<Place>,
    people: Vec<Person>,
    spawn: Spawn,
    #[serde(default)]
    stroll: Option<Stroll>,
}

/// `neighbourhood.json`: the people around the home and the spots the first day uses, in the
/// world's own coordinates.
#[derive(Deserialize)]
struct NeighbourhoodFile {
    people: Vec<Person>,
    kiosk: KioskFile,
}

#[derive(Deserialize)]
struct KioskFile {
    pos: Vec2,
}

/// `c_<i>_<j>.json`; `{}` is an empty chunk.
#[derive(Deserialize)]
struct ChunkFile {
    #[serde(default)]
    buildings: Vec<BuildingFile>,
    #[serde(default)]
    trees: Vec<Tree>,
    #[serde(default)]
    vehicles: Vec<VehicleFile>,
    #[serde(default)]
    barriers: Vec<BarrierFile>,
    #[serde(default)]
    boats: Vec<BoatFile>,
}

/// A surveyed barrier: its centre line, as drawn on the aerial imagery. Anchored (for its tile)
/// at the mean of its points.
#[derive(Deserialize)]
struct BarrierFile {
    id: String,
    kind: BarrierKind,
    height: f32,
    points: Vec<Vec2>,
}

#[derive(Deserialize)]
struct VehicleFile {
    id: String,
    kind: VehicleKind,
    pos: Vec2,
    heading: f32,
}

impl From<VehicleFile> for Vehicle {
    fn from(v: VehicleFile) -> Vehicle {
        Vehicle::new(v.id, v.kind, v.pos, v.heading)
    }
}

#[derive(Deserialize)]
struct BoatFile {
    id: String,
    kind: BoatKind,
    berth: Berth,
    pos: Vec2,
    heading: f32,
    length: f32,
}

impl From<BoatFile> for Boat {
    fn from(b: BoatFile) -> Boat {
        Boat::new(b.id, b.kind, b.berth, b.pos, b.heading, b.length)
    }
}

#[derive(Deserialize)]
struct BoundsFile {
    min: Vec2,
    max: Vec2,
}

#[derive(Deserialize)]
struct TerrainFile {
    cell: f32,
    origin: Vec2,
    cols: usize,
    rows: usize,
    /// Per row: alternating `value, count` pairs.
    runs: Vec<Vec<u32>>,
}

#[derive(Deserialize)]
struct ElevationFile {
    cell: f32,
    origin: Vec2,
    cols: usize,
    rows: usize,
    /// Metres = `offset + scale * value`, values little-endian `u16`, row-major from the south-west.
    offset: f32,
    scale: f32,
    data: String,
}

#[derive(Deserialize)]
struct BuildingFile {
    id: i64,
    kind: BuildingKind,
    top: f32,
    footprint: Vec<Vec2>,
    #[serde(default)]
    parts: Vec<RoofPart>,
}

impl World {
    /// Build a world from a full `world.json` ("whole": every chunk counts as loaded) or from
    /// `base.json` without `buildings`, `trees` and `vehicles` ("streamed": load chunks with
    /// [`World::with_chunk`]).
    pub fn from_json(json: &str) -> Result<World, WorldError> {
        let file: WorldFile = serde_json::from_str(json)?;
        let terrain = decode_terrain(&file.terrain)?;
        let people = file
            .people
            .into_iter()
            .map(checked_person)
            .collect::<Result<Vec<_>, _>>()?;
        let elevation = decode_elevation(&file.elevation)?;
        let (extent, chunks) = match (
            file.buildings,
            file.trees,
            file.vehicles,
            file.barriers,
            file.boats,
        ) {
            (None, None, None, None, None) => (Extent::Streamed, BTreeMap::new()),
            (buildings, trees, vehicles, barriers, boats) => (
                Extent::Whole,
                distribute(
                    decode_buildings(buildings.unwrap_or_default())?,
                    trees.unwrap_or_default(),
                    vehicles
                        .unwrap_or_default()
                        .into_iter()
                        .map(Vehicle::from)
                        .collect(),
                    decode_barriers(&barriers.unwrap_or_default())?,
                    boats
                        .unwrap_or_default()
                        .into_iter()
                        .map(Boat::from)
                        .collect(),
                ),
            ),
        };
        Ok(World {
            min: file.bounds.min,
            max: file.bounds.max,
            places: file.places,
            people,
            spawn: file.spawn,
            kiosk: None,
            home: None,
            stroll: file.stroll,
            terrain,
            elevation,
            shore: Shore::from_files(file.seawalls, file.piers),
            chunks,
            extent,
        })
    }

    /// The world with the home's neighbourhood settled in, from the text of `neighbourhood.json`:
    /// its people join the town's (after them, so nobody's [`PersonId`] changes) and the water
    /// machine gets its place. Do this before the game starts.
    pub fn with_neighbourhood(self, json: &str) -> Result<World, WorldError> {
        let file: NeighbourhoodFile = serde_json::from_str(json)?;
        let newcomers = file
            .people
            .into_iter()
            .map(checked_person)
            .collect::<Result<Vec<_>, _>>()?;
        Ok(World {
            people: self.people.into_iter().chain(newcomers).collect(),
            kiosk: Some(file.kiosk.pos),
            ..self
        })
    }

    /// The world with the home opened up, from the text of `home.json`: its walls, floors and
    /// furniture take the place of the solid house, the game begins in its bed, and "home" is its
    /// street door. Do this before the game starts.
    pub fn with_home(self, json: &str) -> Result<World, WorldError> {
        let home: Home = serde_json::from_str(json)?;
        Ok(World {
            spawn: Spawn {
                pos: home.door.pos,
                facing: home.door.facing,
            },
            home: Some(home),
            ..self
        })
    }

    /// Whether `pos` (feet) is in one of the home's rooms.
    pub fn setting(&self, pos: Vec3) -> Setting {
        self.home
            .as_ref()
            .and_then(|h| h.room_at(pos))
            .map_or(Setting::Outdoors, |room| Setting::Indoors { room })
    }

    /// What building `b` is made of for the rules: one block up to its roof, or the home's walls
    /// and floors.
    fn body<'a>(&'a self, b: &'a Building) -> impl Iterator<Item = Solid<'a>> {
        let home = self.home.as_ref().filter(|h| h.building == b.id);
        home.is_none().then(|| Solid::from(b)).into_iter().chain(
            home.into_iter()
                .flat_map(|h| h.solids.iter().map(Solid::from)),
        )
    }

    /// The world with chunk `id` loaded from the text of `c_<i>_<j>.json`, replacing any chunk
    /// already loaded under that id.
    pub fn with_chunk(self, id: ChunkId, json: &str) -> Result<World, WorldError> {
        Ok(self.with_loaded_chunk(id, Chunk::from_json(id, json)?))
    }

    /// The world with an already parsed chunk loaded under `id`, replacing any chunk there.
    /// Lets a shell parse first and keep its world when the text is broken.
    #[must_use]
    pub fn with_loaded_chunk(self, id: ChunkId, chunk: Chunk) -> World {
        World {
            chunks: self.chunks.into_iter().chain([(id, chunk)]).collect(),
            ..self
        }
    }

    /// The world without chunk `id` (unchanged if it was not loaded).
    #[must_use]
    pub fn without_chunk(self, id: ChunkId) -> World {
        World {
            chunks: self.chunks.into_iter().filter(|(k, _)| *k != id).collect(),
            ..self
        }
    }

    /// Whether everything that can reach `p` is loaded: the 3×3 tiles around it.
    pub fn ready_at(&self, p: Vec2) -> bool {
        match self.extent {
            Extent::Whole => true,
            Extent::Streamed => ChunkId::of(p)
                .around()
                .all(|id| self.chunks.contains_key(&id)),
        }
    }

    /// Ids of the loaded chunks, in order.
    pub fn chunk_ids(&self) -> impl Iterator<Item = ChunkId> + '_ {
        self.chunks.keys().copied()
    }

    /// Every loaded building, chunk by chunk.
    pub fn buildings(&self) -> impl Iterator<Item = &Building> {
        self.chunks.values().flat_map(|c| c.buildings.iter())
    }

    /// Every loaded tree, chunk by chunk.
    pub fn trees(&self) -> impl Iterator<Item = &Tree> {
        self.chunks.values().flat_map(|c| c.trees.iter())
    }

    /// Every loaded parked vehicle, chunk by chunk.
    pub fn vehicles(&self) -> impl Iterator<Item = &Vehicle> {
        self.chunks.values().flat_map(|c| c.vehicles.iter())
    }

    /// Every loaded piece of a surveyed wall, hedge or kerb, chunk by chunk.
    pub fn barrier_pieces(&self) -> impl Iterator<Item = &BarrierPiece> {
        self.chunks.values().flat_map(|c| c.barriers.iter())
    }

    /// Every loaded boat, chunk by chunk.
    pub fn boats(&self) -> impl Iterator<Item = &Boat> {
        self.chunks.values().flat_map(|c| c.boats.iter())
    }

    /// Boats whose hulls could be within reach of `p`.
    pub fn boats_near(&self, p: Vec2) -> impl Iterator<Item = &Boat> {
        self.chunks_around(p).flat_map(move |c| {
            c.boat_index
                .bucket(p)
                .into_iter()
                .flatten()
                .filter_map(|&i| c.boats.get(i))
        })
    }

    /// Where a boat's deck is: afloat, its freeboard above the sea; hauled out, on its cradle
    /// (keel blocks, then the hull's draft and freeboard) above the ground at its middle.
    pub fn boat_top(&self, b: &Boat) -> f32 {
        let hull = b.kind.hull();
        let deck = hull.deck * b.scale();
        match b.berth {
            Berth::Afloat => SEA_LEVEL + deck,
            Berth::Ashore => self.land_height(b.pos) + CRADLE + hull.draft * b.scale() + deck,
        }
    }

    /// Barrier pieces that could be within reach of `p`.
    pub fn barriers_near(&self, p: Vec2) -> impl Iterator<Item = &BarrierPiece> {
        self.chunks_around(p).flat_map(move |c| {
            c.barrier_index
                .bucket(p)
                .into_iter()
                .flatten()
                .filter_map(|&i| c.barriers.get(i))
        })
    }

    /// Where a barrier piece's top is: its height above the ground at its centre.
    pub fn barrier_top(&self, b: &BarrierPiece) -> f32 {
        self.land_height(b.centre) + b.height
    }

    /// Loaded chunks in the 3×3 tiles around `p`.
    fn chunks_around(&self, p: Vec2) -> impl Iterator<Item = &Chunk> {
        ChunkId::of(p)
            .around()
            .filter_map(|id| self.chunks.get(&id))
    }

    /// Ground type at a point; outside the map is open sea. Pier and mole decks are their
    /// outlines; within [`crate::SHORE_SNAP`] of a quay line the line decides land or water; elsewhere
    /// the 2 m terrain raster (a pier cell outside every outline is what its nearest other
    /// neighbour is: the outline cut it).
    pub fn ground_at(&self, p: Vec2) -> Ground {
        if self.shore.on_pier(p) {
            return Ground::Pier;
        }
        match (self.shore.side(p), self.raster_at(p)) {
            (Some((_, Side::Water)), _) => Ground::Sea,
            (Some((_, Side::Land)), Ground::Sea | Ground::Pier) => Ground::Land(Cover::Paved),
            (None, Ground::Pier) => self.beside_pier(p),
            (Some((_, Side::Land)) | None, ground) => ground,
        }
    }

    /// The surveyed quay lines and pier outlines.
    pub fn shore(&self) -> &Shore {
        &self.shore
    }

    /// The raster cell of `p` (column, row) when it is inside the raster.
    fn cell_of(&self, p: Vec2) -> Option<(usize, usize)> {
        let t = &self.terrain;
        let c = (p - t.origin) / t.cell;
        (c.x >= 0.0 && c.y >= 0.0)
            .then_some((c.x as usize, c.y as usize))
            .filter(|&(col, row)| col < t.cols && row < t.rows)
    }

    /// The terrain raster alone.
    fn raster_at(&self, p: Vec2) -> Ground {
        self.cell_of(p)
            .and_then(|(col, row)| self.terrain.cells.get(row * self.terrain.cols + col))
            .copied()
            .unwrap_or(Ground::Sea)
    }

    /// For a point in a pier cell but outside every pier outline: the nearest of the eight
    /// neighbouring cells that is not pier (by the larger axis distance to its centre, ties to the
    /// lower cell code, as `ground_at` in `osm_to_world.py`), or sea.
    fn beside_pier(&self, p: Vec2) -> Ground {
        let t = &self.terrain;
        let Some((col, row)) = self.cell_of(p) else {
            return Ground::Sea;
        };
        (-1i64..=1)
            .flat_map(|dr| (-1i64..=1).map(move |dc| (row as i64 + dr, col as i64 + dc)))
            .filter(|&(r, c)| r >= 0 && c >= 0 && (r as usize) < t.rows && (c as usize) < t.cols)
            .filter_map(|(r, c)| {
                let ground = *t.cells.get(r as usize * t.cols + c as usize)?;
                let centre = t.origin + (Vec2::new(c as f32, r as f32) + 0.5) * t.cell;
                let d = (p - centre).abs().max_element();
                (ground != Ground::Pier).then_some((d, cell_code(ground), ground))
            })
            .min_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)))
            .map_or(Ground::Sea, |(_, _, ground)| ground)
    }

    /// Buildings whose walls could be within reach of `p`.
    pub fn buildings_near(&self, p: Vec2) -> impl Iterator<Item = &Building> {
        self.chunks_around(p).flat_map(move |c| {
            c.index
                .bucket(p)
                .into_iter()
                .flatten()
                .filter_map(|&i| c.buildings.get(i))
        })
    }

    /// Trees whose trunks could be within reach of `p`.
    pub fn trees_near(&self, p: Vec2) -> impl Iterator<Item = &Tree> {
        self.chunks_around(p).flat_map(move |c| {
            c.tree_index
                .bucket(p)
                .into_iter()
                .flatten()
                .filter_map(|&i| c.trees.get(i))
        })
    }

    /// Parked vehicles whose bodies could be within reach of `p`.
    pub fn vehicles_near(&self, p: Vec2) -> impl Iterator<Item = &Vehicle> {
        self.chunks_around(p).flat_map(move |c| {
            c.vehicle_index
                .bucket(p)
                .into_iter()
                .flatten()
                .filter_map(|&i| c.vehicles.get(i))
        })
    }

    /// Where a vehicle's roof is: its body height above the ground at its centre.
    pub fn vehicle_top(&self, v: &Vehicle) -> f32 {
        self.land_height(v.pos) + v.kind.size().z
    }

    /// Everything solid within reach of `p`: buildings (and what stands on their roofs), parked
    /// vehicles, boats, then walls and hedges (kerbs are stepped over).
    pub fn solids_near(&self, p: Vec2) -> impl Iterator<Item = Solid<'_>> {
        self.buildings_near(p)
            .flat_map(|b| self.body(b).chain(b.parts.iter().map(|p| p.on(b.top))))
            .chain(self.boats_near(p).map(|b| Solid {
                footprint: &b.footprint,
                bottom: f32::NEG_INFINITY,
                top: self.boat_top(b),
            }))
            .chain(self.vehicles_near(p).map(|v| Solid {
                footprint: &v.footprint,
                bottom: f32::NEG_INFINITY,
                top: self.vehicle_top(v),
            }))
            .chain(
                self.barriers_near(p)
                    .filter(|b| b.contact() == Contact::Solid)
                    .map(|b| Solid {
                        footprint: &b.footprint,
                        bottom: f32::NEG_INFINITY,
                        top: self.barrier_top(b),
                    }),
            )
    }

    /// The highest roof (of a building or a vehicle) under `p` whose top is at most `max_z`.
    pub fn roof_under(&self, p: Vec2, max_z: f32) -> Option<f32> {
        self.solids_near(p)
            .filter(|s| s.top <= max_z && geom::contains(s.footprint, p))
            .map(|s| s.top)
            .reduce(f32::max)
    }

    /// The lowest underside over `p` that is above `min_z`: a ceiling, a balcony, the next flight.
    pub fn ceiling_over(&self, p: Vec2, min_z: f32) -> Option<f32> {
        self.solids_near(p)
            .filter(|s| s.bottom > min_z && geom::contains(s.footprint, p))
            .map(|s| s.bottom)
            .reduce(f32::min)
    }

    /// Height of the land surface at `p` (bilinear between grid nodes, clamped at the edges).
    /// Defined over the sea too, where it means "if this were land"; check [`World::ground_at`].
    pub fn land_height(&self, point: Vec2) -> f32 {
        let grid = &self.elevation;
        let cell = ((point - grid.origin) / grid.cell).max(Vec2::ZERO);
        let col = (cell.x as usize).min(grid.cols.saturating_sub(2));
        let row = (cell.y as usize).min(grid.rows.saturating_sub(2));
        let frac = (cell - Vec2::new(col as f32, row as f32)).clamp(Vec2::ZERO, Vec2::ONE);
        let node = |c: usize, r: usize| grid.heights.get(r * grid.cols + c).copied().unwrap_or(0.0);
        let south = node(col, row) + (node(col + 1, row) - node(col, row)) * frac.x;
        let north = node(col, row + 1) + (node(col + 1, row + 1) - node(col, row + 1)) * frac.x;
        south + (north - south) * frac.y
    }

    pub fn person(&self, id: PersonId) -> Option<&Person> {
        self.people.get(usize::from(id.0))
    }

    pub fn person_ids(&self) -> impl Iterator<Item = PersonId> + '_ {
        (0..self.people.len()).map(|i| PersonId(i as u16))
    }

    pub fn place_ids(&self) -> impl Iterator<Item = PlaceId> + '_ {
        (0..self.places.len()).map(|i| PlaceId(i as u16))
    }

    pub fn place(&self, id: PlaceId) -> Option<&Place> {
        self.places.get(usize::from(id.0))
    }
}

fn decode_barriers(files: &[BarrierFile]) -> Result<Vec<BarrierPiece>, WorldError> {
    files
        .iter()
        .map(barrier_pieces)
        .collect::<Result<Vec<_>, _>>()
        .map(|pieces| pieces.into_iter().flatten().collect())
}

fn decode_buildings(files: Vec<BuildingFile>) -> Result<Vec<Building>, WorldError> {
    files
        .into_iter()
        .map(|b| {
            let (min, max) = geom::bounds(&b.footprint);
            (b.footprint.len() >= 3)
                .then_some(Building {
                    id: b.id,
                    kind: b.kind,
                    top: b.top,
                    footprint: b.footprint,
                    min,
                    max,
                    parts: b.parts,
                })
                .ok_or(WorldError::Footprint(b.id))
        })
        .collect()
}

impl Building {
    /// The point that decides its tile: the mean of its footprint vertices.
    pub fn anchor(&self) -> Vec2 {
        self.footprint.iter().copied().sum::<Vec2>() / self.footprint.len().max(1) as f32
    }
}

/// Sort a whole world's buildings, trees, vehicles and barrier pieces into the tiles of their
/// anchors, keeping their order. A barrier's pieces go to the tile of each piece's centre: in a
/// streamed world they stay with the barrier's anchor instead, which is never more than half
/// its length away (the 3×3 lookup covers both).
fn distribute(
    buildings: Vec<Building>,
    trees: Vec<Tree>,
    vehicles: Vec<Vehicle>,
    barriers: Vec<BarrierPiece>,
    boats: Vec<Boat>,
) -> BTreeMap<ChunkId, Chunk> {
    let by_tile = buildings
        .into_iter()
        .fold(BTreeMap::<ChunkId, Parts>::new(), |tiles, b| {
            let id = ChunkId::of(b.anchor());
            insert_with(tiles, id, |p| Parts {
                buildings: p.buildings.into_iter().chain([b]).collect(),
                ..p
            })
        });
    let by_tile = trees.into_iter().fold(by_tile, |tiles, t| {
        insert_with(tiles, ChunkId::of(t.pos), |p| Parts {
            trees: p.trees.into_iter().chain([t]).collect(),
            ..p
        })
    });
    let by_tile = vehicles.into_iter().fold(by_tile, |tiles, v| {
        insert_with(tiles, ChunkId::of(v.pos), |p| Parts {
            vehicles: p.vehicles.into_iter().chain([v]).collect(),
            ..p
        })
    });
    let by_tile = boats.into_iter().fold(by_tile, |tiles, b| {
        insert_with(tiles, ChunkId::of(b.pos), |p| Parts {
            boats: p.boats.into_iter().chain([b]).collect(),
            ..p
        })
    });
    barriers
        .into_iter()
        .fold(by_tile, |tiles, w| {
            insert_with(tiles, ChunkId::of(w.centre), |p| Parts {
                barriers: p.barriers.into_iter().chain([w]).collect(),
                ..p
            })
        })
        .into_iter()
        .map(|(id, p)| (id, Chunk::new(p)))
        .collect()
}

/// What one tile holds, before its indexes are built.
#[derive(Default)]
struct Parts {
    buildings: Vec<Building>,
    trees: Vec<Tree>,
    vehicles: Vec<Vehicle>,
    barriers: Vec<BarrierPiece>,
    boats: Vec<Boat>,
}

/// `map` with the entry at `key` (default if absent) replaced by `f` of it.
fn insert_with<K: Ord, V: Default>(
    map: BTreeMap<K, V>,
    key: K,
    f: impl FnOnce(V) -> V,
) -> BTreeMap<K, V> {
    // A local accumulator: the fold above owns the map, so updating one entry in place is the
    // clearest way to express "replace this value".
    let mut map = map;
    let value = f(map.remove(&key).unwrap_or_default());
    map.insert(key, value);
    map
}

impl Chunk {
    /// Parse the text of `c_<i>_<j>.json`; `{}` is an empty chunk. `id` only labels errors.
    pub fn from_json(id: ChunkId, json: &str) -> Result<Chunk, WorldError> {
        let file: ChunkFile =
            serde_json::from_str(json).map_err(|source| WorldError::Chunk { id, source })?;
        Ok(Chunk::new(Parts {
            buildings: decode_buildings(file.buildings)?,
            trees: file.trees,
            vehicles: file.vehicles.into_iter().map(Vehicle::from).collect(),
            barriers: decode_barriers(&file.barriers)?,
            boats: file.boats.into_iter().map(Boat::from).collect(),
        }))
    }

    fn new(parts: Parts) -> Chunk {
        let Parts {
            buildings,
            trees,
            vehicles,
            barriers,
            boats,
        } = parts;
        let index = build_index(&buildings.iter().map(|b| (b.min, b.max)).collect::<Vec<_>>());
        let tree_index = build_index(
            &trees
                .iter()
                .map(|t| (t.pos - t.trunk, t.pos + t.trunk))
                .collect::<Vec<_>>(),
        );
        let vehicle_index = build_index(&vehicles.iter().map(Vehicle::bounds).collect::<Vec<_>>());
        let barrier_index = build_index(
            &barriers
                .iter()
                .map(BarrierPiece::bounds)
                .collect::<Vec<_>>(),
        );
        let boat_index = build_index(&boats.iter().map(Boat::bounds).collect::<Vec<_>>());
        Chunk {
            buildings,
            trees,
            vehicles,
            barriers,
            boats,
            index,
            tree_index,
            vehicle_index,
            barrier_index,
            boat_index,
        }
    }
}

fn decode_terrain(t: &TerrainFile) -> Result<Terrain, WorldError> {
    if t.runs.len() != t.rows {
        return Err(WorldError::TerrainRows {
            got: t.runs.len(),
            expected: t.rows,
        });
    }
    let cells = t
        .runs
        .iter()
        .enumerate()
        .map(|(row, runs)| {
            let decoded = runs
                .as_chunks::<2>()
                .0
                .iter()
                .map(|pair| {
                    let ground = match pair[0] {
                        0 => Ok(Ground::Sea),
                        1 => Ok(Ground::Land(Cover::Paved)),
                        2 => Ok(Ground::Pier),
                        3 => Ok(Ground::Land(Cover::Scrub)),
                        4 => Ok(Ground::Land(Cover::Grass)),
                        5 => Ok(Ground::Land(Cover::Sand)),
                        6 => Ok(Ground::Land(Cover::Wood)),
                        7 => Ok(Ground::Land(Cover::Rock)),
                        8 => Ok(Ground::Land(Cover::Dirt)),
                        9 => Ok(Ground::Land(Cover::Courtyard)),
                        10 => Ok(Ground::Land(Cover::Garden)),
                        other => Err(WorldError::TerrainValue(other)),
                    }?;
                    Ok(std::iter::repeat_n(ground, pair[1] as usize))
                })
                .collect::<Result<Vec<_>, WorldError>>()?
                .into_iter()
                .flatten()
                .collect::<Vec<_>>();
            if decoded.len() == t.cols {
                Ok(decoded)
            } else {
                Err(WorldError::TerrainRow {
                    row,
                    got: decoded.len(),
                    expected: t.cols,
                })
            }
        })
        .collect::<Result<Vec<_>, _>>()?
        .into_iter()
        .flatten()
        .collect();
    Ok(Terrain {
        cell: t.cell,
        origin: t.origin,
        cols: t.cols,
        rows: t.rows,
        cells,
    })
}

/// The raster's value for a ground (the inverse of `decode_terrain`).
fn cell_code(g: Ground) -> u8 {
    match g {
        Ground::Sea => 0,
        Ground::Land(Cover::Paved) => 1,
        Ground::Pier => 2,
        Ground::Land(Cover::Scrub) => 3,
        Ground::Land(Cover::Grass) => 4,
        Ground::Land(Cover::Sand) => 5,
        Ground::Land(Cover::Wood) => 6,
        Ground::Land(Cover::Rock) => 7,
        Ground::Land(Cover::Dirt) => 8,
        Ground::Land(Cover::Courtyard) => 9,
        Ground::Land(Cover::Garden) => 10,
    }
}

fn decode_elevation(e: &ElevationFile) -> Result<Elevation, WorldError> {
    let bytes = base64_decode(&e.data).ok_or(WorldError::ElevationEncoding)?;
    let heights: Vec<f32> = bytes
        .as_chunks::<2>()
        .0
        .iter()
        .map(|&pair| e.offset + e.scale * f32::from(u16::from_le_bytes(pair)))
        .collect();
    let expected = e.cols * e.rows;
    if heights.len() != expected || e.cols < 2 || e.rows < 2 {
        return Err(WorldError::ElevationSize {
            got: heights.len(),
            expected,
        });
    }
    Ok(Elevation {
        cell: e.cell,
        origin: e.origin,
        cols: e.cols,
        rows: e.rows,
        heights,
    })
}

/// Standard base64 (RFC 4648, with padding). Small enough to keep the dependency list short.
fn base64_decode(text: &str) -> Option<Vec<u8>> {
    let value = |c: u8| match c {
        b'A'..=b'Z' => Some(c - b'A'),
        b'a'..=b'z' => Some(c - b'a' + 26),
        b'0'..=b'9' => Some(c - b'0' + 52),
        b'+' => Some(62),
        b'/' => Some(63),
        _ => None,
    };
    let body = text.trim_end_matches('=').as_bytes();
    let sextets = body
        .iter()
        .map(|&c| value(c))
        .collect::<Option<Vec<u8>>>()?;
    Some(
        sextets
            .chunks(4)
            .flat_map(|chunk| {
                let n = chunk
                    .iter()
                    .enumerate()
                    .fold(0_u32, |acc, (i, &v)| acc | (u32::from(v) << (18 - 6 * i)));
                let bytes = n.to_be_bytes();
                // 4 sextets → 3 bytes; a final chunk of 2 or 3 sextets → 1 or 2 bytes.
                bytes[1..chunk.len().max(1)].to_vec()
            })
            .collect(),
    )
}

#[cfg(test)]
pub(crate) fn base64_encode(bytes: &[u8]) -> String {
    const ALPHABET: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    bytes
        .chunks(3)
        .flat_map(|chunk| {
            let n = chunk
                .iter()
                .enumerate()
                .fold(0_u32, |acc, (i, &b)| acc | (u32::from(b) << (16 - 8 * i)));
            (0..4).map(move |i| {
                if i <= chunk.len() {
                    char::from(ALPHABET[((n >> (18 - 6 * i)) & 63) as usize])
                } else {
                    '='
                }
            })
        })
        .collect()
}

impl Index {
    pub(crate) fn bucket(&self, p: Vec2) -> Option<&Vec<usize>> {
        let c = (p - self.origin) / INDEX_CELL;
        (c.x >= 0.0 && c.y >= 0.0)
            .then_some((c.x as usize, c.y as usize))
            .filter(|&(col, row)| col < self.cols && row < self.rows)
            .and_then(|(col, row)| self.buckets.get(row * self.cols + col))
    }
}

/// Spatial index over bounding boxes: each cell lists every box it touches, grown by a margin.
/// The grid covers exactly the grown boxes; outside it nothing is near.
pub(crate) fn build_index(boxes: &[(Vec2, Vec2)]) -> Index {
    let (min, max) = boxes
        .iter()
        .map(|&(lo, hi)| (lo - INDEX_MARGIN, hi + INDEX_MARGIN))
        .reduce(|(a0, a1), (b0, b1)| (a0.min(b0), a1.max(b1)))
        .unwrap_or((Vec2::ZERO, Vec2::ZERO));
    let cols = ((max.x - min.x) / INDEX_CELL).ceil().max(1.0) as usize;
    let rows = ((max.y - min.y) / INDEX_CELL).ceil().max(1.0) as usize;
    let cell_of = |p: Vec2| {
        let c = ((p - min) / INDEX_CELL).floor();
        (
            (c.x.max(0.0) as usize).min(cols - 1),
            (c.y.max(0.0) as usize).min(rows - 1),
        )
    };
    let buckets = (0..rows * cols)
        .map(|cell| {
            let (col, row) = (cell % cols, cell / cols);
            boxes
                .iter()
                .enumerate()
                .filter(|(_, (lo, hi))| {
                    let (c0, r0) = cell_of(*lo - INDEX_MARGIN);
                    let (c1, r1) = cell_of(*hi + INDEX_MARGIN);
                    (c0..=c1).contains(&col) && (r0..=r1).contains(&row)
                })
                .map(|(i, _)| i)
                .collect()
        })
        .collect();
    Index {
        origin: min,
        cols,
        rows,
        buckets,
    }
}
