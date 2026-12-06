//! Behaviour: pure transitions `State × Event → State × [Effect]`.

use glam::Vec2;

use crate::model::{
    ARENA_HALF_SIZE, Effect, Event, PICKUP_RADIUS, PLAYER_SPEED, Phase, ROUND_SECONDS, Round, State,
};
use crate::rng::Rng;

pub fn init(seed: u64) -> State {
    State {
        phase: Phase::Title,
        rng: Rng::new(seed),
        tick: 0,
    }
}

pub fn update(state: State, event: Event) -> (State, Vec<Effect>) {
    let State { phase, rng, tick } = state;
    match (phase, event) {
        (Phase::Title | Phase::GameOver { .. }, Event::Confirm) => start_round(rng, tick),
        (Phase::Playing(round), Event::Steer { x, y }) => (
            State {
                phase: Phase::Playing(Round {
                    steer: sanitize_steer(x, y),
                    ..round
                }),
                rng,
                tick,
            },
            vec![],
        ),
        (Phase::Playing(round), Event::Tick { dt }) => {
            tick_round(round, sanitize_dt(dt), rng, tick + 1)
        }
        // Explicit no-op for every other combination.
        (phase @ (Phase::Title | Phase::GameOver { .. } | Phase::Playing(_)), _) => {
            (State { phase, rng, tick }, vec![])
        }
    }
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

fn start_round(rng: Rng, tick: u64) -> (State, Vec<Effect>) {
    let (pickup, rng) = random_point(rng);
    let round = Round {
        player: Vec2::ZERO,
        steer: Vec2::ZERO,
        pickup,
        score: 0,
        time_left: ROUND_SECONDS,
    };
    (
        State {
            phase: Phase::Playing(round),
            rng,
            tick,
        },
        vec![Effect::RoundStarted],
    )
}

fn tick_round(round: Round, dt: f32, rng: Rng, tick: u64) -> (State, Vec<Effect>) {
    let bounds = Vec2::splat(ARENA_HALF_SIZE);
    let player = (round.player + round.steer * PLAYER_SPEED * dt).clamp(-bounds, bounds);
    let collected = player.distance(round.pickup) <= PICKUP_RADIUS;
    let (pickup, rng) = if collected {
        random_point(rng)
    } else {
        (round.pickup, rng)
    };
    let score = round.score + u32::from(collected);
    let time_left = round.time_left - dt;
    let collect_effect = collected.then_some(Effect::Collected { score });

    let (phase, end_effect) = if time_left <= 0.0 {
        (Phase::GameOver { score }, Some(Effect::RoundOver { score }))
    } else {
        (
            Phase::Playing(Round {
                player,
                pickup,
                score,
                time_left,
                ..round
            }),
            None,
        )
    };
    (
        State { phase, rng, tick },
        collect_effect.into_iter().chain(end_effect).collect(),
    )
}

fn random_point(rng: Rng) -> (Vec2, Rng) {
    let margin = ARENA_HALF_SIZE - PICKUP_RADIUS;
    let (x, rng) = rng.range_f32(-margin, margin);
    let (y, rng) = rng.range_f32(-margin, margin);
    (Vec2::new(x, y), rng)
}

fn sanitize_steer(x: f32, y: f32) -> Vec2 {
    Some(Vec2::new(x, y))
        .filter(|v| v.is_finite())
        .map_or(Vec2::ZERO, |v| v.clamp_length_max(1.0))
}

fn sanitize_dt(dt: f32) -> f32 {
    if dt.is_finite() {
        dt.clamp(0.0, 1.0)
    } else {
        0.0
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    fn playing(state: &State) -> Option<&Round> {
        match &state.phase {
            Phase::Playing(round) => Some(round),
            Phase::Title | Phase::GameOver { .. } => None,
        }
    }

    #[test]
    fn confirm_starts_a_round() {
        let (state, effects) = update(init(1), Event::Confirm);
        assert!(playing(&state).is_some());
        assert_eq!(effects, vec![Effect::RoundStarted]);
    }

    #[test]
    fn steering_moves_the_player() {
        let (state, _) = update_all(
            init(1),
            [
                Event::Confirm,
                Event::Steer { x: 1.0, y: 0.0 },
                Event::Tick { dt: 0.5 },
            ],
        );
        assert!(playing(&state).is_some_and(|r| r.player.x > 0.0));
    }

    #[test]
    fn reaching_the_pickup_scores() {
        let (state, _) = update(init(3), Event::Confirm);
        let round = *playing(&state).unwrap();
        let state = State {
            phase: Phase::Playing(Round {
                player: round.pickup,
                ..round
            }),
            ..state
        };
        let (state, effects) = update(state, Event::Tick { dt: 0.0 });
        assert_eq!(effects, vec![Effect::Collected { score: 1 }]);
        assert!(playing(&state).is_some_and(|r| r.score == 1 && r.pickup != round.pickup));
    }

    #[test]
    fn round_ends_when_time_runs_out() {
        let ticks = (0..=(ROUND_SECONDS as u32 * 2)).map(|_| Event::Tick { dt: 0.5 });
        let (state, effects) = update_all(init(1), std::iter::once(Event::Confirm).chain(ticks));
        assert_eq!(state.phase, Phase::GameOver { score: 0 });
        assert_eq!(effects.last(), Some(&Effect::RoundOver { score: 0 }));
    }

    fn any_event() -> impl Strategy<Value = Event> {
        prop_oneof![
            any::<f32>().prop_map(|dt| Event::Tick { dt }),
            (any::<f32>(), any::<f32>()).prop_map(|(x, y)| Event::Steer { x, y }),
            Just(Event::Confirm),
        ]
    }

    proptest! {
        #[test]
        fn player_never_leaves_the_arena(seed: u64, events in prop::collection::vec(any_event(), 0..200)) {
            let (state, _) = update_all(init(seed), events);
            if let Some(round) = playing(&state) {
                prop_assert!(round.player.abs().max_element() <= ARENA_HALF_SIZE);
            }
        }

        #[test]
        fn deterministic_for_a_seed(seed: u64, events in prop::collection::vec(any_event(), 0..100)) {
            prop_assert_eq!(update_all(init(seed), events.clone()), update_all(init(seed), events));
        }
    }
}
