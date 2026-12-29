//! Level definitions as text maps, parsed into [`Level`] values.
//!
//! Map legend (one char per 8×8 tile, `ROWS` lines, each as long as the cavern is wide):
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
    Crane, Dir, Door, Grid, Guardian, Look, Motion, PLAYER_H, Patrol, Player, Point, Powder,
    ROUND_COLS, ROWS, Space, TILE, Tile, Way,
};

/// Colour scheme hint for renderers.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Theme {
    Amber,
    Moss,
    Ember,
    Brass,
    Malachite,
}

/// The place a cavern takes after: a hint for its tune and its decoration.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Culture {
    Norwegian,
    Greek,
    Arabic,
    Balkan,
    Russian,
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
    pub map: [&'static str; ROWS as usize],
    pub crane: Option<Crane>,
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
    /// Where each stick of dynamite lies.
    pub dynamite: Vec<Point>,
    pub powder: Option<Powder>,
    pub crane: Option<Crane>,
    pub exit: Point,
    pub start: Player,
    pub guardians: Vec<Guardian>,
}

#[derive(Debug, Clone, PartialEq, Eq, Error)]
pub enum LevelError {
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
}

/// What a single map character contributes.
enum Cell {
    Tile(Tile),
    Item,
    FrozenItem,
    Lever,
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
        'o' => Cell::Lever,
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
            Cell::Item
            | Cell::Lever
            | Cell::Dynamite
            | Cell::Plunger
            | Cell::Keg(_)
            | Cell::Exit
            | Cell::Start => Tile::Empty,
        })
        .collect();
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

    Ok(Level {
        name: def.name.to_owned(),
        theme: def.theme,
        culture: def.culture,
        space: def.space,
        air: def.air,
        tiles: Grid::new(def.space, tiles),
        items,
        levers: spots(|c| matches!(c, Cell::Lever)),
        dynamite: spots(|c| matches!(c, Cell::Dynamite)),
        powder,
        crane: def.crane,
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
