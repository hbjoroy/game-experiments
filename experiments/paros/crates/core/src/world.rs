//! The static world of Parikia: terrain, buildings, places and people.
//!
//! Built from `assets/export/world.json` (generated from OpenStreetMap by
//! `assets/scripts/osm_to_world.py`) or streamed: `base.json` first, then buildings, trees,
//! parked vehicles and surveyed walls, hedges and kerbs in 128 m chunks as the player nears them (see `docs/streaming.md`). The rules never change it;
//! the shell swaps chunks in and out with [`World::with_chunk`] and [`World::without_chunk`].
//! Coordinates are metres: `x` east, `y` north, `z` up, origin near the harbour.

use std::collections::BTreeMap;
use std::fmt;

use glam::{Vec2, Vec3};
use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::geom;

/// Height of the sea surface. Heights are metres above sea level; the waterfront is a little above.
pub const SEA_LEVEL: f32 = 0.0;
/// Top of the harbour quays, piers and moles: the converter keeps quays, streets and squares at
/// least this high (beach sand and armour stone run lower, into the water) and lays every pier
/// deck at it; the client draws piers there (`QUAY_LEVEL` in `osm_to_world.py`, `PIER_TOP` in
/// `web/src/types.ts`).
pub const QUAY_LEVEL: f32 = 1.2;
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
}

/// Something solid with a flat top: a building's roof or a parked vehicle's roof. The movement
/// rules see only this, so a car is walked into, vaulted, climbed and stood on like a low wall.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Solid<'a> {
    /// Closed ring without the repeated first point.
    pub footprint: &'a [Vec2],
    /// Absolute height of the top (metres above sea level).
    pub top: f32,
}

impl<'a> From<&'a Building> for Solid<'a> {
    fn from(b: &'a Building) -> Solid<'a> {
        Solid {
            footprint: &b.footprint,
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
struct Index {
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

/// The buildings, trees, parked vehicles and barrier pieces anchored in one tile, with their
/// spatial indexes.
/// Parse one with [`Chunk::from_json`]; [`World::with_chunk`] does both steps at once.
#[derive(Debug, Clone, PartialEq)]
pub struct Chunk {
    buildings: Vec<Building>,
    trees: Vec<Tree>,
    vehicles: Vec<Vehicle>,
    barriers: Vec<BarrierPiece>,
    index: Index,
    tree_index: Index,
    vehicle_index: Index,
    barrier_index: Index,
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
    terrain: Terrain,
    elevation: Elevation,
    chunks: BTreeMap<ChunkId, Chunk>,
    extent: Extent,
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
    places: Vec<Place>,
    people: Vec<Person>,
    spawn: Spawn,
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
            .map(|p| {
                let l = &p.lines;
                if l.stranger.is_empty() || l.acquainted.is_empty() || l.friend.is_empty() {
                    Err(WorldError::Lines(p.name))
                } else {
                    Ok(p)
                }
            })
            .collect::<Result<Vec<_>, _>>()?;
        let elevation = decode_elevation(&file.elevation)?;
        let (extent, chunks) = match (file.buildings, file.trees, file.vehicles, file.barriers) {
            (None, None, None, None) => (Extent::Streamed, BTreeMap::new()),
            (buildings, trees, vehicles, barriers) => (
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
                ),
            ),
        };
        Ok(World {
            min: file.bounds.min,
            max: file.bounds.max,
            places: file.places,
            people,
            spawn: file.spawn,
            terrain,
            elevation,
            chunks,
            extent,
        })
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

    /// Ground type at a point; outside the map is open sea.
    pub fn ground_at(&self, p: Vec2) -> Ground {
        let t = &self.terrain;
        let c = (p - t.origin) / t.cell;
        if c.x < 0.0 || c.y < 0.0 {
            return Ground::Sea;
        }
        let (col, row) = (c.x as usize, c.y as usize);
        if col >= t.cols || row >= t.rows {
            return Ground::Sea;
        }
        t.cells
            .get(row * t.cols + col)
            .copied()
            .unwrap_or(Ground::Sea)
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

    /// Everything solid within reach of `p`: buildings, parked vehicles, then walls and hedges
    /// (kerbs are stepped over).
    pub fn solids_near(&self, p: Vec2) -> impl Iterator<Item = Solid<'_>> {
        self.buildings_near(p)
            .map(Solid::from)
            .chain(self.vehicles_near(p).map(|v| Solid {
                footprint: &v.footprint,
                top: self.vehicle_top(v),
            }))
            .chain(
                self.barriers_near(p)
                    .filter(|b| b.contact() == Contact::Solid)
                    .map(|b| Solid {
                        footprint: &b.footprint,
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
) -> BTreeMap<ChunkId, Chunk> {
    type Parts = (Vec<Building>, Vec<Tree>, Vec<Vehicle>, Vec<BarrierPiece>);
    let by_tile = buildings
        .into_iter()
        .fold(BTreeMap::<ChunkId, Parts>::new(), |tiles, b| {
            let id = ChunkId::of(b.anchor());
            insert_with(tiles, id, |(bs, ts, vs, ws)| {
                (bs.into_iter().chain([b]).collect(), ts, vs, ws)
            })
        });
    let by_tile = trees.into_iter().fold(by_tile, |tiles, t| {
        insert_with(tiles, ChunkId::of(t.pos), |(bs, ts, vs, ws)| {
            (bs, ts.into_iter().chain([t]).collect(), vs, ws)
        })
    });
    let by_tile = vehicles.into_iter().fold(by_tile, |tiles, v| {
        insert_with(tiles, ChunkId::of(v.pos), |(bs, ts, vs, ws)| {
            (bs, ts, vs.into_iter().chain([v]).collect(), ws)
        })
    });
    barriers
        .into_iter()
        .fold(by_tile, |tiles, w| {
            insert_with(tiles, ChunkId::of(w.centre), |(bs, ts, vs, ws)| {
                (bs, ts, vs, ws.into_iter().chain([w]).collect())
            })
        })
        .into_iter()
        .map(|(id, (bs, ts, vs, ws))| (id, Chunk::new(bs, ts, vs, ws)))
        .collect()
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
        Ok(Chunk::new(
            decode_buildings(file.buildings)?,
            file.trees,
            file.vehicles.into_iter().map(Vehicle::from).collect(),
            decode_barriers(&file.barriers)?,
        ))
    }

    fn new(
        buildings: Vec<Building>,
        trees: Vec<Tree>,
        vehicles: Vec<Vehicle>,
        barriers: Vec<BarrierPiece>,
    ) -> Chunk {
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
        Chunk {
            buildings,
            trees,
            vehicles,
            barriers,
            index,
            tree_index,
            vehicle_index,
            barrier_index,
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
    fn bucket(&self, p: Vec2) -> Option<&Vec<usize>> {
        let c = (p - self.origin) / INDEX_CELL;
        (c.x >= 0.0 && c.y >= 0.0)
            .then_some((c.x as usize, c.y as usize))
            .filter(|&(col, row)| col < self.cols && row < self.rows)
            .and_then(|(col, row)| self.buckets.get(row * self.cols + col))
    }
}

/// Spatial index over bounding boxes: each cell lists every box it touches, grown by a margin.
/// The grid covers exactly the grown boxes; outside it nothing is near.
fn build_index(boxes: &[(Vec2, Vec2)]) -> Index {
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
