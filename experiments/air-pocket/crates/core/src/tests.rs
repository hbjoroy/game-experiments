//! Behaviour tests. Pure functions make these just "build a state, apply events, assert".

use std::collections::HashSet;

use proptest::prelude::*;

use crate::level::{Level, LevelDef, Theme, parse};
use crate::levels::LEVELS;
use crate::model::{
    Button, CRUMBLE_LIFE, Cavern, Controls, DYING_TICKS, Drift, EXTRA_LIFE_EVERY, Effect, Event,
    JUMP_ARC, JUMP_HEIGHT, Look, Motion, PLAYER_H, PLAYER_W, Patrol, Phase, Player, Point, Run,
    START_LIVES, State, TILE, Tile,
};
use crate::physics::{
    Outcome, Rect, guardian_rect, hits_guardian, is_supported, player_rect, step_guardian,
    step_player, tile_at, touches_hazard, wear_floor,
};
use crate::rules::{enter, exit_rect, init, update, update_all};

// ── Helpers ─────────────────────────────────────────────────────────────────

const RIGHT: Controls = Controls {
    drift: Drift::Right,
    jump: Button::Released,
};
const LEFT: Controls = Controls {
    drift: Drift::Left,
    jump: Button::Released,
};
const IDLE: Controls = Controls {
    drift: Drift::Still,
    jump: Button::Released,
};
const JUMP: Controls = Controls {
    drift: Drift::Still,
    jump: Button::Held,
};
const JUMP_RIGHT: Controls = Controls {
    drift: Drift::Right,
    jump: Button::Held,
};

fn test_level(map: [&'static str; 16]) -> Level {
    parse(&LevelDef {
        name: "test",
        theme: Theme::Amber,
        air: 10_000,
        map,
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
            let (p, o) = step_player(&level.tiles, p, c);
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
    assert_eq!(state.levels.len(), 3);
    state.levels.iter().for_each(|level| {
        assert!(
            is_supported(&level.tiles, level.start.pos),
            "{}: start not on ground",
            level.name
        );
        assert!(
            !touches_hazard(&level.tiles, &level.start),
            "{}: start on hazard",
            level.name
        );
        assert!(
            !hits_guardian(&level.start, &level.guardians),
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
        .flat_map(|l| l.guardians.iter())
        .for_each(|g| {
            let r = guardian_rect(g);
            assert!(
                r.x >= 0 && r.y >= 0 && r.x + r.w <= 256 && r.y + r.h <= 128,
                "{g:?} outside cavern"
            );
        });
}

const ALL_INPUTS: [Controls; 6] = [
    IDLE,
    LEFT,
    RIGHT,
    JUMP,
    JUMP_RIGHT,
    Controls {
        drift: Drift::Left,
        jump: Button::Held,
    },
];

/// Every player state reachable from `sources`, over all input sequences, ignoring guardians
/// and treating crumbling floors as permanent. Fatal falls and hazards are dead ends.
fn reachable_from(level: &Level, sources: impl IntoIterator<Item = Player>) -> HashSet<Player> {
    // Tests may use a scoped `mut` for a search like this: clearer than threading the sets.
    let mut seen: HashSet<Player> = sources.into_iter().collect();
    let mut frontier: Vec<Player> = seen.iter().copied().collect();
    while let Some(p) = frontier.pop() {
        ALL_INPUTS
            .iter()
            .map(|&c| step_player(&level.tiles, p, c))
            .filter(|(next, outcome)| {
                *outcome != Outcome::FatalFall && !touches_hazard(&level.tiles, next)
            })
            .for_each(|(next, _)| {
                if seen.insert(next) {
                    frontier.push(next);
                }
            });
    }
    seen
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
                                    .all(|row| tile_at(&level.tiles, col, row) != Tile::Wall)
                            })
                            .collect();
                        // A jump spans about four tiles; three clear in a row leaves room to clear it.
                        let blocked = !clear.windows(3).any(|run| run.iter().all(|&c| c));
                        blocked.then(|| {
                            format!("{}: {:?} patrolling x {min}..{max}", level.name, g.look)
                        })
                    }
                    Patrol::Vertical { .. } => None,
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
            let (next, _) = step_player(&level.tiles, *p, if i == 0 { JUMP_RIGHT } else { LEFT });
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
    let tiles: Vec<Tile> = level
        .tiles
        .iter()
        .enumerate()
        .map(|(i, &t)| {
            if (15 * 32 + 5..15 * 32 + 20).contains(&i) {
                Tile::Conveyor(crate::model::Dir::Left)
            } else {
                t
            }
        })
        .collect();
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
    assert_eq!(tiles[10 * 32 + 10], Tile::Empty);
    let (p, _) = step_player(&tiles, player, IDLE);
    assert!(matches!(p.motion, Motion::Falling { .. }));
}

#[test]
fn hazards_are_deadly() {
    let level = room([OPEN; 14]);
    let p = Player {
        pos: Point { x: 8, y: 0 },
        ..level.start
    };
    let tiles: Vec<Tile> = level
        .tiles
        .iter()
        .enumerate()
        .map(|(i, &t)| if i == 33 { Tile::Hazard } else { t })
        .collect();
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

// ── Properties ──────────────────────────────────────────────────────────────

fn any_controls() -> impl Strategy<Value = Controls> {
    (
        prop_oneof![Just(Drift::Left), Just(Drift::Still), Just(Drift::Right)],
        prop_oneof![Just(Button::Released), Just(Button::Held)],
    )
        .prop_map(|(drift, jump)| Controls { drift, jump })
}

proptest! {
    #[test]
    fn player_never_enters_a_wall(level in 0..LEVELS.len(), inputs in prop::collection::vec(any_controls(), 0..400)) {
        let state = init().unwrap();
        let level = &state.levels[level];
        let walls = |p: &Player| {
            let r = player_rect(p);
            (r.y / TILE..=(r.y + r.h - 1) / TILE).any(|row| (r.x / TILE..=(r.x + r.w - 1) / TILE)
                .any(|col| crate::physics::tile_at(&level.tiles, col, row) == Tile::Wall))
        };
        inputs.into_iter().try_fold(level.start, |p, c| {
            let (next, _) = step_player(&level.tiles, p, c);
            prop_assert!(!walls(&next), "inside a wall at {:?}", next.pos);
            prop_assert!(next.pos.x >= 0 && next.pos.x + PLAYER_W <= 256);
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
            let line: String = (0..32)
                .map(|col| {
                    let cell = Rect {
                        x: col * TILE,
                        y: row * TILE,
                        w: TILE,
                        h: TILE,
                    };
                    let t = crate::physics::tile_at(&level.tiles, col, row);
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
                        }
                    }
                })
                .collect();
            println!("{line}");
        });
    });
}
