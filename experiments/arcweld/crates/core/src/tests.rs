use super::*;
use crate::rules::{deck, index, position};
use proptest::prelude::*;

fn play() -> State {
    update(init(77), Event::Confirm).0
}

fn armed(s: State) -> State {
    update(s, Event::Arm).0
}

fn after(s: State, ticks: usize) -> State {
    update_all(s, std::iter::repeat_n(Event::Tick, ticks)).0
}

fn travel(s: State, direction: Direction, cells: usize) -> State {
    let moving = update(s, Event::Steer { direction }).0;
    let end = after(moving, cells * STEP_TICKS as usize);
    update(
        end,
        Event::Steer {
            direction: Direction::Stop,
        },
    )
    .0
}

#[test]
fn follow_the_rail_until_a_cut_is_armed_and_lock_again_after_sealing() {
    let start = play();
    let blocked = travel(start.clone(), Direction::Up, 3);
    assert_eq!(blocked.player, start.player);
    assert_eq!(blocked.trail, Vec::<usize>::new());
    let cancelled = travel(armed(armed(blocked)), Direction::Up, 1);
    assert_eq!(cancelled.player, start.player);
    let left = travel(cancelled, Direction::Left, WIDTH);
    assert_eq!(left.player, (HEIGHT - 1) * WIDTH);
    let corner = travel(left, Direction::Up, 2);
    assert_eq!(corner.player, (HEIGHT - 3) * WIDTH);
    let cut = travel(
        armed(update(start, Event::Pulse).0),
        Direction::Up,
        HEIGHT - 1,
    );
    assert_eq!(cut.percent, 51);
    let along = travel(cut, Direction::Down, 3);
    let right = travel(along.clone(), Direction::Right, 4);
    assert_eq!(
        right.player, along.player,
        "cannot drive across sealed plates"
    );
    let left = travel(right, Direction::Left, 4);
    assert_eq!(
        left.player, along.player,
        "cannot start a second cut by accident"
    );
    let next = travel(armed(left), Direction::Left, 1);
    assert_eq!(next.trail.len(), 1);
}

#[test]
fn sealing_the_side_you_are_driving_towards_returns_you_to_the_live_rail() {
    let s = travel(armed(play()), Direction::Up, 4);
    let s = travel(s, Direction::Right, 6);
    let s = travel(s, Direction::Down, 4);
    assert_eq!(s.rails[s.player], 1);
    let edge = travel(s, Direction::Left, 1);
    assert_eq!(edge.player, play().player + 6);
    assert_eq!(
        travel(edge, Direction::Up, 4).player,
        play().player + 6 - 4 * WIDTH
    );
}

#[test]
fn a_tap_advances_even_between_frames_and_reverse_reels_in() {
    let s = play();
    let tap = update_all(
        armed(s.clone()),
        [
            Event::Steer {
                direction: Direction::Up,
            },
            Event::Steer {
                direction: Direction::Stop,
            },
        ],
    )
    .0;
    let one = after(tap, 30);
    assert_eq!(one.trail, vec![s.player - WIDTH]);
    let back = travel(one, Direction::Down, 1);
    assert_eq!(back.player, s.player);
    assert_eq!(back.trail, Vec::<usize>::new());
    assert_eq!(back.score, 0);
}

#[test]
fn a_slow_cut_draws_a_mine_along_the_wire_around_corners() {
    let s = travel(armed(play()), Direction::Up, 4);
    let s = travel(s, Direction::Right, 6);
    let s = after(s, 4 * 60 - 10 * usize::from(STEP_TICKS));
    assert!(matches!(s.mine, Mine::Countdown { ticks: 1, .. }));
    let launched = after(s, 1);
    assert_eq!(launched.mine.cell(), Some(launched.anchor));
    let paused = update(launched.clone(), Event::Pause).0;
    assert_eq!(after(paused.clone(), 800), paused);
    let path = launched.trail.clone();
    let hit = path[..path.len() - 1].iter().fold(launched, |s, &cell| {
        let next = after(s, MINE_STEP);
        assert_eq!(next.mine.cell(), Some(cell));
        next
    });
    let damaged = after(hit, MINE_STEP);
    assert_eq!(damaged.lives, 2);
    assert_eq!(damaged.player, damaged.anchor);
    assert_eq!(damaged.mine, Mine::Idle);
    assert_eq!(after(damaged, 900).lives, 2);
}

#[test]
fn sealing_a_cut_shuts_down_the_pursuit() {
    let s = travel(armed(play()), Direction::Up, 3);
    let s = travel(s, Direction::Right, WIDTH / 2 - 2);
    let chasing = after(s, 160);
    assert!(chasing.mine.cell().is_some());
    let docked = travel(chasing, Direction::Right, 2);
    assert_eq!(docked.lives, 3);
    assert!(docked.percent > 0);
    assert_eq!(docked.mine, Mine::Idle);
}

#[test]
fn mining_a_rail_never_cuts_across_the_deck() {
    let s = after(play(), 2000);
    assert_eq!(s.mine, Mine::Idle);
    let corner = travel(s, Direction::Left, WIDTH / 2);
    let launched = after(corner, 12 * 60 - WIDTH / 2 * usize::from(STEP_TICKS) + 1);
    let start = launched.mine.cell().unwrap();
    let chased = (0..11).fold(launched, |s, _| {
        let prev = s.mine.cell().unwrap();
        let next = after(s, MINE_STEP);
        let cell = next.mine.cell().unwrap();
        assert_eq!(next.rails[cell], 1);
        assert_eq!(position(prev).distance_squared(position(cell)), 1.);
        next
    });
    assert_ne!(start, chased.player);
    let lost = after(State { lives: 1, ..chased }, MINE_STEP);
    assert_eq!(lost.phase, Phase::Lost);
    assert_eq!(update(lost, Event::Confirm).0.mine, Mine::Idle);
}

#[test]
fn a_rail_mine_follows_you_onto_the_wire_and_blocks_reversing_through_it() {
    let s = travel(play(), Direction::Right, 1);
    let s = after(s, 12 * 60 - usize::from(STEP_TICKS) + 1);
    let s = travel(armed(s), Direction::Up, 6);
    let s = after(s, 13 * MINE_STEP - 6 * usize::from(STEP_TICKS));
    assert_eq!(s.mine.cell(), Some(s.trail[0]));
    let hit = travel(s, Direction::Down, 5);
    assert_eq!(hit.mine, Mine::Idle);
    assert_eq!(hit.lives, 2);
}

#[test]
fn reeling_in_preserves_the_rail_timer() {
    let s = travel(armed(play()), Direction::Up, 1);
    let s = travel(s, Direction::Down, 1);
    assert!(matches!(s.mine, Mine::Countdown { ticks: 711, .. }));
    assert_eq!(s.welder, Welder::Locked);
}

#[test]
fn corner_weld_claims_only_the_side_without_the_storm() {
    let s = travel(armed(play()), Direction::Up, 4);
    let cut = travel(s, Direction::Right, WIDTH / 2);
    assert_eq!(cut.claimed, 4 * (WIDTH / 2));
    assert_eq!(cut.trail, Vec::<usize>::new());
    assert_eq!(cut.floor[index(cut.storms[0].pos)], 0);
    assert!(cut.score > 0);
}

#[test]
fn crossing_your_wire_loses_one_life_but_pause_is_inert() {
    let s = travel(armed(play()), Direction::Up, 5);
    let frozen = update(s.clone(), Event::Pause).0;
    assert_eq!(after(frozen.clone(), 300), frozen);
    let crossed = travel(
        travel(travel(s, Direction::Right, 2), Direction::Down, 2),
        Direction::Left,
        2,
    );
    assert_eq!(crossed.lives, 2);
    assert_eq!(crossed.player, play().player);
    assert_eq!(crossed.trail, Vec::<usize>::new());
}

#[test]
fn storm_hits_the_exposed_wire_and_restart_resets_everything() {
    let s = travel(armed(play()), Direction::Up, 6);
    let contact = Storm::new(Breed::Storm, position(s.trail[1]), glam::Vec2::ZERO);
    let lost = after(
        State {
            lives: 1,
            storms: vec![contact],
            ..s
        },
        1,
    );
    assert_eq!(lost.phase, Phase::Lost);
    let fresh = update(lost, Event::Confirm).0;
    assert_eq!(fresh.lives, 3);
    assert_eq!(fresh.score, 0);
    assert_eq!(fresh.trail, Vec::<usize>::new());
}

#[test]
fn pulse_slows_then_recharges() {
    let s = play();
    let start = s.storms[0].pos;
    let accelerated = update(s.clone(), Event::Pulse).0;
    let spent = after(accelerated, 10);
    assert!(spent.storms[0].pos.distance(start) < after(s, 10).storms[0].pos.distance(start) * 0.3);
    assert_eq!(update(spent.clone(), Event::Pulse).0, spent);
    assert_eq!(after(spent, 900).charge, 100);
}

#[test]
fn each_layout_starts_connected_and_has_clear_spawn_points() {
    let decks: Vec<_> = (1..=DECKS)
        .map(|l| deck(l, 3, 0, crate::Rng::new(4)))
        .collect();
    for (i, s) in decks.iter().enumerate() {
        assert!(decks[..i].iter().all(|other| other.floor != s.floor));
        assert_eq!(s.floor[s.player], 1);
        assert!(s.cores.iter().all(|&cell| s.floor[cell] == 0));
        assert!(s.storms.iter().all(|storm| s.floor[index(storm.pos)] == 0));
        assert_eq!(s.floor, crate::rules::sealed_floor(s));
    }
}

#[test]
fn clear_advances_until_the_last_deck() {
    for level in 1..=DECKS {
        let s = deck(level, 2, 100, crate::Rng::new(32));

        // Steer around the central islands. Each cut needs its own launch.
        let s = match level {
            4 => travel(s, Direction::Left, 2),
            5 => travel(update(s, Event::Pulse).0, Direction::Right, 4),
            _ => s,
        };
        let first = travel(armed(update(s, Event::Pulse).0), Direction::Up, HEIGHT - 1);
        assert!(
            (47..=65).contains(&first.percent),
            "level {level}: {}%",
            first.percent
        );
        assert_eq!(first.charge, 100);
        assert_eq!(
            first.storms.len(),
            1 + usize::from(level >= 4),
            "level {level}"
        );
        let row = match level {
            4 => 11,
            3 => 15,
            5 => 16,
            _ => 9,
        };
        let direction = if matches!(level, 2 | 5) {
            Direction::Right
        } else {
            Direction::Left
        };
        let across = travel(first, Direction::Down, row);
        let cut = travel(armed(update(across, Event::Pulse).0), direction, WIDTH / 2);
        assert!(
            cut.percent >= cut.goal,
            "deck {level} got {}% at {}, {:?}, {}",
            cut.percent,
            cut.player,
            cut.storms,
            cut.lives
        );
        if level == DECKS {
            assert_eq!(cut.phase, Phase::Won);
        } else {
            assert_eq!(cut.phase, Phase::Clear);
            let next = update(cut.clone(), Event::Confirm).0;
            assert_eq!(next.level, level + 1);
            assert_eq!(next.lives, 3);
            assert_eq!(next.score, cut.score);
        }
    }
}

#[test]
fn an_early_turn_waits_for_the_corner_but_never_leaves_the_rail() {
    let steer = |s, direction| update(s, Event::Steer { direction }).0;
    let ticks = usize::from(STEP_TICKS);
    // Two cells short of the bottom right corner, ask for Up without letting go.
    let near = after(steer(play(), Direction::Right), (WIDTH / 2 - 2) * ticks);
    let rounded = after(steer(near.clone(), Direction::Up), 5 * ticks);
    assert_eq!(rounded.player, (HEIGHT - 3) * WIDTH - 1);
    assert_eq!(rounded.trail, Vec::<usize>::new());
    // Letting go first is a full stop.
    let stopped = steer(steer(near, Direction::Stop), Direction::Up);
    assert_eq!(after(stopped.clone(), 5 * ticks).player, stopped.player);
    // Far from any corner the robot gives up after a few cells.
    let far = after(steer(play(), Direction::Right), 4 * ticks);
    let rolled = after(steer(far.clone(), Direction::Up), 20 * ticks);
    assert_eq!(rolled.player, far.player + usize::from(COAST_CELLS));
}

#[test]
fn storm_arms_grow_and_multiply_with_the_deck_but_stop_at_sealed_plates() {
    let longest = |level| {
        let floor = deck(level, 3, 0, crate::Rng::new(4)).floor;
        let still = Storm::new(Breed::Storm, glam::Vec2::new(9., 8.), glam::Vec2::ZERO);
        (0..300)
            .scan(still, |storm, _| {
                *storm = storm.clone().advance(&floor, level, 1. / 60.);
                Some(storm.clone())
            })
            .fold((0, 0_f32), |(count, reach), s| {
                let tip = s.arms.iter().map(|a| a.distance(s.pos)).fold(0., f32::max);
                (count.max(s.arms.len()), reach.max(tip))
            })
    };
    let decks: Vec<_> = (1..=DECKS).map(longest).collect();
    assert!(
        decks
            .windows(2)
            .all(|d| d[0].1 + 0.2 < d[1].1 && d[0].0 <= d[1].0),
        "{decks:?}"
    );
    assert_eq!((decks[0].0, decks[DECKS - 1].0), (5, 7));

    // Beside a wall the arms never reach past the first sealed cell.
    let floor = deck(5, 3, 0, crate::Rng::new(4)).floor;
    let cornered = Storm::new(Breed::Storm, glam::Vec2::new(18., 1.), glam::Vec2::ZERO)
        .advance(&floor, DECKS, 3.);
    assert!((cornered.flare - 1.).abs() < 1e-3);
    assert!(cornered.arms.iter().all(|tip| tip.y >= 0.3));
}

#[test]
fn an_arm_breaks_the_wire_only_where_it_reaches() {
    let floor = deck(5, 3, 0, crate::Rng::new(4)).floor;
    let at = |time| {
        Storm::new(Breed::Storm, position(WIDTH * 8 + 9), glam::Vec2::ZERO)
            .advance(&floor, DECKS, time)
    };
    let two_away = |s: &Storm| {
        (0..WIDTH * HEIGHT)
            .filter(|&c| position(c).distance(s.pos) >= 2. && s.touches(c))
            .count()
    };
    assert_eq!(two_away(&at(1.)), 0, "curled");
    assert!((1..12).contains(&two_away(&at(3.))), "fanned out");
}

proptest! {
    #[test]
    fn deterministic_and_bounded(keys in prop::collection::vec(0u8..6,1..140)) {
        let run = || keys.iter().fold(play(), |s,k| {
            if *k == 5 { return armed(s); }
            let direction=[Direction::Up,Direction::Left,Direction::Right,Direction::Down,Direction::Stop][*k as usize];
            travel(s,direction,3)
        });
        let end = run();
        prop_assert!(end.player < WIDTH*HEIGHT);
        prop_assert_eq!(end.floor[end.anchor],1);
        prop_assert_eq!(end.rails[end.anchor],1);
        prop_assert!(end.storms.iter().all(|storm| end.floor[index(storm.pos)]==0));
        prop_assert!(end.trail.iter().all(|&cell| end.floor[cell]==0));
        prop_assert_eq!(end,run());
    }
}
