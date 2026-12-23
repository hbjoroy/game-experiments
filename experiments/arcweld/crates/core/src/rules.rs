use crate::{
    Breed, COAST_CELLS, DECKS, Direction, Effect, Event, HEIGHT, Mine, Phase, Rng, STEP_TICKS,
    State, Storm, WIDTH, Welder,
};
use glam::Vec2;
use std::collections::VecDeque;

const CELLS: usize = WIDTH * HEIGHT;

const HOME: usize = CELLS - WIDTH + WIDTH / 2;

pub fn init(seed: u64) -> State {
    State {
        phase: Phase::Title,
        ..deck(1, 3, 0, Rng::new(seed))
    }
}

pub(crate) fn position(cell: usize) -> Vec2 {
    Vec2::new((cell % WIDTH) as f32, (cell / WIDTH) as f32)
}

pub(crate) fn index(pos: Vec2) -> usize {
    pos.y.round() as usize * WIDTH + pos.x.round() as usize
}

// Only the originally open cells count towards the goal.
fn solid(level: usize, cell: usize) -> u8 {
    let x = (cell % WIDTH).abs_diff(WIDTH / 2);
    let y = (cell / WIDTH).abs_diff(HEIGHT / 2);
    let fixture = match level {
        2 => x >= 10 && y <= 1,
        3 => (5..=7).contains(&x) && y >= 7,
        4 => x.abs_diff(12) + y.abs_diff(5) <= 2 || x + y <= 1,
        5 => x + y >= 24 || (x <= 3 && y <= 1) || (x <= 1 && y <= 3),
        _ => false,
    };
    u8::from(x == WIDTH / 2 || y == HEIGHT / 2 || fixture)
}

// Include diagonal neighbours so a four-way driver can round a convex corner.
// Every open cell is inside the rim, so the eight indices are in bounds.
fn rails(floor: &[u8]) -> Vec<u8> {
    let mut edge = vec![0; CELLS];
    for i in (0..CELLS).filter(|&i| floor[i] == 0) {
        for row in [i - WIDTH, i, i + WIDTH] {
            edge[row - 1..=row + 1].copy_from_slice(&floor[row - 1..=row + 1]);
        }
    }
    edge
}

pub(crate) fn deck(level: usize, lives: u8, score: usize, rng: Rng) -> State {
    let (skew, rng) = rng.range_f32(-0.1, 0.1);
    let speed = 4.5 + level as f32 * 0.9;
    let floor: Vec<_> = (0..CELLS).map(|i| solid(level, i)).collect();
    // Only the large storm prevents a seal. Satellites can be trapped for a bonus.
    let storms = [
        (Vec2::new(9., 8.), Vec2::new(1., -0.72 + skew)),
        (Vec2::new(29., 9.), Vec2::new(-0.62, 1.)),
        (Vec2::new(14., 17.), Vec2::new(-1., -0.57)),
    ]
    .into_iter()
    .take(1 + level / 2)
    .enumerate()
    .map(|(i, (pos, v))| {
        let mirror = Vec2::new(
            if matches!(level, 2 | 5) { -1. } else { 1. },
            if matches!(level, 3 | 5) { -1. } else { 1. },
        );
        let center = position(CELLS / 2);
        Storm::new(
            if i == 0 { Breed::Storm } else { Breed::Spark },
            center + (pos - center) * mirror,
            v.normalize() * (speed + i as f32) * mirror,
        )
        .advance(&floor, level, 0.)
    })
    .collect();
    let area = CELLS - floor.iter().copied().map(usize::from).sum::<usize>();
    State {
        phase: Phase::Playing,
        level,
        lives,
        score,
        rng,
        goal: 55 + level * 5,
        storms,
        rails: rails(&floor),
        floor,
        area,
        player: HOME,
        anchor: HOME,
        facing: Direction::Up,
        charge: 100,
        cores: vec![
            WIDTH * 4 + 26 + level / 2,
            WIDTH * (19 - level) + 5,
            WIDTH * 17 + 28 - level,
        ],
        ..State::default()
    }
}

pub fn update_all(state: State, events: impl IntoIterator<Item = Event>) -> (State, Vec<Effect>) {
    events
        .into_iter()
        .fold((state, vec![]), |(s, mut effects), event| {
            let (next, fx) = update(s, event);
            effects.extend(fx);
            (next, effects)
        })
}

pub fn update(s: State, event: Event) -> (State, Vec<Effect>) {
    use Phase::{Clear, Lost, Paused, Playing, Title, Won};
    let silent = |next| (next, vec![]);
    match (s.phase, event) {
        (_, Event::Title) => silent(State { phase: Title, ..s }),
        (Title | Lost | Won, Event::Confirm) => (deck(1, 3, 0, s.rng), vec![Effect::Launch]),
        (Clear, Event::Confirm) => (
            deck(s.level + 1, (s.lives + 1).min(3), s.score, s.rng),
            vec![Effect::Launch],
        ),
        (Playing, Event::Pause) => silent(State {
            phase: Paused,
            held: Direction::Stop,
            queued: Direction::Stop,
            coast: 0,
            ..s
        }),
        (Paused, Event::Pause | Event::Confirm) => silent(State {
            phase: Playing,
            ..s
        }),
        (Playing, Event::Steer { direction }) if s.stun == 0 => {
            let queued = if direction == Direction::Stop {
                s.queued
            } else {
                direction
            };
            silent(State {
                held: direction,
                queued,
                coast: if direction == Direction::Stop {
                    0
                } else {
                    s.coast
                },
                ..s
            })
        }
        (Playing, Event::Arm) if s.trail.is_empty() && s.stun == 0 => silent(State {
            welder: match s.welder {
                Welder::Locked => Welder::Armed,
                Welder::Armed => Welder::Locked,
            },
            ..s
        }),
        (Playing, Event::Pulse) if s.charge == 100 && s.stun == 0 => (
            State {
                pulse: 180,
                charge: 0,
                ..s
            },
            vec![Effect::Pulse],
        ),
        (Playing, Event::Tick) => tick(s),
        _ => silent(s),
    }
}

fn contact(storms: &[Storm], cell: usize) -> bool {
    storms.iter().any(|storm| storm.touches(cell))
}

fn neighbour(cell: usize, direction: Direction) -> Option<usize> {
    match direction {
        Direction::Up => cell.checked_sub(WIDTH),
        Direction::Down => (cell < CELLS - WIDTH).then_some(cell + WIDTH),
        Direction::Left => (!cell.is_multiple_of(WIDTH)).then(|| cell - 1),
        Direction::Right => (cell % WIDTH < WIDTH - 1).then_some(cell + 1),
        Direction::Stop => None,
    }
}

fn tick(s: State) -> (State, Vec<Effect>) {
    let mine = s.mine.advance(&s);
    let dt = if s.pulse > 0 { 0.18 } else { 1.0 } / 60.;
    let storms = s
        .storms
        .into_iter()
        .map(|body| body.advance(&s.floor, s.level, dt))
        .collect();
    let recharge = u8::from(s.pulse == 0 && s.clock.is_multiple_of(7));
    let s = State {
        storms,
        mine,
        clock: s.clock + 1,
        charge: (s.charge + recharge).min(100),
        pulse: s.pulse.saturating_sub(1),
        stun: s.stun.saturating_sub(1),
        ..s
    };
    if mine.cell() == Some(s.player) {
        return break_wire(s, Effect::MineHit);
    }
    if s.trail.iter().any(|&cell| contact(&s.storms, cell)) {
        return break_wire(s, Effect::Damage);
    }
    if s.delay > 0 {
        return (
            State {
                delay: s.delay - 1,
                ..s
            },
            vec![],
        );
    }
    let direction = if s.queued == Direction::Stop {
        s.held
    } else {
        s.queued
    };
    let open =
        |cell: usize| s.floor[cell] == 0 && (s.welder == Welder::Armed || !s.trail.is_empty());
    let turn = neighbour(s.player, direction).filter(|&cell| s.rails[cell] == 1 || open(cell));
    // A turn asked for just before the corner waits for it while the robot rolls on.
    // Only on a rail and only while steering, so it can never start or bend a cut.
    let ahead = neighbour(s.player, s.facing)
        .filter(|&cell| s.trail.is_empty() && s.coast > 0 && s.rails[cell] == 1);
    match (turn, ahead) {
        (Some(cell), _) => step(
            State {
                queued: Direction::Stop,
                facing: direction,
                delay: STEP_TICKS - 1,
                coast: COAST_CELLS,
                ..s
            },
            cell,
        ),
        (None, Some(cell)) => step(
            State {
                delay: STEP_TICKS - 1,
                coast: s.coast - 1,
                ..s
            },
            cell,
        ),
        (None, None) => (
            State {
                queued: Direction::Stop,
                ..s
            },
            vec![],
        ),
    }
}

fn step(s: State, cell: usize) -> (State, Vec<Effect>) {
    if s.mine.cell() == Some(cell) {
        return break_wire(s, Effect::MineHit);
    }
    let s = State {
        mine: s.mine.on_move(s.rails[cell] == 1),
        ..s
    };
    if s.floor[cell] == 1 {
        if s.trail.is_empty() || (s.trail.len() == 1 && cell == s.anchor) {
            return (
                State {
                    player: cell,
                    anchor: cell,
                    trail: vec![],
                    ..s
                },
                vec![],
            );
        }
        return weld(s, cell);
    }
    if contact(&s.storms, cell) {
        return break_wire(s, Effect::Damage);
    }
    let len = s.trail.len();
    if len >= 2 && s.trail[len - 2] == cell {
        return (
            State {
                player: cell,
                trail: s.trail.into_iter().take(len - 1).collect(),
                ..s
            },
            vec![],
        );
    }
    if s.trail.contains(&cell) {
        return break_wire(s, Effect::Damage);
    }
    let trail = s.trail.into_iter().chain([cell]).collect();
    (
        State {
            player: cell,
            welder: Welder::Locked,
            trail,
            ..s
        },
        vec![],
    )
}

fn break_wire(s: State, damage: Effect) -> (State, Vec<Effect>) {
    let lives = s.lives - 1;
    let (phase, effects) = if lives == 0 {
        (Phase::Lost, vec![damage, Effect::Lose])
    } else {
        (Phase::Playing, vec![damage])
    };
    (
        State {
            phase,
            lives,
            mine: Mine::Idle,
            player: s.anchor,
            welder: Welder::Locked,
            trail: vec![],
            held: Direction::Stop,
            queued: Direction::Stop,
            coast: 0,
            stun: 38,
            delay: 0,
            ..s
        },
        effects,
    )
}

// Local flood-fill scratch space: mark on enqueue, so the queue is bounded
// by the deck size. The outer rim is solid and never enters the queue.
pub(crate) fn sealed_floor(s: &State) -> Vec<u8> {
    let mut marks = s.floor.clone();
    for &i in &s.trail {
        marks[i] = 1;
    }
    let start = index(s.storms[0].pos);
    marks[start] = 2;
    let mut pending = VecDeque::from([start]);
    while let Some(i) = pending.pop_front() {
        for j in [i - WIDTH, i - 1, i + 1, i + WIDTH] {
            if marks[j] == 0 {
                marks[j] = 2;
                pending.push_back(j);
            }
        }
    }
    marks.into_iter().map(|m| u8::from(m != 2)).collect()
}

fn weld(s: State, cell: usize) -> (State, Vec<Effect>) {
    let floor = sealed_floor(&s);
    let rails = rails(&floor);
    // A loop can seal its own landing point. Dock on the last exposed bend.
    let landing = std::iter::once(cell)
        .chain(s.trail.iter().rev().copied())
        .chain([s.anchor])
        .find(|&i| rails[i] == 1)
        .unwrap_or(cell);
    let gained = floor.iter().zip(&s.floor).filter(|(a, b)| a != b).count();
    let claimed = s.claimed + gained;
    let percent = 100 * claimed / s.area;
    let captured = s.cores.iter().filter(|&&i| floor[i] != 0).count();
    let trapped = s.storms.iter().filter(|b| floor[index(b.pos)] != 0).count();
    let cores = s.cores.into_iter().filter(|&i| floor[i] == 0).collect();
    let storms = s
        .storms
        .into_iter()
        .filter(|b| floor[index(b.pos)] == 0)
        .collect();
    let points = gained * 10 + 500 * captured + 1000 * trapped;
    let fx = Effect::Weld {
        points,
        cores: captured,
        trapped,
    };
    let (phase, effects) = if percent < s.goal {
        (Phase::Playing, vec![fx])
    } else if s.level == DECKS {
        (Phase::Won, vec![fx, Effect::Win])
    } else {
        (Phase::Clear, vec![fx, Effect::Clear])
    };
    (
        State {
            floor,
            rails,
            cores,
            storms,
            claimed,
            percent,
            phase,
            player: landing,
            mine: Mine::Idle,
            anchor: landing,
            delay: if landing == cell { s.delay } else { 0 },
            trail: vec![],
            charge: if captured > 0 { 100 } else { s.charge },
            score: s.score + points,
            ..s
        },
        effects,
    )
}
