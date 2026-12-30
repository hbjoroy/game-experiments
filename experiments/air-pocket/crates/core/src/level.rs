//! Level definitions as text maps, parsed into [`Level`] values.
//!
//! Map legend (one char per 8×8 tile, as many lines and columns as the cavern's `Space` has):
//!
//! | char | meaning |
//! |------|---------|
//! | `.`  | empty |
//! | `=`  | floor (one-way platform) |
//! | `#`  | wall (solid) |
//! | `~`  | crumbling floor |
//! | `<` `>` | conveyor moving left / right |
//! | `^`  | hazard |
//! | `%`  | rubble: solid until blasted |
//! | `\|`  | gate: solid until a lever opens it for a while |
//! | `o`  | lever: touch it to open every gate |
//! | `s`  | lever: touch it to turn every conveyor round for a while |
//! | `A`…`D` | cylinder of a steam hammer, two wide: solid, and strikes the floor below on beat 1…4 |
//! | `!`  | dynamite: touch it to carry it, push against rubble to light it |
//! | `U`  | horn: a floor that throws you up two terraces when it blows |
//! | `w`  | molten metal: deadly |
//! | `T`  | plunger: touch it to light the cord of the powder barrels |
//! | `1`…`9` | powder barrels, in the order in which they go off |
//! | `*`  | item to collect |
//! | `c`  | item in a block of ice, which only a blast opens |
//! | `X`  | exit lift, a 2×2 block (top-left `X` is its position) |
//! | `P`  | player start: the tile of the player's *feet* (player is 1×2 tiles) |

use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::model::{
    Crane, Dir, Door, Engine, Grid, Guardian, HAMMER_W, Hammer, Look, Motion, PLAYER_H, Patrol,
    Player, Point, Powder, ROUND_COLS, ROWS, Space, TILE, Tile, Way, Works,
};

/// Colour scheme hint for renderers.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Theme {
    Amber,
    Moss,
    Ember,
    Brass,
    Malachite,
    Brick,
}

/// The place a cavern takes after: a hint for its tune and its decoration.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Culture {
    Norwegian,
    Greek,
    Arabic,
    Balkan,
    Russian,
    German,
}

/// Static description of a cavern, as written by a level designer.
#[derive(Debug, Clone, Copy)]
pub struct LevelDef {
    pub name: &'static str,
    pub theme: Theme,
    pub culture: Culture,
    pub space: Space,
    /// Air supply in ticks.
    pub air: u32,
    pub map: &'static [&'static str],
    pub crane: Option<Crane>,
    pub engine: Option<Engine>,
    pub guardians: &'static [Guardian],
}

/// A parsed, validated level.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Level {
    pub name: String,
    pub theme: Theme,
    pub culture: Culture,
    pub space: Space,
    pub air: u32,
    pub tiles: Grid,
    pub items: Vec<Point>,
    pub levers: Vec<Point>,
    pub works: Works,
    /// Where each stick of dynamite lies.
    pub dynamite: Vec<Point>,
    pub powder: Option<Powder>,
    pub crane: Option<Crane>,
    pub engine: Option<Engine>,
    pub hammers: Vec<Hammer>,
    pub exit: Point,
    pub start: Player,
    pub guardians: Vec<Guardian>,
}

#[derive(Debug, Clone, PartialEq, Eq, Error)]
pub enum LevelError {
    #[error("level {level}: {rows} rows, expected {expected}")]
    RowCount {
        level: String,
        rows: usize,
        expected: i32,
    },
    #[error("level {level}: row {row} has {len} columns, expected {expected}")]
    RowWidth {
        level: String,
        row: usize,
        len: usize,
        expected: i32,
    },
    #[error("level {level}: unknown tile {ch:?} at ({col}, {row})")]
    UnknownTile {
        level: String,
        ch: char,
        col: usize,
        row: usize,
    },
    #[error("level {level}: needs exactly one player start, found {found}")]
    PlayerStart { level: String, found: usize },
    #[error("level {level}: needs an exit")]
    NoExit { level: String },
    #[error("level {level}: needs at least one item")]
    NoItems { level: String },
    #[error("level {level}: needs one plunger and barrels 1, 2, 3…, or neither")]
    Powder { level: String },
    #[error("level {level}: its levers must work either gates or conveyors")]
    Levers { level: String },
    #[error("level {level}: a steam hammer needs a cylinder two tiles wide and a floor below it")]
    Hammer { level: String },
}

/// What a single map character contributes.
enum Cell {
    Tile(Tile),
    Item,
    FrozenItem,
    Lever(Works),
    /// A piece of the cylinder of a hammer that strikes on this beat.
    Cylinder(u32),
    Dynamite,
    Plunger,
    /// Its place in the order in which they go off, from 1.
    Keg(u32),
    Exit,
    Start,
}

fn cell(ch: char) -> Option<Cell> {
    Some(match ch {
        '.' => Cell::Tile(Tile::Empty),
        '=' => Cell::Tile(Tile::Floor),
        '#' => Cell::Tile(Tile::Wall),
        '~' => Cell::Tile(Tile::Crumble { wear: 0 }),
        '<' => Cell::Tile(Tile::Conveyor(Dir::Left)),
        '>' => Cell::Tile(Tile::Conveyor(Dir::Right)),
        '^' => Cell::Tile(Tile::Hazard),
        '%' => Cell::Tile(Tile::Rubble),
        '|' => Cell::Tile(Tile::Gate(Door::Shut)),
        'U' => Cell::Tile(Tile::Horn),
        'w' => Cell::Tile(Tile::Molten),
        'T' => Cell::Plunger,
        '1'..='9' => Cell::Keg(ch.to_digit(10)?),
        'c' => Cell::FrozenItem,
        'o' => Cell::Lever(Works::Gates),
        's' => Cell::Lever(Works::Belts),
        'A'..='D' => Cell::Cylinder(u32::from(ch) - u32::from('A')),
        '!' => Cell::Dynamite,
        '*' => Cell::Item,
        'X' => Cell::Exit,
        'P' => Cell::Start,
        _ => return None,
    })
}

/// What is where on the map, row by row.
fn cells(def: &LevelDef) -> Result<Vec<(usize, usize, Cell)>, LevelError> {
    let level = || def.name.to_owned();
    if def.map.len() != def.space.rows() as usize {
        return Err(LevelError::RowCount {
            level: level(),
            rows: def.map.len(),
            expected: def.space.rows(),
        });
    }
    let expected = def.space.cols();
    let rows = def.map.iter().enumerate().map(|(row, line)| {
        let chars: Vec<char> = line.chars().collect();
        if chars.len() != expected as usize {
            return Err(LevelError::RowWidth {
                level: level(),
                row,
                len: chars.len(),
                expected,
            });
        }
        chars
            .into_iter()
            .enumerate()
            .map(|(col, ch)| {
                let unknown = || LevelError::UnknownTile {
                    level: level(),
                    ch,
                    col,
                    row,
                };
                cell(ch).map(|c| (col, row, c)).ok_or_else(unknown)
            })
            .collect::<Result<Vec<_>, _>>()
    });
    Ok(rows
        .collect::<Result<Vec<_>, _>>()?
        .into_iter()
        .flatten()
        .collect())
}

/// The hammer under every cylinder: as wide as it, and over the first floor below.
fn hammers(cells: &[(usize, usize, Cell)], tiles: &Grid) -> Option<Vec<Hammer>> {
    let mouth = |col: i32, row: i32| {
        tiles.at(col, row) == Tile::Cylinder && tiles.at(col, row + 1) != Tile::Cylinder
    };
    cells
        .iter()
        .filter_map(|(col, row, c)| match c {
            Cell::Cylinder(beat) => Some((*col as i32, *row as i32, *beat)),
            _ => None,
        })
        .filter(|&(col, row, _)| mouth(col, row) && !mouth(col - 1, row))
        .map(|(col, row, beat)| {
            let cols = col..tiles.space().cols();
            let width = cols.take_while(|&c| mouth(c, row)).count() as i32;
            let floor = (row + 1..tiles.space().rows()).find(|&r| tiles.at(col, r).is_standable());
            floor
                .filter(|_| width * TILE == HAMMER_W)
                .map(|floor| Hammer {
                    x: col * TILE,
                    floor: floor * TILE,
                    beat,
                })
        })
        .collect()
}

pub fn parse(def: &LevelDef) -> Result<Level, LevelError> {
    let level = || def.name.to_owned();
    let cells = cells(def)?;

    let at = |col: usize, row: usize| Point {
        x: col as i32 * TILE,
        y: row as i32 * TILE,
    };

    let tiles = cells
        .iter()
        .map(|(_, _, c)| match c {
            Cell::Tile(t) => *t,
            Cell::FrozenItem => Tile::Ice,
            Cell::Cylinder(_) => Tile::Cylinder,
            Cell::Item
            | Cell::Lever(_)
            | Cell::Dynamite
            | Cell::Plunger
            | Cell::Keg(_)
            | Cell::Exit
            | Cell::Start => Tile::Empty,
        })
        .collect();
    let tiles = Grid::new(def.space, tiles);
    let spots = |wanted: fn(&Cell) -> bool| -> Vec<Point> {
        cells
            .iter()
            .filter(|(_, _, c)| wanted(c))
            .map(|&(col, row, _)| at(col, row))
            .collect()
    };
    let items = spots(|c| matches!(c, Cell::Item | Cell::FrozenItem));
    let starts: Vec<Point> = cells
        .iter()
        .filter(|(_, _, c)| matches!(c, Cell::Start))
        // The marker is the feet tile; the player's position is its top-left, one tile higher.
        .map(|&(col, row, _)| Point {
            y: at(col, row).y - TILE,
            ..at(col, row)
        })
        .collect();
    let exit = cells
        .iter()
        .find(|(_, _, c)| matches!(c, Cell::Exit))
        .map(|&(col, row, _)| at(col, row))
        .ok_or_else(|| LevelError::NoExit { level: level() })?;

    let [start] = starts[..] else {
        return Err(LevelError::PlayerStart {
            level: level(),
            found: starts.len(),
        });
    };
    if items.is_empty() {
        return Err(LevelError::NoItems { level: level() });
    }
    let kegs: Vec<Point> = (1..=9)
        .flat_map(|n| {
            cells
                .iter()
                .filter(move |(_, _, c)| matches!(c, Cell::Keg(k) if *k == n))
                .map(|&(col, row, _)| at(col, row))
        })
        .collect();
    let powder = match spots(|c| matches!(c, Cell::Plunger))[..] {
        [] if kegs.is_empty() => None,
        [plunger] if !kegs.is_empty() => Some(Powder { plunger, kegs }),
        _ => return Err(LevelError::Powder { level: level() }),
    };
    let gates = spots(|c| matches!(c, Cell::Lever(Works::Gates)));
    let belts = spots(|c| matches!(c, Cell::Lever(Works::Belts)));
    let (levers, works) = match (gates.is_empty(), belts.is_empty()) {
        (_, true) => (gates, Works::Gates),
        (true, false) => (belts, Works::Belts),
        (false, false) => return Err(LevelError::Levers { level: level() }),
    };
    let hammers = hammers(&cells, &tiles).ok_or_else(|| LevelError::Hammer { level: level() })?;

    Ok(Level {
        name: def.name.to_owned(),
        theme: def.theme,
        culture: def.culture,
        space: def.space,
        air: def.air,
        tiles,
        items,
        levers,
        works,
        dynamite: spots(|c| matches!(c, Cell::Dynamite)),
        powder,
        crane: def.crane,
        engine: def.engine,
        hammers,
        exit,
        start: Player {
            pos: start,
            facing: Dir::Right,
            motion: Motion::Grounded,
            depth: def.space.depth_of_row((start.y + PLAYER_H) / TILE),
        },
        guardians: def.guardians.to_vec(),
    })
}

/// Guardian constructors in tile units, to keep level definitions readable.
pub const fn walker(look: Look, row: i32, cols: (i32, i32), period: u8) -> Guardian {
    let (_, h) = look.size();
    Guardian {
        look,
        // Stands on the floor whose top is at `row + 1`.
        patrol: Patrol::Horizontal {
            y: (row + 1) * TILE - h,
            min: cols.0 * TILE,
            max: cols.1 * TILE,
        },
        at: cols.0 * TILE,
        way: Way::Forward,
        period,
    }
}

pub const fn flyer(look: Look, col: i32, rows: (i32, i32), period: u8) -> Guardian {
    Guardian {
        look,
        patrol: Patrol::Vertical {
            x: col * TILE,
            min: rows.0 * TILE,
            max: rows.1 * TILE,
        },
        at: rows.0 * TILE,
        way: Way::Forward,
        period,
    }
}

/// An ore cart that rolls round the foot of a tower, to the left, starting at column `col`.
pub const fn cart(col: i32) -> Guardian {
    let (_, h) = Look::Cart.size();
    Guardian {
        look: Look::Cart,
        patrol: Patrol::Round {
            y: (ROWS - 1) * TILE - h,
            lap: ROUND_COLS * TILE,
        },
        at: col * TILE,
        way: Way::Back,
        period: 1,
    }
}

/// A crane whose bucket holds the player level with row `row`, its left edge between two columns.
pub const fn crane(row: i32, cols: (i32, i32)) -> Crane {
    Crane {
        y: row * TILE,
        min: cols.0 * TILE,
        max: cols.1 * TILE,
    }
}

/// A man engine whose rods take up two columns each from `col`, going from row `rows.0` down to `rows.1`.
pub const fn engine(col: i32, rows: (i32, i32)) -> Engine {
    Engine {
        x: col * TILE,
        top: rows.0 * TILE,
        bottom: rows.1 * TILE,
    }
}

/// Start a guardian at the far end of its route, heading back.
pub const fn from_end(g: Guardian) -> Guardian {
    let max = match g.patrol {
        Patrol::Horizontal { max, .. } | Patrol::Vertical { max, .. } => max,
        Patrol::Round { lap, .. } => lap - 1,
    };
    Guardian {
        at: max,
        way: Way::Back,
        ..g
    }
}
