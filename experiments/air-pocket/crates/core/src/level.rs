//! Level definitions as text maps, parsed into [`Level`] values.
//!
//! Map legend (one char per 8×8 tile, `COLS × ROWS`):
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
//! | `*`  | item to collect |
//! | `X`  | exit lift, a 2×2 block (top-left `X` is its position) |
//! | `P`  | player start: the tile of the player's *feet* (player is 1×2 tiles) |

use serde::{Deserialize, Serialize};
use thiserror::Error;

use crate::model::{
    COLS, Crane, Dir, Door, Guardian, Look, Motion, PLAYER_H, Patrol, Player, Point, ROWS, Space,
    TILE, Tile, Way,
};

/// Colour scheme hint for renderers.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Theme {
    Amber,
    Moss,
    Ember,
    Brass,
}

/// The place a cavern takes after: a hint for its tune and its decoration.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize)]
pub enum Culture {
    Norwegian,
    Greek,
    Arabic,
    Balkan,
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
    pub tiles: Vec<Tile>,
    pub items: Vec<Point>,
    pub levers: Vec<Point>,
    /// Where each stick of dynamite lies.
    pub dynamite: Vec<Point>,
    pub crane: Option<Crane>,
    pub exit: Point,
    pub start: Player,
    pub guardians: Vec<Guardian>,
}

#[derive(Debug, Clone, PartialEq, Eq, Error)]
pub enum LevelError {
    #[error("level {level}: row {row} has {len} columns, expected {COLS}")]
    RowWidth {
        level: String,
        row: usize,
        len: usize,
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
}

/// What a single map character contributes.
enum Cell {
    Tile(Tile),
    Item,
    Lever,
    Dynamite,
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
        'o' => Cell::Lever,
        '!' => Cell::Dynamite,
        '*' => Cell::Item,
        'X' => Cell::Exit,
        'P' => Cell::Start,
        _ => return None,
    })
}

pub fn parse(def: &LevelDef) -> Result<Level, LevelError> {
    let level = || def.name.to_owned();

    let cells = def
        .map
        .iter()
        .enumerate()
        .map(|(row, line)| {
            let chars: Vec<char> = line.chars().collect();
            if chars.len() == COLS as usize {
                chars
                    .into_iter()
                    .enumerate()
                    .map(|(col, ch)| {
                        cell(ch)
                            .map(|c| (col, row, c))
                            .ok_or_else(|| LevelError::UnknownTile {
                                level: level(),
                                ch,
                                col,
                                row,
                            })
                    })
                    .collect::<Result<Vec<_>, _>>()
            } else {
                Err(LevelError::RowWidth {
                    level: level(),
                    row,
                    len: chars.len(),
                })
            }
        })
        .collect::<Result<Vec<_>, _>>()?
        .into_iter()
        .flatten()
        .collect::<Vec<_>>();

    let at = |col: usize, row: usize| Point {
        x: col as i32 * TILE,
        y: row as i32 * TILE,
    };

    let tiles = cells
        .iter()
        .map(|(_, _, c)| match c {
            Cell::Tile(t) => *t,
            Cell::Item | Cell::Lever | Cell::Dynamite | Cell::Exit | Cell::Start => Tile::Empty,
        })
        .collect();
    let spots = |wanted: fn(&Cell) -> bool| -> Vec<Point> {
        cells
            .iter()
            .filter(|(_, _, c)| wanted(c))
            .map(|&(col, row, _)| at(col, row))
            .collect()
    };
    let items = spots(|c| matches!(c, Cell::Item));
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

    Ok(Level {
        name: def.name.to_owned(),
        theme: def.theme,
        culture: def.culture,
        space: def.space,
        air: def.air,
        tiles,
        items,
        levers: spots(|c| matches!(c, Cell::Lever)),
        dynamite: spots(|c| matches!(c, Cell::Dynamite)),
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
    };
    Guardian {
        at: max,
        way: Way::Back,
        ..g
    }
}
