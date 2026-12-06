//! Behaviour: pure transitions `State × Event → State × [Effect]`.

use crate::level::{Level, LevelError, parse};
use crate::levels::LEVELS;
use crate::model::{
    AIR_DRAIN_PER_TICK, Cavern, Controls, DYING_TICKS, EXIT_SIZE, EXTRA_LIFE_EVERY, Effect, Event,
    ITEM_POINTS, Motion, Phase, Point, Run, START_LIVES, State, TILE,
};
use crate::physics::{
    Outcome, Rect, hits_guardian, player_rect, step_guardian, step_player, touches_hazard,
    wear_floor,
};

/// Parse the built-in levels and show the title screen.
pub fn init() -> Result<State, LevelError> {
    let levels = LEVELS.iter().map(parse).collect::<Result<Vec<_>, _>>()?;
    Ok(State {
        levels,
        controls: Controls::default(),
        phase: Phase::Title,
    })
}

pub fn update(state: State, event: Event) -> (State, Vec<Effect>) {
    let State {
        levels,
        controls,
        phase,
    } = state;
    let (phase, controls, effects) = match (phase, event) {
        (phase, Event::Input(controls)) => (phase, controls, vec![]),
        (Phase::Title | Phase::GameOver { .. }, Event::Confirm) => {
            let run = Run {
                level: 0,
                score: 0,
                lives: START_LIVES,
                cavern: enter(&levels[0]),
            };
            (
                Phase::Playing(run),
                controls,
                vec![Effect::CavernEntered { level: 0 }],
            )
        }
        (Phase::Title | Phase::GameOver { .. }, Event::Warp { level }) if level < levels.len() => {
            let run = Run {
                level,
                score: 0,
                lives: START_LIVES,
                cavern: enter(&levels[level]),
            };
            (
                Phase::Playing(run),
                controls,
                vec![Effect::CavernEntered { level }],
            )
        }
        (Phase::Victory(run), Event::Confirm) => {
            let run = Run {
                level: 0,
                cavern: enter(&levels[0]),
                ..run
            };
            (
                Phase::Playing(run),
                controls,
                vec![Effect::CavernEntered { level: 0 }],
            )
        }
        (Phase::Playing(run), Event::Tick) => {
            let (phase, effects) = play(&levels, run, controls);
            (phase, controls, effects)
        }
        (Phase::Dying { run, ticks_left }, Event::Tick) => {
            let (phase, effects) = dying(&levels, run, ticks_left);
            (phase, controls, effects)
        }
        (Phase::Completing(run), Event::Tick) => {
            let (phase, effects) = completing(&levels, run);
            (phase, controls, effects)
        }
        // Explicit no-ops: ticks on static screens, confirm while playing.
        (
            phase @ (Phase::Title
            | Phase::GameOver { .. }
            | Phase::Victory(_)
            | Phase::Playing(_)
            | Phase::Dying { .. }
            | Phase::Completing(_)),
            Event::Tick | Event::Confirm | Event::Warp { .. },
        ) => (phase, controls, vec![]),
    };
    (
        State {
            levels,
            controls,
            phase,
        },
        effects,
    )
}

/// Apply a batch of events in order, collecting all effects.
pub fn update_all(state: State, events: impl IntoIterator<Item = Event>) -> (State, Vec<Effect>) {
    events
        .into_iter()
        .fold((state, Vec::new()), |(state, effects), event| {
            let (state, new_effects) = update(state, event);
            (state, effects.into_iter().chain(new_effects).collect())
        })
}

/// A fresh attempt at a level: everything resets.
pub fn enter(level: &Level) -> Cavern {
    Cavern {
        tiles: level.tiles.clone(),
        items: level.items.clone(),
        player: level.start,
        guardians: level.guardians.clone(),
        air: level.air,
        tick: 0,
    }
}

pub const fn exit_rect(exit: Point) -> Rect {
    Rect {
        x: exit.x,
        y: exit.y,
        w: EXIT_SIZE,
        h: EXIT_SIZE,
    }
}

fn item_rect(item: Point) -> Rect {
    Rect {
        x: item.x,
        y: item.y,
        w: TILE,
        h: TILE,
    }
    .inset(1)
}

/// Award points and maybe an extra life.
fn add_score(run: Run, points: u32) -> (Run, Vec<Effect>) {
    let score = run.score.saturating_add(points);
    let extra =
        u8::try_from(score / EXTRA_LIFE_EVERY - run.score / EXTRA_LIFE_EVERY).unwrap_or(u8::MAX);
    let effects = std::iter::repeat_n(Effect::ExtraLife, usize::from(extra)).collect();
    (
        Run {
            score,
            lives: run.lives.saturating_add(extra),
            ..run
        },
        effects,
    )
}

/// One tick of play.
fn play(levels: &[Level], run: Run, controls: Controls) -> (Phase, Vec<Effect>) {
    let level = &levels[run.level];
    let Cavern {
        tiles,
        items,
        player,
        guardians,
        air,
        tick,
    } = run.cavern;
    let tick = tick.wrapping_add(1);
    let air = air.saturating_sub(1);

    let was_airborne = player.motion != Motion::Grounded;
    let (player, outcome) = step_player(&tiles, player, controls);
    let air_effect = match player.motion {
        Motion::Jumping { frame, .. } => Some(Effect::JumpStep { frame }),
        Motion::Falling { from_y } => Some(Effect::FallStep {
            drop: player.pos.y - from_y,
        }),
        Motion::Grounded if was_airborne && outcome == Outcome::Moved => Some(Effect::Landed),
        Motion::Grounded => None,
    };
    let tiles = wear_floor(tiles, &player);
    let guardians: Vec<_> = guardians
        .into_iter()
        .map(|g| step_guardian(g, tick))
        .collect();

    let body = player_rect(&player);
    let (taken, items): (Vec<Point>, Vec<Point>) = items
        .into_iter()
        .partition(|&i| item_rect(i).overlaps(body));
    let exit_open = items.is_empty();

    let cavern = Cavern {
        tiles,
        items,
        player,
        guardians,
        air,
        tick,
    };
    let (run, score_effects) = add_score(Run { cavern, ..run }, ITEM_POINTS * taken.len() as u32);

    let left = run.cavern.items.len();
    let effects: Vec<Effect> = (outcome == Outcome::Jumped)
        .then_some(Effect::Jumped)
        .into_iter()
        .chain(air_effect)
        .chain(taken.iter().map(|_| Effect::ItemCollected { left }))
        .chain((!taken.is_empty() && exit_open).then_some(Effect::ExitOpened))
        .chain(score_effects)
        .collect();

    let cavern = &run.cavern;
    let killed = outcome == Outcome::FatalFall
        || cavern.air == 0
        || touches_hazard(&cavern.tiles, &cavern.player)
        || hits_guardian(&cavern.player, &cavern.guardians);
    let centre = Rect {
        x: cavern.player.pos.x + 3,
        y: cavern.player.pos.y + 7,
        w: 2,
        h: 2,
    };
    let escaped = exit_open && exit_rect(level.exit).overlaps(centre);

    if killed {
        (
            Phase::Dying {
                run,
                ticks_left: DYING_TICKS,
            },
            effects.into_iter().chain([Effect::Died]).collect(),
        )
    } else if escaped {
        (
            Phase::Completing(run),
            effects.into_iter().chain([Effect::CavernCleared]).collect(),
        )
    } else {
        (Phase::Playing(run), effects)
    }
}

fn dying(levels: &[Level], run: Run, ticks_left: u32) -> (Phase, Vec<Effect>) {
    match (ticks_left, run.lives) {
        (0, 0 | 1) => (Phase::GameOver { score: run.score }, vec![Effect::GameOver]),
        (0, lives) => {
            let cavern = enter(&levels[run.level]);
            (
                Phase::Playing(Run {
                    lives: lives - 1,
                    cavern,
                    ..run
                }),
                vec![Effect::CavernEntered { level: run.level }],
            )
        }
        (ticks, _) => (
            Phase::Dying {
                run,
                ticks_left: ticks - 1,
            },
            vec![],
        ),
    }
}

/// Count the remaining air into the score, then move on.
fn completing(levels: &[Level], run: Run) -> (Phase, Vec<Effect>) {
    let air = run.cavern.air;
    if air == 0 {
        let next = run.level + 1;
        return match levels.get(next) {
            Some(level) => (
                Phase::Playing(Run {
                    level: next,
                    cavern: enter(level),
                    ..run
                }),
                vec![Effect::CavernEntered { level: next }],
            ),
            None => (Phase::Victory(run), vec![Effect::Victory]),
        };
    }
    let drained = air.min(AIR_DRAIN_PER_TICK);
    let cavern = Cavern {
        air: air - drained,
        ..run.cavern
    };
    let (run, effects) = add_score(Run { cavern, ..run }, drained);
    let air = run.cavern.air;
    (
        Phase::Completing(run),
        std::iter::once(Effect::AirCounted { air })
            .chain(effects)
            .collect(),
    )
}
