//! The static world of Parikia: terrain, buildings, places and people.
//!
//! Loaded once from `assets/export/world.json` (generated from OpenStreetMap by
//! `assets/scripts/osm_to_world.py`) and never changed by the rules. Coordinates are metres:
//! `x` east, `y` north, `z` up, origin near the harbour.

use glam::Vec2;
use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::geom;

/// Height of the sea surface relative to street level.
pub const SEA_LEVEL: f32 = -0.7;
const INDEX_CELL: f32 = 16.0;
/// Buildings are inserted into every index cell their bounds touch, grown by this margin, so a
/// single-cell lookup finds every wall within reach of the player.
const INDEX_MARGIN: f32 = 1.5;

#[derive(Debug, Error)]
pub enum WorldError {
    #[error("world.json is not valid: {0}")]
    Json(#[from] serde_json::Error),
    #[error("terrain row {row} covers {got} cells, expected {expected}")]
    TerrainRow {
        row: usize,
        got: usize,
        expected: usize,
    },
    #[error("terrain has {got} rows, expected {expected}")]
    TerrainRows { got: usize, expected: usize },
    #[error("terrain cell value {0} is not sea (0), land (1) or pier (2)")]
    TerrainValue(u32),
    #[error("building {0} has fewer than three corners")]
    Footprint(i64),
    #[error("{0} has no lines for one of the familiarity levels")]
    Lines(String),
}

/// What the ground is made of at a point.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Ground {
    Sea,
    Land,
    Pier,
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
    pub height: f32,
    pub footprint: Vec<Vec2>,
    pub min: Vec2,
    pub max: Vec2,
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

#[derive(Debug, Clone, PartialEq)]
struct Index {
    origin: Vec2,
    cols: usize,
    rows: usize,
    buckets: Vec<Vec<usize>>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct World {
    pub min: Vec2,
    pub max: Vec2,
    pub buildings: Vec<Building>,
    pub places: Vec<Place>,
    pub people: Vec<Person>,
    pub spawn: Spawn,
    terrain: Terrain,
    index: Index,
}

// --- file format (only the fields the rules need; the renderer reads the rest) -----------------

#[derive(Deserialize)]
struct WorldFile {
    bounds: BoundsFile,
    terrain: TerrainFile,
    buildings: Vec<BuildingFile>,
    places: Vec<Place>,
    people: Vec<Person>,
    spawn: Spawn,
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
struct BuildingFile {
    id: i64,
    kind: BuildingKind,
    height: f32,
    footprint: Vec<Vec2>,
}

impl World {
    pub fn from_json(json: &str) -> Result<World, WorldError> {
        let file: WorldFile = serde_json::from_str(json)?;
        let terrain = decode_terrain(&file.terrain)?;
        let buildings = file
            .buildings
            .into_iter()
            .map(|b| {
                let (min, max) = geom::bounds(&b.footprint);
                (b.footprint.len() >= 3)
                    .then_some(Building {
                        id: b.id,
                        kind: b.kind,
                        height: b.height,
                        footprint: b.footprint,
                        min,
                        max,
                    })
                    .ok_or(WorldError::Footprint(b.id))
            })
            .collect::<Result<Vec<_>, _>>()?;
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
        let index = build_index(file.bounds.min, file.bounds.max, &buildings);
        Ok(World {
            min: file.bounds.min,
            max: file.bounds.max,
            buildings,
            places: file.places,
            people,
            spawn: file.spawn,
            terrain,
            index,
        })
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
        let ix = &self.index;
        let c = (p - ix.origin) / INDEX_CELL;
        let bucket = (c.x >= 0.0 && c.y >= 0.0)
            .then_some((c.x as usize, c.y as usize))
            .filter(|&(col, row)| col < ix.cols && row < ix.rows)
            .and_then(|(col, row)| ix.buckets.get(row * ix.cols + col));
        bucket
            .into_iter()
            .flatten()
            .filter_map(|&i| self.buildings.get(i))
    }

    /// The highest roof under `p` whose top is at most `max_z`.
    pub fn roof_under(&self, p: Vec2, max_z: f32) -> Option<f32> {
        self.buildings_near(p)
            .filter(|b| b.height <= max_z && geom::contains(&b.footprint, p))
            .map(|b| b.height)
            .reduce(f32::max)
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
                        1 => Ok(Ground::Land),
                        2 => Ok(Ground::Pier),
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

fn build_index(min: Vec2, max: Vec2, buildings: &[Building]) -> Index {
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
            buildings
                .iter()
                .enumerate()
                .filter(|(_, b)| {
                    let (c0, r0) = cell_of(b.min - INDEX_MARGIN);
                    let (c1, r1) = cell_of(b.max + INDEX_MARGIN);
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
