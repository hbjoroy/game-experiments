//! Behaviour tests. Pure functions make these just "build a state, apply events, assert".

use std::collections::hash_map::Entry;
use std::collections::{BTreeSet, HashMap, HashSet, VecDeque};

use proptest::prelude::*;

use crate::devices::{blast_rect, step_cord};
use crate::level::{Culture, Level, LevelDef, Theme, parse};
use crate::levels::LEVELS;
use crate::model::{
    BAR_TICKS, BEAT_TICKS, BELL_AHEAD, BLOW_FROM, BLOW_UNTIL, BUCKET_W, Button, CORD_TICKS,
    CRUMBLE_LIFE, Cavern, Charge, Controls, Cord, DYING_TICKS, Dir, Door, Drift, EXTRA_LIFE_EVERY,
    Effect, Event, FUSE_TICKS, Grid, Guardian, JUMP_ARC, JUMP_HEIGHT, LATCH_TICKS, Latch, Look,
    Motion, PLAYER_H, PLAYER_W, Patrol, Phase, Player, Point, ROWS, Run, START_LIVES, Space, State,
    TILE, Tile, VOLLEY_TICKS,
};
use crate::physics::{
    Ground, Outcome, Rect, guardian_rect, hits_guardian, is_supported, player_rect, settle_depth,
    step_guardian, step_player, touches_hazard, wear_floor,
};
use crate::rules::{enter, exit_rect, init, play, update, update_all};

// ── Helpers ─────────────────────────────────────────────────────────────────

const RIGHT: Controls = Controls {
    drift: Drift::Right,
    jump: Button::Released,
    hop: Button::Released,
};
const LEFT: Controls = Controls {
    drift: Drift::Left,
    jump: Button::Released,
    hop: Button::Released,
};
const IDLE: Controls = Controls {
    drift: Drift::Still,
    jump: Button::Released,
    hop: Button::Released,
};
const JUMP: Controls = Controls {
    drift: Drift::Still,
    jump: Button::Held,
    hop: Button::Released,
};
const JUMP_LEFT: Controls = Controls {
    drift: Drift::Left,
    ..JUMP
};
const HOP: Controls = Controls {
    drift: Drift::Still,
    jump: Button::Released,
    hop: Button::Held,
};
const JUMP_RIGHT: Controls = Controls {
    drift: Drift::Right,
    jump: Button::Held,
    hop: Button::Released,
};

fn test_level(map: [&'static str; 16]) -> Level {
    parse(&LevelDef {
        name: "test",
        theme: Theme::Amber,
        culture: Culture::Norwegian,
        space: Space::Flat,
        air: 10_000,
        map,
        crane: None,
        guardians: &[],
    })
    .unwrap()
}

/// A test cavern: open room, floor at row 15, items and exit tucked in the top corner.
/// Row 14 gets a player start at column 1 unless it already has one.
fn room(rows: [&'static str; 14]) -> Level {
    let map: [&'static str; 16] = std::array::from_fn(|i| match i {
        0 => "#*............................X.",
        14 if !rows[13].contains('P') => {
            Box::leak(format!("#P{}", &rows[13][2..]).into_boxed_str())
        }
        15 => "################################",
        _ => rows[i - 1],
    });
    test_level(map)
}

fn run_player(
    level: &Level,
    player: Player,
    inputs: impl IntoIterator<Item = Controls>,
) -> (Player, Vec<Outcome>) {
    inputs
        .into_iter()
        .fold((player, vec![]), |(p, outcomes), c| {
            let (p, o) = step_player(Ground::still(&level.tiles), p, c);
            (p, outcomes.into_iter().chain([o]).collect())
        })
}

fn playing(state: &State) -> &Run {
    match &state.phase {
        Phase::Playing(run) => run,
        other => panic!("expected Playing, got {other:?}"),
    }
}

fn started() -> State {
    update(init().unwrap(), Event::Confirm).0
}

fn with_cavern(state: State, f: impl FnOnce(Cavern) -> Cavern) -> State {
    match state.phase {
        Phase::Playing(run) => State {
            phase: Phase::Playing(Run {
                cavern: f(run.cavern),
                ..run
            }),
            ..state
        },
        other => panic!("expected Playing, got {other:?}"),
    }
}

fn ticks(n: usize) -> impl Iterator<Item = Event> {
    std::iter::repeat_n(Event::Tick, n)
}

const OPEN: &str = "#..............................#";

// ── Levels ──────────────────────────────────────────────────────────────────

#[test]
fn all_levels_parse_and_start_on_solid_ground() {
    let state = init().unwrap();
    assert_eq!(state.levels.len(), 5);
    state.levels.iter().for_each(|level| {
        assert!(
            is_supported(Ground::still(&level.tiles), level.start.pos),
            "{}: start not on ground",
            level.name
        );
        assert!(
            !touches_hazard(&level.tiles, &level.start),
            "{}: start on hazard",
            level.name
        );
        assert!(
            !hits_guardian(level.space, &level.start, &level.guardians),
            "{}: guardian at start",
            level.name
        );
        assert!(level.items.len() >= 4, "{}: too few items", level.name);
    });
}

#[test]
fn guardians_stay_on_their_routes() {
    init()
        .unwrap()
        .levels
        .iter()
        .flat_map(|l| l.guardians.iter().map(|g| (l.space.width(), g)))
        .for_each(|(width, g)| {
            let r = guardian_rect(g);
            assert!(
                r.x >= 0 && r.y >= 0 && r.x + r.w <= width && r.y + r.h <= 128,
                "{g:?} outside cavern"
            );
        });
}

/// Everything a player can press without knowing about hops.
const CLASSIC_INPUTS: [Controls; 6] = [IDLE, LEFT, RIGHT, JUMP, JUMP_RIGHT, JUMP_LEFT];

/// One tick of movement in a given state of the cavern. `None` is death.
fn advance(tiles: &Grid, p: Player, c: Controls) -> Option<Player> {
    let ground = Ground::still(tiles);
    let (next, outcome) = step_player(ground, p, c);
    let next = settle_depth(ground, next);
    (outcome != Outcome::FatalFall && !touches_hazard(tiles, &next)).then_some(next)
}

/// How many ticks it takes to get to every player state reachable from `sources`, over all input
/// sequences, ignoring guardians and treating crumbling floors as permanent.
fn ticks_to_reach(tiles: &Grid, sources: impl IntoIterator<Item = Player>) -> HashMap<Player, u32> {
    // Tests may use a scoped `mut` for a search like this: clearer than threading the sets.
    let mut seen: HashMap<Player, u32> = sources.into_iter().map(|p| (p, 0)).collect();
    let mut queue: VecDeque<Player> = seen.keys().copied().collect();
    while let Some(p) = queue.pop_front() {
        let ticks = seen[&p] + 1;
        CLASSIC_INPUTS
            .iter()
            .filter_map(|&c| advance(tiles, p, c))
            .for_each(|next| {
                if let Entry::Vacant(slot) = seen.entry(next) {
                    slot.insert(ticks);
                    queue.push_back(next);
                }
            });
    }
    seen
}

/// The cavern with its rubble and ice blown up and its gates open.
fn unlocked(level: &Level) -> Grid {
    level.tiles.clone().map(|t| match t {
        Tile::Rubble | Tile::Ice => Tile::Empty,
        Tile::Gate(_) => Tile::Gate(Door::Open),
        other => other,
    })
}

fn reachable_from(level: &Level, sources: impl IntoIterator<Item = Player>) -> HashSet<Player> {
    ticks_to_reach(&unlocked(level), sources)
        .into_keys()
        .collect()
}

fn reachable(level: &Level) -> HashSet<Player> {
    reachable_from(level, [level.start])
}

fn touches_item(p: &Player, item: Point) -> bool {
    Rect {
        x: item.x,
        y: item.y,
        w: TILE,
        h: TILE,
    }
    .inset(1)
    .overlaps(player_rect(p))
}

/// Every crystal can be reached *and left again*: from some state touching it you can get back to
/// the start. With that, crystals can be collected in any order and the exit reached afterwards.
#[test]
fn every_level_is_completable() {
    let problems: Vec<String> = init()
        .unwrap()
        .levels
        .iter()
        // Horns and cranes need a clock: see `every_crystal_of_brass_foundry_is_there_and_back`.
        .filter(|level| level.crane.is_none())
        .flat_map(|level| {
            let states = reachable(level);
            let items = level.items.iter().filter_map(|&item| {
                let at_item: Vec<Player> = states
                    .iter()
                    .copied()
                    .filter(|p| touches_item(p, item))
                    .collect();
                if at_item.is_empty() {
                    Some(format!("{}: crystal at {item:?} unreachable", level.name))
                } else if !reachable_from(level, at_item)
                    .iter()
                    .any(|p| p.pos == level.start.pos && p.motion == Motion::Grounded)
                {
                    Some(format!(
                        "{}: crystal at {item:?} is a dead end (no way back without dying)",
                        level.name
                    ))
                } else {
                    None
                }
            });
            let exit = exit_rect(level.exit);
            let exit_ok = states.iter().any(|p| {
                exit.overlaps(Rect {
                    x: p.pos.x + 3,
                    y: p.pos.y + 7,
                    w: 2,
                    h: 2,
                })
            });
            items
                .chain((!exit_ok).then(|| format!("{}: exit unreachable", level.name)))
                .collect::<Vec<_>>()
        })
        .collect();
    assert!(problems.is_empty(), "\n{}", problems.join("\n"));
}

// ── Movement ────────────────────────────────────────────────────────────────

/// The completability search ignores guardians, so check them separately: somewhere along its
/// patrol, a walker must leave room overhead to jump over it. Otherwise it can trap the player on its ledge (Belt Junction's
/// drillbot once guarded a top-corner crystal under a two-tile ceiling, so the crystal could be
/// taken but never escaped with).
#[test]
fn walkers_can_be_jumped_over() {
    let headroom = PLAYER_H + JUMP_HEIGHT;
    let problems: Vec<String> = LEVELS
        .iter()
        .map(|def| parse(def).unwrap())
        .flat_map(|level| {
            level
                .guardians
                .iter()
                .filter_map(|g| match g.patrol {
                    Patrol::Horizontal { y, min, max } => {
                        let (w, h) = g.look.size();
                        let floor = y + h;
                        // Clear columns (no wall within jump height above the floor) along the patrol.
                        let clear: Vec<bool> = (min / TILE..=(max + w - 1) / TILE)
                            .map(|col| {
                                ((floor - headroom) / TILE..floor / TILE)
                                    .all(|row| level.tiles.at(col, row) != Tile::Wall)
                            })
                            .collect();
                        // A jump spans about four tiles; three clear in a row leaves room to clear it.
                        let blocked = !clear.windows(3).any(|run| run.iter().all(|&c| c));
                        blocked.then(|| {
                            format!("{}: {:?} patrolling x {min}..{max}", level.name, g.look)
                        })
                    }
                    // Carts: see `an_ore_cart_can_be_jumped_over_standing_or_walking`.
                    Patrol::Vertical { .. } | Patrol::Round { .. } => None,
                })
                .collect::<Vec<_>>()
        })
        .collect();
    assert!(
        problems.is_empty(),
        "no room to jump over:\n{}",
        problems.join("\n")
    );
}

/// The longest time, in ticks, that a guardian leaves room to stand beside the tile at `spot`.
fn left_alone(g: Guardian, spot: Point) -> usize {
    let beside = Rect {
        x: spot.x - PLAYER_W,
        y: spot.y - PLAYER_H + TILE,
        w: TILE + 2 * PLAYER_W,
        h: PLAYER_H,
    };
    // A few rounds, so that the longest quiet stretch is in there whole.
    let clear: Vec<bool> = (0..4_000)
        .scan(g, |g, tick| {
            *g = step_guardian(*g, tick);
            Some(!guardian_rect(g).overlaps(beside))
        })
        .collect();
    clear
        .chunk_by(|a, b| a == b)
        .filter(|stretch| stretch[0])
        .map(<[bool]>::len)
        .max()
        .unwrap_or(0)
}

/// Play-testing Brass Foundry: a rockling that paced to and fro over a crystal could be beaten by the
/// automatic player, but hardly by anyone else. Whatever has to be touched needs a quiet moment.
#[test]
fn guardians_give_you_time_at_everything_you_need() {
    const QUIET: usize = 45;
    let problems: Vec<String> = LEVELS
        .iter()
        .map(|def| parse(def).unwrap())
        .flat_map(|level| {
            let cols = level.space.cols();
            let horns = (0..cols * ROWS)
                .map(move |i| (i % cols, i / cols))
                .filter(|&(col, row)| level.tiles.at(col, row) == Tile::Horn)
                .map(|(col, row)| Point {
                    x: col * TILE,
                    y: (row - 1) * TILE,
                });
            let plunger = level.powder.iter().map(|p| &p.plunger);
            let spots = level
                .items
                .iter()
                .chain(&level.levers)
                .chain(plunger)
                .copied();
            spots
                .chain(horns)
                .flat_map(|spot| level.guardians.iter().map(move |&g| (spot, g)))
                .map(|(spot, g)| (spot, g, left_alone(g, spot)))
                .filter(|&(_, _, quiet)| quiet < QUIET)
                .map(|(spot, g, quiet)| {
                    let name = &level.name;
                    format!("{name}: {:?} leaves {spot:?} for {quiet} ticks", g.look)
                })
                .collect::<Vec<_>>()
        })
        .collect();
    assert!(problems.is_empty(), "{}", problems.join("\n"));
}

#[test]
fn walking_moves_one_pixel_per_tick_and_walls_block() {
    let level = room([
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        OPEN,
        "#P#.............................#"[..32]
            .try_into()
            .unwrap(),
    ]);
    let (p, _) = run_player(&level, level.start, [RIGHT; 3]);
    assert_eq!(p.pos.x, level.start.pos.x, "wall on the right blocks");
    let (p, _) = run_player(&level, level.start, [LEFT; 3]);
    assert_eq!(p.pos.x, level.start.pos.x, "wall on the left blocks");

    let open = room([OPEN; 14]);
    let start = Player {
        pos: Point {
            x: 80,
            y: 120 - PLAYER_H,
        },
        ..open.start
    };
    let (p, _) = run_player(&open, start, [RIGHT; 5]);
    assert_eq!(p.pos.x, 85);
}

fn open_floor_player(level: &Level) -> Player {
    Player {
        pos: Point {
            x: 80,
            y: 120 - PLAYER_H,
        },
        motion: Motion::Grounded,
        ..level.start
    }
}

#[test]
fn jump_is_a_fixed_arc_that_returns_to_the_same_height() {
    let level = room([OPEN; 14]);
    let start = open_floor_player(&level);
    let (_, outcomes) = run_player(&level, start, [JUMP]);
    assert_eq!(outcomes, vec![Outcome::Jumped]);

    let path: Vec<Player> = (0..JUMP_ARC.len())
        .scan(start, |p, i| {
            let (next, _) = step_player(
                Ground::still(&level.tiles),
                *p,
                if i == 0 { JUMP_RIGHT } else { LEFT },
            );
            *p = next;
            Some(next)
        })
        .collect();
    let peak = path.iter().map(|p| p.pos.y).min().unwrap();
    let last = path.last().unwrap();
    assert_eq!(start.pos.y - peak, JUMP_HEIGHT);
    assert_eq!(last.pos.y, start.pos.y);
    assert_eq!(last.motion, Motion::Grounded);
    assert_eq!(
        last.pos.x,
        start.pos.x + JUMP_ARC.len() as i32,
        "no steering mid-air: LEFT was ignored"
    );
}

#[test]
fn jumping_up_through_a_floor_three_tiles_above_lands_on_it() {
    let mut rows = [OPEN; 14];
    rows[11] = "#.........=====................#"; // map row 12: top at y = 96
    let level = room(rows);
    let (p, _) = run_player(
        &level,
        open_floor_player(&level),
        std::iter::once(JUMP).chain([IDLE; 40]),
    );
    assert_eq!((p.pos.y, p.motion), (96 - PLAYER_H, Motion::Grounded));
}

#[test]
fn walls_stop_a_jump() {
    let mut rows = [OPEN; 14];
    rows[11] = "#.........#####................#"; // ceiling right above the player's head
    let level = room(rows);
    let start = open_floor_player(&level);
    let (p, _) = run_player(&level, start, std::iter::once(JUMP).chain([IDLE; 40]));
    assert_eq!((p.pos.y, p.motion), (start.pos.y, Motion::Grounded));
}

/// A player standing on a 1-tile ledge whose top is `rows` tiles above the floor (floor top at y = 120).
fn on_ledge(rows: i32) -> (Level, Player) {
    let ledge_row = 15 - rows;
    let rows_map: [&'static str; 14] = std::array::from_fn(|i| {
        if i as i32 + 1 == ledge_row {
            "#.........==...................#"
        } else {
            OPEN
        }
    });
    let level = room(rows_map);
    let p = Player {
        pos: Point {
            x: 10 * TILE,
            y: ledge_row * TILE - PLAYER_H,
        },
        ..level.start
    };
    (level, p)
}

fn fell_fatally(level: &Level, p: Player, inputs: impl IntoIterator<Item = Controls>) -> bool {
    run_player(level, p, inputs).1.contains(&Outcome::FatalFall)
}

#[test]
fn walking_off_four_tiles_is_safe_five_is_fatal() {
    let (level, p) = on_ledge(4);
    assert!(!fell_fatally(&level, p, [RIGHT; 80]));
    let (level, p) = on_ledge(5);
    assert!(fell_fatally(&level, p, [RIGHT; 80]));
}

#[test]
fn jumping_down_two_tiles_is_safe_three_is_fatal() {
    let jump_off = || std::iter::once(JUMP_RIGHT).chain([IDLE; 80]);
    let (level, p) = on_ledge(2);
    assert!(!fell_fatally(
        &level,
        Player {
            pos: Point {
                x: p.pos.x + 8,
                ..p.pos
            },
            ..p
        },
        jump_off()
    ));
    let (level, p) = on_ledge(3);
    assert!(fell_fatally(
        &level,
        Player {
            pos: Point {
                x: p.pos.x + 8,
                ..p.pos
            },
            ..p
        },
        jump_off()
    ));
}

#[test]
fn jumping_on_the_spot_is_always_safe() {
    let level = room([OPEN; 14]);
    assert!(!fell_fatally(
        &level,
        open_floor_player(&level),
        std::iter::once(JUMP).chain([IDLE; 60])
    ));
}

#[test]
fn conveyors_carry_and_resist() {
    let level = room([
        OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN, OPEN,
    ]);
    let belt: Vec<(i32, i32)> = (5..20).map(|col| (col, 15)).collect();
    let tiles = level
        .tiles
        .map_at(&belt, |_| Tile::Conveyor(crate::model::Dir::Left));
    let level = Level { tiles, ..level };
    let start = open_floor_player(&level);

    let (p, _) = run_player(&level, start, [IDLE; 10]);
    assert_eq!(p.pos.x, start.pos.x - 10, "carried left");
    let (p, _) = run_player(&level, start, [RIGHT; 10]);
    assert_eq!(
        p.pos.x, start.pos.x,
        "walking against the belt holds position"
    );
    let (p, _) = run_player(&level, start, [LEFT; 10]);
    assert_eq!(p.pos.x, start.pos.x - 10, "no speed boost with the belt");
}

#[test]
fn crumbling_floor_gives_way() {
    let mut rows = [OPEN; 14];
    rows[9] = "#.........~....................#";
    let level = room(rows);
    let player = Player {
        pos: Point {
            x: 80,
            y: 80 - PLAYER_H,
        },
        ..level.start
    };
    let tiles = (0..CRUMBLE_LIFE).fold(level.tiles, |tiles, _| wear_floor(tiles, &player));
    assert_eq!(tiles.at(10, 10), Tile::Empty);
    let (p, _) = step_player(Ground::still(&tiles), player, IDLE);
    assert!(matches!(p.motion, Motion::Falling { .. }));
}

#[test]
fn hazards_are_deadly() {
    let level = room([OPEN; 14]);
    let p = Player {
        pos: Point { x: 8, y: 0 },
        ..level.start
    };
    let tiles = level.tiles.map_at(&[(1, 1)], |_| Tile::Hazard);
    assert!(touches_hazard(&tiles, &p));
}

// ── Game flow ───────────────────────────────────────────────────────────────

#[test]
fn confirm_starts_at_the_first_cavern() {
    let (state, effects) = update(init().unwrap(), Event::Confirm);
    let run = playing(&state);
    assert_eq!((run.level, run.lives, run.score), (0, START_LIVES, 0));
    assert_eq!(effects, vec![Effect::CavernEntered { level: 0 }]);
}

#[test]
fn warp_starts_a_practice_game_at_any_cavern_from_the_title_only() {
    let (state, _) = update(init().unwrap(), Event::Warp { level: 2 });
    assert_eq!(playing(&state).level, 2);
    let (state, _) = update(state, Event::Warp { level: 0 });
    assert_eq!(playing(&state).level, 2, "no warping mid-game");
    let (state, _) = update(init().unwrap(), Event::Warp { level: 9 });
    assert_eq!(state.phase, Phase::Title, "unknown cavern is ignored");
}

#[test]
fn airborne_ticks_emit_sound_cues_and_landing_clicks() {
    let (state, effects) = update_all(
        started(),
        [Event::Input(JUMP), Event::Tick, Event::Input(IDLE)]
            .into_iter()
            .chain(ticks(40)),
    );
    let steps = effects
        .iter()
        .filter(|e| matches!(e, Effect::JumpStep { .. }))
        .count();
    assert!(effects.contains(&Effect::Jumped));
    assert!(
        steps >= JUMP_ARC.len() - 2,
        "one cue per airborne tick, got {steps}"
    );
    assert_eq!(effects.iter().filter(|e| **e == Effect::Landed).count(), 1);
    assert!(matches!(state.phase, Phase::Playing(_)));
}

#[test]
fn falling_emits_a_growing_drop() {
    let state = with_cavern(started(), |c| Cavern {
        player: Player {
            pos: Point { x: 40, y: 8 },
            motion: Motion::Falling { from_y: 8 },
            ..c.player
        },
        ..c
    });
    let (_, effects) = update_all(state, ticks(5));
    let drops: Vec<i32> = effects
        .iter()
        .filter_map(|e| match e {
            Effect::FallStep { drop } => Some(*drop),
            _ => None,
        })
        .collect();
    assert!(drops.windows(2).all(|w| w[1] > w[0]), "{drops:?}");
}

#[test]
fn input_is_remembered_between_ticks() {
    let (state, _) = update_all(started(), [Event::Input(RIGHT)].into_iter().chain(ticks(4)));
    let run = playing(&state);
    assert_eq!(run.cavern.player.pos.x, state.levels[0].start.pos.x + 4);
}

#[test]
fn collecting_all_items_opens_the_exit_and_reaching_it_clears_the_cavern() {
    let state = started();
    let exit = state.levels[0].exit;
    // Put the player on an item with only that item left.
    let state = with_cavern(state, |c| {
        let item = c.items[0];
        Cavern {
            items: vec![item],
            player: Player {
                pos: Point {
                    x: item.x,
                    y: item.y - 8,
                },
                ..c.player
            },
            ..c
        }
    });
    let (state, effects) = update(state, Event::Tick);
    assert!(effects.contains(&Effect::ItemCollected { left: 0 }));
    assert!(effects.contains(&Effect::ExitOpened));
    assert_eq!(playing(&state).score, 100);

    let state = with_cavern(state, |c| Cavern {
        player: Player {
            pos: exit,
            motion: Motion::Grounded,
            ..c.player
        },
        ..c
    });
    let (state, effects) = update(state, Event::Tick);
    assert!(effects.contains(&Effect::CavernCleared));
    let Phase::Completing(run) = &state.phase else {
        panic!("expected Completing")
    };
    let air = run.cavern.air;

    // Count the air, then move to cavern 2.
    let (state, effects) = update_all(state, ticks(air as usize / 30 + 2));
    let run = playing(&state);
    assert_eq!(run.level, 1);
    assert_eq!(run.score, 100 + air);
    assert!(effects.contains(&Effect::CavernEntered { level: 1 }));
}

#[test]
fn the_exit_stays_shut_while_items_remain() {
    let state = started();
    let exit = state.levels[0].exit;
    let state = with_cavern(state, |c| Cavern {
        player: Player {
            pos: exit,
            ..c.player
        },
        ..c
    });
    let (state, _) = update(state, Event::Tick);
    assert!(matches!(state.phase, Phase::Playing(_)));
}

#[test]
fn dying_resets_the_cavern_and_costs_a_life() {
    let state = started();
    let fresh = playing(&state).cavern.clone();
    let state = with_cavern(state, |c| Cavern {
        items: c.items[1..].to_vec(),
        air: 1,
        ..c
    });
    let (state, effects) = update(state, Event::Tick);
    assert!(effects.contains(&Effect::Died), "air ran out");

    // DYING_TICKS of the death animation, then one more tick re-enters the cavern.
    let (state, _) = update_all(state, ticks(DYING_TICKS as usize + 1));
    let run = playing(&state);
    assert_eq!(run.lives, START_LIVES - 1);
    assert_eq!(run.cavern.items, fresh.items);
    assert_eq!(run.cavern.air, fresh.air);
}

#[test]
fn losing_the_last_life_ends_the_game() {
    let state = started();
    let state = match state.phase {
        Phase::Playing(run) => State {
            phase: Phase::Playing(Run {
                lives: 1,
                score: 1234,
                ..run
            }),
            ..state
        },
        _ => unreachable!(),
    };
    let state = with_cavern(state, |c| Cavern { air: 1, ..c });
    let (state, effects) = update_all(state, ticks(100));
    assert_eq!(state.phase, Phase::GameOver { score: 1234 });
    assert!(effects.contains(&Effect::GameOver));
    let (state, _) = update(state, Event::Confirm);
    assert_eq!(playing(&state).score, 0, "confirm starts a new game");
}

#[test]
fn extra_life_every_ten_thousand_points() {
    let state = started();
    let state = match state.phase {
        Phase::Playing(run) => State {
            phase: Phase::Playing(Run {
                score: EXTRA_LIFE_EVERY - 50,
                ..run
            }),
            ..state
        },
        _ => unreachable!(),
    };
    let state = with_cavern(state, |c| {
        let item = c.items[0];
        Cavern {
            player: Player {
                pos: Point {
                    x: item.x,
                    y: item.y - 8,
                },
                ..c.player
            },
            ..c
        }
    });
    let (state, effects) = update(state, Event::Tick);
    assert!(effects.contains(&Effect::ExtraLife));
    assert_eq!(playing(&state).lives, START_LIVES + 1);
}

#[test]
fn clearing_the_last_cavern_is_victory_and_confirm_starts_another_lap() {
    let state = started();
    let last = state.levels.len() - 1;
    let state = match state.phase {
        Phase::Playing(run) => {
            let cavern = Cavern {
                air: 0,
                ..enter(&state.levels[last])
            };
            State {
                phase: Phase::Completing(Run {
                    level: last,
                    score: 5000,
                    cavern,
                    ..run
                }),
                ..state
            }
        }
        _ => unreachable!(),
    };
    let (state, effects) = update(state, Event::Tick);
    assert!(effects.contains(&Effect::Victory));
    let (state, _) = update(state, Event::Confirm);
    let run = playing(&state);
    assert_eq!((run.level, run.score), (0, 5000));
}

#[test]
fn guardian_collision_kills() {
    let state = started();
    let state = with_cavern(state, |c| {
        let g = c.guardians[0];
        let r = guardian_rect(&g);
        Cavern {
            player: Player {
                pos: Point {
                    x: r.x,
                    y: r.y + r.h - PLAYER_H,
                },
                ..c.player
            },
            ..c
        }
    });
    let (_, effects) = update(state, Event::Tick);
    assert!(effects.contains(&Effect::Died));
}

// ── Terraces ────────────────────────────────────────────────────────────────

fn furnace() -> Level {
    init().unwrap().levels[2].clone()
}

/// Standing on the surface whose top is map row `row`, with the left edge at column `col`.
fn standing(level: &Level, col: i32, row: i32) -> Player {
    Player {
        pos: Point {
            x: col * TILE,
            y: row * TILE - PLAYER_H,
        },
        facing: Dir::Right,
        motion: Motion::Grounded,
        depth: level.space.depth_of_row(row),
    }
}

/// Hold `first` for a tick, then let go until back on the ground (or `None` if that kills).
fn until_landed(level: &Level, p: Player, first: Controls) -> Option<(Player, Vec<Player>)> {
    let path: Vec<Option<Player>> =
        std::iter::successors(Some(advance(&level.tiles, p, first)), |previous| {
            previous
                .filter(|p| p.motion != Motion::Grounded)
                .map(|p| advance(&level.tiles, p, IDLE))
        })
        .collect();
    let path = path.into_iter().collect::<Option<Vec<_>>>()?;
    path.last().copied().map(|landed| (landed, path))
}

#[test]
fn classic_caverns_have_no_depth_and_no_hop() {
    let state = started();
    let floor = standing(&state.levels[0], 3, 9);
    let state = with_cavern(state, |c| Cavern { player: floor, ..c });
    let on_ledge = playing(&state).cavern.player;
    let (state, effects) = update_all(state, [Event::Input(HOP), Event::Tick]);
    assert_eq!(playing(&state).cavern.player, on_ledge, "hop does nothing");
    assert_eq!(effects, vec![]);
}

#[test]
fn jumping_up_a_terrace_lands_further_in_and_only_moves_in_above_the_edge() {
    let level = furnace();
    let start = standing(&level, 8, 15);
    let (landed, path) = until_landed(&level, start, JUMP).unwrap();
    assert_eq!(landed, standing(&level, 8, 12));
    let edge = 12 * TILE;
    assert!(
        path.iter()
            .all(|p| p.depth == start.depth || p.pos.y + PLAYER_H <= edge),
        "moved into the catwalk instead of over it"
    );
}

#[test]
fn walking_off_an_end_comes_back_out_one_terrace() {
    let level = furnace();
    let p = standing(&level, 5, 3);
    let off = (0..60).try_fold(p, |p, _| advance(&level.tiles, p, RIGHT));
    let p = off.unwrap();
    assert_eq!(p.motion, Motion::Grounded);
    assert_eq!(
        p.depth,
        level.space.depth_of_row((p.pos.y + PLAYER_H) / TILE)
    );
}

#[test]
fn hopping_off_a_catwalk_lands_on_the_terrace_in_front() {
    let level = furnace();
    let (landed, path) = until_landed(&level, standing(&level, 5, 3), HOP).unwrap();
    assert_eq!(landed, standing(&level, 5, 6));
    // Clear of the front edge before dropping past it.
    let start = standing(&level, 5, 3);
    assert!(
        path.iter()
            .filter(|p| p.pos.y > start.pos.y)
            .all(|p| start.depth - p.depth >= TILE)
    );
}

#[test]
fn hopping_down_two_terraces_is_fatal() {
    let level = furnace();
    assert_eq!(until_landed(&level, standing(&level, 2, 3), HOP), None);
}

#[test]
fn there_is_no_hopping_through_rock() {
    let level = furnace();
    let roof = standing(&level, 2, 12);
    assert_eq!(advance(&level.tiles, roof, HOP), Some(roof));
}

#[test]
fn guardians_only_reach_their_own_terrace() {
    let level = furnace();
    let walker = crate::level::walker(Look::Rockling, 11, (8, 9), 1);
    let same = standing(&level, 8, 12);
    assert!(hits_guardian(level.space, &same, &[walker]));
    let in_front = Player { depth: 0, ..same };
    assert!(!hits_guardian(level.space, &in_front, &[walker]));
    assert!(hits_guardian(Space::Flat, &in_front, &[walker]));
}

// ── Levers and gates ────────────────────────────────────────────────────────

fn deep(state: State, f: impl FnOnce(&Level, Cavern) -> Cavern) -> State {
    let level = state.levels[2].clone();
    with_cavern(state, |c| f(&level, c))
}

fn in_furnace() -> State {
    let state = update(init().unwrap(), Event::Warp { level: 2 }).0;
    with_cavern(state, |c| Cavern {
        guardians: vec![],
        ..c
    })
}

fn gates(cavern: &Cavern) -> Vec<Door> {
    cavern
        .tiles
        .iter()
        .filter_map(|t| match t {
            Tile::Gate(door) => Some(door),
            _ => None,
        })
        .collect()
}

#[test]
fn a_lever_opens_the_gates_for_a_while() {
    let state = deep(in_furnace(), |level, c| Cavern {
        player: standing(level, 1, 3),
        ..c
    });
    let (state, effects) = update(state, Event::Tick);
    assert_eq!(effects, vec![Effect::GatesOpened]);
    assert_eq!(gates(&playing(&state).cavern), vec![Door::Open; 4]);

    // Nothing runs out while standing at the lever.
    let (state, effects) = update_all(state, ticks(LATCH_TICKS as usize * 2));
    assert_eq!(effects, vec![]);

    let state = deep(state, |level, c| Cavern {
        player: standing(level, 4, 3),
        ..c
    });
    let (state, effects) = update_all(state, ticks(LATCH_TICKS as usize));
    assert_eq!(gates(&playing(&state).cavern), vec![Door::Shut; 4]);
    assert_eq!(effects.last(), Some(&Effect::GatesShut));
    let counts = effects
        .iter()
        .filter(|e| matches!(e, Effect::LatchTick { .. }))
        .count();
    assert!((8..=16).contains(&counts), "{counts} ticks of the clock");
}

#[test]
fn a_gate_waits_for_whoever_is_in_it() {
    let state = deep(in_furnace(), |level, c| Cavern {
        player: standing(level, 10, 9),
        latch: Latch::Open { ticks_left: 1 },
        tiles: unlocked(level),
        ..c
    });
    let (state, _) = update_all(state, ticks(100));
    assert_eq!(gates(&playing(&state).cavern), vec![Door::Open; 4]);
    let (state, _) = update_all(state, [Event::Input(RIGHT)].into_iter().chain(ticks(9)));
    assert_eq!(gates(&playing(&state).cavern), vec![Door::Shut; 4]);
}

/// Levers and gates never lock anyone in or out, and give at least twice the time it takes.
#[test]
fn every_gate_can_be_made_in_time() {
    init()
        .unwrap()
        .levels
        .iter()
        .filter(|level| !level.levers.is_empty() && level.crane.is_none())
        .for_each(|level| {
            let at = |p: &Player, spot: Point| touches_item(p, spot);
            let shut = ticks_to_reach(&level.tiles, [level.start]);
            let is_gate = |p: &Player| {
                crate::physics::cells_of(player_rect(p))
                    .any(|(c, r)| matches!(level.tiles.at(c, r), Tile::Gate(_)))
            };
            let open = unlocked(level);
            let (outside, inside): (Vec<Point>, Vec<Point>) = level
                .levers
                .iter()
                .partition(|&&lever| shut.keys().any(|p| at(p, lever)));
            assert!(!outside.is_empty(), "{}: no lever in reach", level.name);
            assert!(!inside.is_empty(), "{}: no way out", level.name);
            let states = ticks_to_reach(&open, [level.start]);
            level.levers.iter().for_each(|&lever| {
                let from = states.keys().copied().filter(|p| at(p, lever));
                let run = ticks_to_reach(&open, from);
                let nearest = run
                    .iter()
                    .filter(|(p, _)| is_gate(p))
                    .map(|(_, t)| *t)
                    .min();
                let nearest = nearest.expect("a gate in reach of every lever");
                assert!(
                    nearest * 2 <= LATCH_TICKS,
                    "{}: {nearest} ticks from {lever:?} to a gate",
                    level.name
                );
            });
        });
}

// ── Dynamite ────────────────────────────────────────────────────────────────

fn rubble(tiles: &Grid) -> usize {
    tiles.iter().filter(|t| *t == Tile::Rubble).count()
}

/// Next to the rubble with a stick of dynamite in hand.
fn at_the_rubble() -> State {
    deep(in_furnace(), |level, c| Cavern {
        player: standing(level, 6, 15),
        charges: vec![Charge::Carried],
        ..c
    })
}

#[test]
fn walking_over_dynamite_picks_it_up() {
    let state = deep(in_furnace(), |level, c| {
        let Point { x, y } = level.dynamite[0];
        let player = standing(level, x / TILE, y / TILE + 1);
        Cavern { player, ..c }
    });
    let (state, effects) = update(state, Event::Tick);
    assert_eq!(effects, vec![Effect::ChargeTaken]);
    assert_eq!(playing(&state).cavern.charges, vec![Charge::Carried]);
}

#[test]
fn pushing_against_rubble_lights_the_charge_and_running_away_survives_it() {
    let (state, effects) = update_all(at_the_rubble(), [Event::Input(LEFT), Event::Tick]);
    assert_eq!(effects, vec![Effect::FuseLit]);
    let before = rubble(&playing(&state).cavern.tiles);
    assert!(before > 0);

    let run = [Event::Input(RIGHT)]
        .into_iter()
        .chain(ticks(60))
        .chain([Event::Input(IDLE)])
        .chain(ticks(FUSE_TICKS as usize - 59));
    let (state, effects) = update_all(state, run);
    assert!(effects.iter().any(|e| matches!(e, Effect::Blast { .. })));
    let cavern = &playing(&state).cavern;
    assert_eq!(rubble(&cavern.tiles), 0);
    assert_eq!(cavern.charges, vec![]);
}

#[test]
fn staying_with_a_lit_charge_is_deadly() {
    let events = [Event::Input(LEFT), Event::Tick, Event::Input(IDLE)]
        .into_iter()
        .chain(ticks(FUSE_TICKS as usize + 1));
    let (state, effects) = update_all(at_the_rubble(), events);
    assert!(effects.contains(&Effect::Died));
    assert!(matches!(state.phase, Phase::Dying { .. }));
}

#[test]
fn a_blast_takes_guardians_with_it_and_spares_the_catwalk_above() {
    let level = furnace();
    let bot = crate::level::walker(Look::Drillbot, 14, (7, 7), 1);
    let state = with_cavern(at_the_rubble(), |c| Cavern {
        charges: vec![Charge::Lit {
            at: Point { x: 48, y: 112 },
            fuse: 0,
        }],
        guardians: vec![bot],
        player: standing(&level, 6, 12),
        ..c
    });
    let (state, _) = update(state, Event::Tick);
    assert_eq!(playing(&state).cavern.guardians, vec![]);
    assert!(!blast_rect(Point { x: 48, y: 112 }).overlaps(player_rect(&standing(&level, 6, 12))));
}

/// Dynamite can be fetched with the rubble in place, and rubble can be reached.
#[test]
fn every_rubble_wall_can_be_blasted() {
    init()
        .unwrap()
        .levels
        .iter()
        .filter(|level| rubble(&level.tiles) > 0)
        .for_each(|level| {
            let states = ticks_to_reach(&level.tiles, [level.start]);
            assert!(!level.dynamite.is_empty(), "{}: no dynamite", level.name);
            level.dynamite.iter().for_each(|&spot| {
                assert!(
                    states.keys().any(|p| touches_item(p, spot)),
                    "{}: dynamite at {spot:?} out of reach",
                    level.name
                );
            });
            assert!(
                states.keys().any(|p| {
                    let next = Rect {
                        x: p.pos.x - 1,
                        w: PLAYER_W + 2,
                        ..player_rect(p)
                    };
                    p.motion == Motion::Grounded
                        && crate::physics::cells_of(next)
                            .any(|(c, r)| level.tiles.at(c, r) == Tile::Rubble)
                }),
                "{}: rubble out of reach",
                level.name
            );
        });
}

// ── Properties ──────────────────────────────────────────────────────────────

fn any_controls() -> impl Strategy<Value = Controls> {
    (
        prop_oneof![Just(Drift::Left), Just(Drift::Still), Just(Drift::Right)],
        prop_oneof![Just(Button::Released), Just(Button::Held)],
        prop_oneof![Just(Button::Released), Just(Button::Held)],
    )
        .prop_map(|(drift, jump, hop)| Controls { drift, jump, hop })
}

proptest! {
    #[test]
    fn player_never_enters_a_wall(level in 0..LEVELS.len(), inputs in prop::collection::vec(any_controls(), 0..400)) {
        let state = init().unwrap();
        let level = &state.levels[level];
        let walls = |p: &Player| {
            let r = player_rect(p);
            (r.y / TILE..=(r.y + r.h - 1) / TILE).any(|row| (r.x / TILE..=(r.x + r.w - 1) / TILE)
                .any(|col| level.tiles.at(col, row).is_solid()))
        };
        inputs.into_iter().try_fold(level.start, |p, c| {
            let (next, _) = step_player(Ground::still(&level.tiles), p, c);
            prop_assert!(!walls(&next), "inside a wall at {:?}", next.pos);
            prop_assert!(next.pos.x >= 0 && next.pos.x < level.space.width());
            Ok(next)
        })?;
    }

    #[test]
    fn deterministic(inputs in prop::collection::vec(any_controls(), 0..300)) {
        let events: Vec<Event> = std::iter::once(Event::Confirm)
            .chain(inputs.into_iter().flat_map(|c| [Event::Input(c), Event::Tick]))
            .collect();
        prop_assert_eq!(update_all(init().unwrap(), events.clone()), update_all(init().unwrap(), events));
    }

    #[test]
    fn guardians_patrol_within_bounds(look in prop_oneof![Just(Look::Rockling), Just(Look::Drillbot)], a in 1..20_i32, len in 1..10_i32, period in 1..4_u8, n in 0..500_u32) {
        let g = crate::level::walker(look, 10, (a, a + len), period);
        let g = (1..=n).fold(g, step_guardian);
        prop_assert!((a * TILE..=(a + len) * TILE).contains(&g.at));
    }
}

/// Debug aid: `cargo test -p air_pocket_core reach_map -- --ignored --nocapture`
#[test]
#[ignore = "debug output only"]
fn reach_map() {
    init().unwrap().levels.iter().for_each(|level| {
        let states = reachable(level);
        println!("{}", level.name);
        (0..16).for_each(|row| {
            let line: String = (0..level.space.cols())
                .map(|col| {
                    let cell = Rect {
                        x: col * TILE,
                        y: row * TILE,
                        w: TILE,
                        h: TILE,
                    };
                    let t = level.tiles.at(col, row);
                    if states.iter().any(|p| player_rect(p).overlaps(cell)) {
                        'o'
                    } else {
                        match t {
                            Tile::Empty => '.',
                            Tile::Floor => '=',
                            Tile::Wall => '#',
                            Tile::Crumble { .. } => '~',
                            Tile::Conveyor(_) => '>',
                            Tile::Hazard => '^',
                            Tile::Rubble => '%',
                            Tile::Ice => 'c',
                            Tile::Gate(_) => '|',
                            Tile::Horn => 'U',
                            Tile::Molten => 'w',
                        }
                    }
                })
                .collect();
            println!("{line}");
        });
    });
}

// ── A whole cavern, played ──────────────────────────────────────────────────

/// What a step on the way through a cavern has to achieve.
type Goal<'a> = (&'a str, &'a dyn Fn(&Phase, &Cavern) -> bool);

fn cavern_of(phase: &Phase) -> Option<&Cavern> {
    match phase {
        Phase::Playing(run) | Phase::Completing(run) => Some(&run.cavern),
        Phase::Title | Phase::Dying { .. } | Phase::Victory(_) | Phase::GameOver { .. } => None,
    }
}

/// Hold `first` for a few ticks; if that leaves the ground, wait for the landing.
fn act(levels: &[Level], run: &Run, first: Controls) -> Option<(Phase, Vec<Controls>)> {
    const HOLD: usize = 8;
    let held = (0..HOLD).try_fold((Phase::Playing(run.clone()), vec![]), |(phase, log), _| {
        let Phase::Playing(run) = phase else {
            return Some((phase, log));
        };
        let airborne = run.cavern.player.motion != Motion::Grounded;
        let controls = if airborne || (first.drift == Drift::Still && !log.is_empty()) {
            IDLE
        } else {
            first
        };
        let (phase, _) = play(levels, run, controls);
        cavern_of(&phase)?;
        Some((phase, log.into_iter().chain([controls]).collect()))
    })?;
    std::iter::successors(Some(Some(held)), |last| {
        let (phase, log) = last.clone()?;
        match phase {
            Phase::Playing(run) if run.cavern.player.motion != Motion::Grounded => {
                let (phase, _) = play(levels, run, IDLE);
                let log = log.into_iter().chain([IDLE]).collect();
                Some(cavern_of(&phase).is_some().then_some((phase, log)))
            }
            _ => None,
        }
    })
    .last()
    .flatten()
}

/// A quick way from `run` to a goal under the full rules: guardians, gates, fuse and air.
fn solve(levels: &[Level], run: &Run, (name, reached): Goal) -> (Phase, Vec<Controls>) {
    struct Node {
        run: Run,
        parent: usize,
        /// The inputs that led here from the parent.
        log: Vec<Controls>,
    }
    let key = |run: &Run| {
        let c = &run.cavern;
        let Point { x, y } = c.player.pos;
        let open = matches!(c.latch, Latch::Open { .. });
        (x / 4, y, c.tick / 16, open, c.items.len(), c.charges.len())
    };
    let mut seen = HashSet::from([key(run)]);
    let mut nodes = vec![Node {
        run: run.clone(),
        parent: 0,
        log: vec![],
    }];
    let mut queue = BTreeSet::from([(run.cavern.tick, 0_usize)]);
    while let Some((_, at)) = queue.pop_first() {
        for first in ALL_INPUTS {
            let Some((phase, log)) = act(levels, &nodes[at].run, first) else {
                continue;
            };
            if cavern_of(&phase).is_some_and(|c| reached(&phase, c)) {
                let back = std::iter::successors(Some(at), |&i| (i != 0).then(|| nodes[i].parent));
                let legs: Vec<&Vec<Controls>> = back.map(|i| &nodes[i].log).collect();
                let log = legs
                    .into_iter()
                    .rev()
                    .flatten()
                    .copied()
                    .chain(log)
                    .collect();
                return (phase, log);
            }
            if let Phase::Playing(run) = phase
                && seen.insert(key(&run))
            {
                queue.insert((run.cavern.tick, nodes.len()));
                nodes.push(Node {
                    run,
                    parent: at,
                    log,
                });
            }
        }
    }
    panic!(
        "no way to: {name} from {:?} with {:?} left",
        run.cavern.player, run.cavern.items
    );
}

const ALL_INPUTS: [Controls; 7] = [LEFT, RIGHT, IDLE, JUMP, JUMP_RIGHT, JUMP_LEFT, HOP];

/// A new game standing at the start of a cavern.
fn fresh(levels: &[Level], level: usize) -> Run {
    Run {
        level,
        score: 0,
        lives: START_LIVES,
        cavern: enter(&levels[level]),
    }
}

/// Play through all goals in one life, with a third of the air left. The inputs also drive the demo
/// recording: `cargo test -p air_pocket_core played -- --nocapture` prints them.
fn play_through(level: usize, goals: &[Goal]) {
    let levels = init().unwrap().levels;
    let (phase, log) = goals.iter().fold(
        (Phase::Playing(fresh(&levels, level)), vec![]),
        |(phase, log), goal| match phase {
            Phase::Playing(run) => {
                let (phase, more) = solve(&levels, &run, *goal);
                (phase, log.into_iter().chain(more).collect::<Vec<_>>())
            }
            other => (other, log),
        },
    );
    let left = cavern_of(&phase).unwrap().air;
    let air = levels[level].air;
    let code = |c: &Controls| match (c.drift, c.jump, c.hop) {
        (_, _, Button::Held) => 'v',
        (Drift::Left, Button::Released, _) => '<',
        (Drift::Right, Button::Released, _) => '>',
        (Drift::Still, Button::Released, _) => '.',
        (Drift::Left, Button::Held, _) => '\\',
        (Drift::Right, Button::Held, _) => '/',
        (Drift::Still, Button::Held, _) => '^',
    };
    let name = &levels[level].name;
    println!(
        "{name}: {left} of {air} air left; solution {}",
        log.iter().map(code).collect::<String>()
    );
    assert!(left * 3 > air, "{name}: only {left} of {air} air left");
}

const THE_LIFT: Goal = ("the lift", &|phase, _| {
    matches!(phase, Phase::Completing(_))
});

#[test]
fn furnace_deep_can_be_played_to_the_end() {
    play_through(
        2,
        &[
            ("take the dynamite", &|_, c| c.charges == [Charge::Carried]),
            ("light it", &|_, c| {
                matches!(c.charges[..], [Charge::Lit { .. }])
            }),
            ("blast the rubble", &|_, c| c.charges.is_empty()),
            ("a crystal", &|_, c| c.items.len() == 5),
            ("a second", &|_, c| c.items.len() == 4),
            ("a third", &|_, c| c.items.len() == 3),
            ("a fourth", &|_, c| c.items.len() == 2),
            ("all but the last", &|_, c| c.items.len() == 1),
            THE_LIFT,
        ],
    );
}

#[test]
fn brass_foundry_can_be_played_to_the_end() {
    play_through(
        3,
        &[
            ("a crystal", &|_, c| c.items.len() == 5),
            ("a second", &|_, c| c.items.len() == 4),
            ("a third", &|_, c| c.items.len() == 3),
            ("a fourth", &|_, c| c.items.len() == 2),
            ("a fifth", &|_, c| c.items.len() == 1),
            ("the last", &|_, c| c.items.is_empty()),
            THE_LIFT,
        ],
    );
}

// ── Horns, crane and brass ──────────────────────────────────────────────────

fn foundry() -> Level {
    init().unwrap().levels[3].clone()
}

/// In Brass Foundry without guardians, at `tick`, standing where `at` says.
fn in_foundry(tick: u32, at: impl FnOnce(&Level) -> Player) -> State {
    let state = update(init().unwrap(), Event::Warp { level: 3 }).0;
    let player = at(&state.levels[3]);
    with_cavern(state, |c| Cavern {
        guardians: vec![],
        player,
        tick,
        ..c
    })
}

fn horn_columns(level: &Level, row: i32) -> Vec<i32> {
    (0..32)
        .filter(|&col| level.tiles.at(col, row) == Tile::Horn)
        .collect()
}

#[test]
fn a_blowing_horn_throws_you_two_terraces_up() {
    let on_the_horn = |level: &Level| standing(level, horn_columns(level, 15)[0], 15);
    let start = in_foundry(BLOW_FROM - 2, on_the_horn);
    let (state, effects) = update(start, Event::Tick);
    assert_eq!(effects, vec![], "not before it blows");
    let (state, effects) = update(state, Event::Tick);
    assert_eq!(effects, vec![Effect::Blown, Effect::HornsBlew]);
    let (state, effects) = update_all(state, ticks(45));
    assert_eq!(effects, vec![Effect::Landed]);
    let level = foundry();
    let landed = standing(&level, horn_columns(&level, 15)[0], 9);
    assert_eq!(playing(&state).cavern.player, landed);
}

#[test]
fn a_silent_horn_is_only_a_floor() {
    let state = in_foundry(BLOW_UNTIL, |l| standing(l, horn_columns(l, 15)[0], 15));
    let before = playing(&state).cavern.player;
    let (state, effects) = update_all(state, ticks((BAR_TICKS - BLOW_UNTIL) as usize));
    assert_eq!(effects, vec![]);
    assert_eq!(playing(&state).cavern.player, before);
}

#[test]
fn holding_a_direction_steers_the_throw() {
    let state = in_foundry(BLOW_FROM - 1, |l| standing(l, horn_columns(l, 15)[0], 15));
    let before = playing(&state).cavern.player.pos.x;
    let (state, _) = update_all(state, [Event::Input(RIGHT), Event::Tick]);
    let (state, _) = update_all(state, [Event::Input(LEFT)].into_iter().chain(ticks(9)));
    assert_eq!(playing(&state).cavern.player.pos.x, before + 10);
}

#[test]
fn the_crane_crosses_once_a_bar_and_never_jerks() {
    let crane = foundry().crane.unwrap();
    assert_eq!(crane.x_at(0), crane.min);
    assert_eq!(crane.x_at(BAR_TICKS), crane.max);
    assert_eq!(crane.x_at(2 * BAR_TICKS), crane.min);
    (1..=2 * BAR_TICKS).for_each(|t| {
        let bucket = crane.bucket(t);
        assert_eq!(bucket.x - bucket.dx, crane.x_at(t - 1));
        assert!(bucket.dx.abs() <= 2, "{} px at tick {t}", bucket.dx);
    });
}

#[test]
fn the_crane_takes_you_across_the_brass() {
    let crane = foundry().crane.unwrap();
    let state = in_foundry(0, |l| Player {
        pos: Point {
            x: crane.min + 8,
            y: crane.y - PLAYER_H,
        },
        ..standing(l, 11, 12)
    });
    let (state, effects) = update_all(state, ticks(BAR_TICKS as usize));
    assert!(!effects.contains(&Effect::Died), "{effects:?}");
    let player = playing(&state).cavern.player;
    assert_eq!(player.pos.x, crane.max + 8);
    assert_eq!(player.depth, foundry().space.depth_of_row(12));
    // From there it is a walk onto the catwalk on the other side.
    let (state, effects) = update_all(state, [Event::Input(RIGHT)].into_iter().chain(ticks(16)));
    assert_eq!(effects, vec![]);
    assert!(playing(&state).cavern.player.pos.x > crane.max + BUCKET_W - PLAYER_W);
}

#[test]
fn a_catwalk_beside_the_crane_holds_on_to_you() {
    let crane = foundry().crane.unwrap();
    // One foot on the catwalk, one in the bucket.
    let state = in_foundry(0, |l| Player {
        pos: Point {
            x: crane.min - 5,
            y: crane.y - PLAYER_H,
        },
        ..standing(l, 10, 12)
    });
    let (state, _) = update_all(state, ticks(60));
    let player = playing(&state).cavern.player;
    assert_eq!(
        (player.pos.x, player.motion),
        (crane.min - 5, Motion::Grounded)
    );
}

#[test]
fn molten_brass_is_deadly_however_far_in() {
    let state = in_foundry(BAR_TICKS, |l| Player {
        pos: Point { x: 112, y: 90 },
        motion: Motion::Falling { from_y: 90 },
        ..standing(l, 14, 3)
    });
    let (_, effects) = update_all(state, ticks(40));
    assert!(effects.contains(&Effect::Died));
}

/// Each crystal can be taken and brought back to the start, so they can be collected in any order.
#[test]
fn every_crystal_of_brass_foundry_is_there_and_back() {
    let levels = init().unwrap().levels;
    let start = levels[3].start.pos;
    levels[3].items.iter().for_each(|&item| {
        let name = format!("crystal at {item:?}");
        let taken = |_: &Phase, c: &Cavern| !c.items.contains(&item);
        let (phase, there) = solve(&levels, &fresh(&levels, 3), (&name, &taken));
        let Phase::Playing(run) = phase else {
            panic!("{name}: not playing any more")
        };
        let home = |_: &Phase, c: &Cavern| {
            c.player.motion == Motion::Grounded
                && c.player.pos.y == start.y
                && (c.player.pos.x - start.x).abs() < TILE
        };
        let (_, back) = solve(&levels, &run, (&format!("home from {name}"), &home));
        println!("{name}: {} ticks there, {} back", there.len(), back.len());
    });
}

/// The gate can be made from the lever wherever in the bar you let go of it, but only by horn.
#[test]
fn the_foundry_gate_is_made_by_horn_and_in_no_other_way() {
    let levels = init().unwrap().levels;
    let level = Level {
        guardians: vec![],
        ..levels[3].clone()
    };
    let below = *level.levers.iter().max_by_key(|l| l.y).unwrap();
    let start = standing(&level, below.x / TILE, below.y / TILE + 1);
    let gate = |_: &Phase, c: &Cavern| {
        crate::physics::cells_of(player_rect(&c.player))
            .any(|(col, row)| matches!(c.tiles.at(col, row), Tile::Gate(_)))
    };
    let slowest = (0..BAR_TICKS)
        .step_by(9)
        .map(|tick| {
            let run = fresh(&levels, 3);
            let run = Run {
                cavern: Cavern {
                    player: start,
                    tick,
                    ..run.cavern
                },
                ..run
            };
            solve(&levels, &run, ("the gate", &gate)).1.len() as u32
        })
        .max()
        .unwrap();
    println!("the gate takes at most {slowest} of {LATCH_TICKS} ticks");
    assert!(slowest * 10 <= LATCH_TICKS * 9);

    let silent = ticks_to_reach(&unlocked(&level), [start]);
    let on_foot = silent
        .iter()
        .filter(|(p, _)| p.pos.y < 3 * TILE && p.pos.x > 22 * TILE)
        .map(|(_, t)| *t)
        .min();
    assert!(
        on_foot.is_none_or(|t| t > LATCH_TICKS),
        "{on_foot:?} on foot"
    );
}

// ── Round the tower ─────────────────────────────────────────────────────────

const SHAFT: usize = 4;

/// The tower with nobody else in it, and the player somewhere on it.
fn in_shaft(at: impl FnOnce(&Level) -> Player) -> State {
    let state = update(init().unwrap(), Event::Warp { level: SHAFT }).0;
    let player = at(&state.levels[SHAFT]);
    with_cavern(state, |c| Cavern {
        guardians: vec![],
        player,
        ..c
    })
}

/// The plunger pushed, and the player on their way at once with `drift`.
fn after_the_plunger(drift: Controls, n: usize) -> (State, Vec<Effect>) {
    let state = in_shaft(|l| {
        let Point { x, y } = l.powder.as_ref().unwrap().plunger;
        standing(l, x / TILE, y / TILE + 1)
    });
    update_all(state, std::iter::once(Event::Input(drift)).chain(ticks(n)))
}

fn frozen(tiles: &Grid) -> usize {
    tiles.iter().filter(|t| *t == Tile::Ice).count()
}

#[test]
fn malachite_shaft_can_be_played_to_the_end_with_the_barrels_first() {
    play_through(
        SHAFT,
        &[
            ("push the plunger", &|_, c| c.cord != Cord::Whole),
            ("a crystal", &|_, c| c.items.len() == 9),
            ("a second", &|_, c| c.items.len() == 8),
            ("a third", &|_, c| c.items.len() == 7),
            ("a fourth", &|_, c| c.items.len() == 6),
            ("half of them", &|_, c| c.items.len() == 5),
            ("a sixth", &|_, c| c.items.len() == 4),
            ("a seventh", &|_, c| c.items.len() == 3),
            ("an eighth", &|_, c| c.items.len() == 2),
            ("all but the last", &|_, c| c.items.len() == 1),
            THE_LIFT,
        ],
    );
}

#[test]
fn malachite_shaft_can_be_played_to_the_end_with_the_barrels_last() {
    let whole = |c: &Cavern, left: usize| c.cord == Cord::Whole && c.items.len() == left;
    play_through(
        SHAFT,
        &[
            ("a loose crystal", &|_, c| whole(c, 9)),
            ("a second", &|_, c| whole(c, 8)),
            ("a third", &|_, c| whole(c, 7)),
            ("a fourth", &|_, c| whole(c, 6)),
            ("the last loose one", &|_, c| whole(c, 5)),
            ("push the plunger", &|_, c| c.cord != Cord::Whole),
            ("a frozen crystal", &|_, c| c.items.len() == 4),
            ("a second", &|_, c| c.items.len() == 3),
            ("a third", &|_, c| c.items.len() == 2),
            ("a fourth", &|_, c| c.items.len() == 1),
            THE_LIFT,
        ],
    );
}

/// Planks that have crumbled away do not cut off a crystal or the lift.
#[test]
fn the_tower_does_not_need_its_crumbling_planks() {
    let level = init().unwrap().levels[SHAFT].clone();
    let tiles = unlocked(&level).map(|t| match t {
        Tile::Crumble { .. } => Tile::Empty,
        other => other,
    });
    let states = ticks_to_reach(&tiles, [level.start]);
    level.items.iter().for_each(|&item| {
        assert!(
            states.keys().any(|p| touches_item(p, item)),
            "crystal at {item:?}"
        );
    });
    let exit = exit_rect(level.exit);
    assert!(states.keys().any(|p| exit.overlaps(player_rect(p))));
}

#[test]
fn walking_on_leads_round_the_tower_and_back() {
    let start = in_shaft(|l| l.start);
    let lap = ticks(512);
    let (state, effects) = update_all(start.clone(), [Event::Input(LEFT)].into_iter().chain(lap));
    // Past the plunger, too, but nothing else happens on the way.
    assert!(
        effects
            .iter()
            .all(|e| matches!(e, Effect::CordLit | Effect::CordTick { .. }))
    );
    let (before, after) = (playing(&start).cavern.player, playing(&state).cavern.player);
    assert_eq!(after.pos, before.pos);
}

/// Where the right edge of the map meets the left, things still touch.
#[test]
fn the_seam_of_a_round_cavern_does_not_show() {
    let space = Space::Round { rise: 3, step: 4 };
    let at = |x| Rect {
        x,
        y: 0,
        w: 8,
        h: 8,
    };
    assert!(crate::physics::meet(space, at(508), at(0)));
    assert!(crate::physics::meet(space, at(0), at(508)));
    assert!(!crate::physics::meet(space, at(504), at(0)));
    assert!(!crate::physics::meet(Space::Flat, at(508), at(0)));

    let bot = |x| Guardian {
        at: x,
        ..crate::level::walker(Look::Rockling, 14, (0, 1), 1)
    };
    let player = Player {
        pos: Point { x: 508, y: 104 },
        ..init().unwrap().levels[SHAFT].start
    };
    assert!(hits_guardian(space, &player, &[bot(1)]));
    assert!(!hits_guardian(space, &player, &[bot(8)]));
}

#[test]
fn the_barrels_go_off_in_order_on_the_beat_and_free_every_frozen_crystal() {
    let (state, effects) = after_the_plunger(IDLE, 900);
    let kegs = state.levels[SHAFT].powder.as_ref().unwrap().kegs.clone();
    let blasts: Vec<Point> = effects
        .iter()
        .filter_map(|e| match e {
            Effect::Blast { at } => Some(*at),
            _ => None,
        })
        .collect();
    assert_eq!(blasts, kegs);
    assert_eq!(effects.iter().filter(|e| **e == Effect::CordLit).count(), 1);
    let cavern = &playing(&state).cavern;
    assert_eq!(cavern.cord, Cord::Burnt);
    assert_eq!(frozen(&cavern.tiles), 0);
    assert_eq!(cavern.items.len(), 10, "nothing is lost");
}

/// Every barrel is there for a reason: it frees a crystal that no other barrel frees.
/// "Three, two, one", and then the bang.
#[test]
fn every_barrel_is_counted_in_on_the_beat() {
    let state = in_shaft(|l| l.start);
    let Level { powder, space, .. } = &state.levels[SHAFT];
    let powder = powder.as_ref().unwrap();
    let player = playing(&state).cavern.player;
    (0..VOLLEY_TICKS).for_each(|lit| {
        let first = (lit + CORD_TICKS).next_multiple_of(VOLLEY_TICKS);
        let cord = Cord::Burning { lit, first };
        let end = first + powder.kegs.len() as u32 * VOLLEY_TICKS;
        let heard: Vec<Option<u32>> = (lit + 1..=end - VOLLEY_TICKS)
            .filter(|tick| tick.is_multiple_of(BEAT_TICKS))
            .map(|tick| step_cord(cord, tick, *space, Some(powder), &player).1)
            .filter_map(|effect| match effect {
                Some(Effect::CordTick { beats }) => Some(Some(beats)),
                Some(Effect::Blast { .. }) => Some(None),
                _ => None,
            })
            .collect();
        let expected: Vec<Option<u32>> = powder
            .kegs
            .iter()
            .flat_map(|_| [Some(3), Some(2), Some(1), None])
            .collect();
        assert_eq!(heard, expected, "lit at tick {lit}");
    });
}

#[test]
fn each_barrel_frees_a_crystal() {
    let (_, counts) = (0..600).fold(
        (after_the_plunger(IDLE, 0).0, vec![]),
        |(state, counts), _| {
            let (state, effects) = update(state, Event::Tick);
            let left = frozen(&playing(&state).cavern.tiles);
            let blast = effects.iter().any(|e| matches!(e, Effect::Blast { .. }));
            let counts: Vec<usize> = counts.into_iter().chain(blast.then_some(left)).collect();
            (state, counts)
        },
    );
    assert_eq!(counts, vec![4, 3, 2, 1, 0]);
}

/// Where the plunger is, no barrel reaches, and the first one leaves time to look up.
#[test]
fn the_plunger_is_a_safe_place() {
    let first = |tick: u32| {
        let state = with_cavern(after_the_plunger(IDLE, 0).0, |c| Cavern { tick, ..c });
        let (_, effects) = (0..400).fold((state, vec![]), |(state, all), _| {
            let (state, effects) = update(state, Event::Tick);
            assert!(!effects.contains(&Effect::Died));
            (state, [all, vec![effects]].concat())
        });
        let when = effects
            .iter()
            .position(|fx| fx.iter().any(|e| matches!(e, Effect::Blast { .. })));
        when.unwrap() as u32
    };
    (0..VOLLEY_TICKS).for_each(|tick| {
        let wait = first(tick);
        assert!(
            (CORD_TICKS..CORD_TICKS + VOLLEY_TICKS).contains(&wait),
            "{wait}"
        );
    });
}

#[test]
fn standing_by_a_barrel_is_deadly() {
    let state = in_shaft(|l| {
        let Point { x, y } = l.powder.as_ref().unwrap().kegs[0];
        standing(l, x / TILE - 1, y / TILE + 1)
    });
    let state = with_cavern(state, |c| Cavern {
        cord: Cord::Burning { lit: 0, first: 96 },
        ..c
    });
    let (_, effects) = update_all(state, ticks(97));
    assert!(effects.contains(&Effect::Died));
}

/// A jump over an oncoming cart works from standing, and is easier while walking towards it.
#[test]
fn an_ore_cart_can_be_jumped_over_standing_or_walking() {
    let survives = |drift: Controls, gap: i32| {
        // Between two catwalks: elsewhere a jump leads up and out of the way.
        let state = in_shaft(|l| standing(l, 42, 15));
        let x = playing(&state).cavern.player.pos.x;
        let state = with_cavern(state, |c| Cavern {
            guardians: vec![Guardian {
                at: x + 8 + gap,
                ..crate::level::cart(0)
            }],
            ..c
        });
        let jump = Controls {
            jump: Button::Held,
            ..drift
        };
        let events = [Event::Input(jump), Event::Tick, Event::Input(IDLE)];
        let (_, effects) = update_all(state, events.into_iter().chain(ticks(60)));
        !effects.contains(&Effect::Died)
    };
    let window = |drift| (0..60).filter(|&gap| survives(drift, gap)).count();
    let (standing, walking) = (window(IDLE), window(RIGHT));
    println!("moments to jump: {standing} standing, {walking} walking towards it");
    assert!(standing >= 6 && walking > standing);
}

#[test]
fn an_ore_cart_rings_once_a_round_before_it_arrives() {
    let state = in_shaft(|l| l.start);
    let x = playing(&state).cavern.player.pos.x;
    let state = with_cavern(state, |c| Cavern {
        guardians: vec![Guardian {
            at: x + BELL_AHEAD + 10,
            ..crate::level::cart(0)
        }],
        ..c
    });
    let (state, effects) = update_all(state, ticks(9));
    assert!(!effects.contains(&Effect::CartRang));
    let (_, effects) = update_all(state, ticks(100));
    assert_eq!(
        effects.iter().filter(|e| **e == Effect::CartRang).count(),
        1
    );
}
