//! Behaviour: pure transitions `State × Event → State × [Effect]`.

use crate::devices::{
    blasts, clear_guardians, clear_rubble, in_blast, machines, step_charges, step_cord, step_latch,
    tile_rect,
};
use crate::level::{Level, LevelError, parse};
use crate::levels::LEVELS;
use crate::model::{
    AIR_DRAIN_PER_TICK, Breath, Button, Cavern, Charge, Controls, Cord, DYING_TICKS, EXIT_SIZE,
    EXTRA_LIFE_EVERY, Effect, Event, ITEM_POINTS, Latch, Motion, Phase, Player, Point, Run,
    START_LIVES, Space, State, Thrust, Tile,
};
use crate::physics::{
    Ground, Outcome, Rect, hits_guardian, is_hammered, meet, player_rect, rings, settle_depth,
    step_guardian, step_player, touches_hazard, wear_floor,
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
        latch: Latch::Shut,
        charges: level.dynamite.iter().copied().map(Charge::Stowed).collect(),
        cord: Cord::Whole,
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

/// Move the player, and say what that sounds like.
fn move_player(
    level: &Level,
    cavern: &Cavern,
    controls: Controls,
) -> (Player, Outcome, Vec<Effect>) {
    // Without depth there is nowhere to hop to.
    let controls = match level.space {
        Space::Flat => Controls {
            hop: Button::Released,
            ..controls
        },
        Space::Terraced { .. } | Space::Round { .. } | Space::Tall { .. } => controls,
    };
    let was_airborne = cavern.player.motion != Motion::Grounded;
    let ground = Ground::at(level, &cavern.tiles, cavern.tick.wrapping_add(1));
    let (player, outcome) = step_player(ground, cavern.player, controls);
    let player = settle_depth(ground, player);
    let started = match outcome {
        Outcome::Jumped => Some(Effect::Jumped),
        Outcome::Hopped => Some(Effect::Hopped),
        Outcome::Blown => Some(Effect::Blown),
        Outcome::Moved | Outcome::FatalFall => None,
    };
    let airborne = match player.motion {
        Motion::Jumping {
            thrust: Thrust::Legs,
            frame,
            ..
        } => Some(Effect::JumpStep { frame }),
        Motion::Falling { from_y } => Some(Effect::FallStep {
            drop: player.pos.y - from_y,
        }),
        Motion::Grounded if was_airborne && outcome == Outcome::Moved => Some(Effect::Landed),
        Motion::Grounded | Motion::Jumping { .. } | Motion::Hopping { .. } => None,
    };
    let effects = started.into_iter().chain(airborne).collect();
    (player, outcome, effects)
}

/// One tick of play.
pub(crate) fn play(levels: &[Level], run: Run, controls: Controls) -> (Phase, Vec<Effect>) {
    let level = &levels[run.level];
    let tick = run.cavern.tick.wrapping_add(1);
    let (player, outcome, moves) = move_player(level, &run.cavern, controls);
    let body = player_rect(&player);

    let tiles = wear_floor(run.cavern.tiles, &player);
    let worked = (&level.levers[..], level.works);
    let (latch, tiles, latched) = step_latch(run.cavern.latch, tiles, worked, &player);
    let (charges, dynamite) = step_charges(run.cavern.charges, &tiles, &player, controls);
    let powder = level.powder.as_ref();
    let (cord, barrel) = step_cord(run.cavern.cord, tick, level.space, powder, &player);
    let explosives: Vec<Effect> = dynamite.into_iter().chain(barrel).collect();
    let blasts = blasts(&explosives);
    let tiles = clear_rubble(tiles, &blasts);
    let (guardians, bells): (Vec<_>, Vec<_>) = run
        .cavern
        .guardians
        .into_iter()
        .map(|g| (g, step_guardian(g, tick)))
        .map(|(g, next)| {
            let before = (&g, &run.cavern.player);
            (next, rings(level.space, before, (&next, &player)))
        })
        .unzip();
    let guardians = clear_guardians(level.space, guardians, &blasts);
    let rang = bells.contains(&true);

    let (taken, items): (Vec<Point>, Vec<Point>) = run
        .cavern
        .items
        .into_iter()
        .partition(|&i| meet(level.space, tile_rect(i), body));
    let exit_open = items.is_empty();

    let cavern = Cavern {
        tiles,
        items,
        player,
        guardians,
        latch,
        charges,
        cord,
        air: run.cavern.air.saturating_sub(1),
        tick,
    };
    let (run, scored) = add_score(Run { cavern, ..run }, ITEM_POINTS * taken.len() as u32);

    let left = run.cavern.items.len();
    let horns =
        Breath::at(tick) == Breath::Blow(0) && run.cavern.tiles.iter().any(|t| t == Tile::Horn);
    let effects = moves
        .into_iter()
        .chain(horns.then_some(Effect::HornsBlew))
        .chain(machines(level.engine, &level.hammers, tick))
        .chain(latched)
        .chain(explosives)
        .chain(rang.then_some(Effect::CartRang))
        .chain(taken.iter().map(|_| Effect::ItemCollected { left }))
        .chain((!taken.is_empty() && exit_open).then_some(Effect::ExitOpened))
        .chain(scored);

    let killed = outcome == Outcome::FatalFall
        || in_blast(level.space, &blasts, body)
        || is_deadly(level, &run.cavern);
    let centre = Rect {
        x: body.x + 3,
        y: body.y + 7,
        w: 2,
        h: 2,
    };
    if killed {
        let effects = effects.chain([Effect::Died]).collect();
        let ticks_left = DYING_TICKS;
        (Phase::Dying { run, ticks_left }, effects)
    } else if exit_open && meet(level.space, exit_rect(level.exit), centre) {
        let effects = effects.chain([Effect::CavernCleared]).collect();
        (Phase::Completing(run), effects)
    } else {
        (Phase::Playing(run), effects.collect())
    }
}

/// Out of air, or touching something that kills.
fn is_deadly(level: &Level, cavern: &Cavern) -> bool {
    cavern.air == 0
        || touches_hazard(&cavern.tiles, &cavern.player)
        || hits_guardian(level.space, &cavern.player, &cavern.guardians)
        || is_hammered(level.space, &level.hammers, cavern.tick, &cavern.player)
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
