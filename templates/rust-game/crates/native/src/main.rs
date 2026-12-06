//! Native shell using macroquad (desktop; Android and wasm also supported by macroquad).

use macroquad::prelude::*;
use template_game_core::{
    self as game, ARENA_HALF_SIZE, Effect, Event, FixedStep, PICKUP_RADIUS, Phase, State,
};

const STEP: f32 = 1.0 / 60.0;
const MAX_STEPS_PER_FRAME: u32 = 5;

fn window_conf() -> Conf {
    Conf {
        window_title: "template-game".to_owned(),
        window_width: 800,
        window_height: 800,
        high_dpi: true,
        ..Default::default()
    }
}

#[macroquad::main(window_conf)]
async fn main() {
    let seed = (macroquad::miniquad::date::now() * 1000.0) as u64;
    // The shell's only mutable bindings: the current state and the timestep carry.
    let mut world = (game::init(seed), 0.0_f32);
    loop {
        let (state, carry, effects) = frame(world.0, world.1, get_frame_time());
        effects.into_iter().for_each(play_effect);
        draw(&state);
        world = (state, carry);
        next_frame().await;
    }
}

/// One frame: input events, then fixed simulation steps. Pure apart from reading input.
fn frame(state: State, carry: f32, frame_dt: f32) -> (State, f32, Vec<Effect>) {
    let FixedStep { steps, carry } = game::fixed_steps(carry, frame_dt, STEP, MAX_STEPS_PER_FRAME);
    let events = input_events()
        .into_iter()
        .chain((0..steps).map(|_| Event::Tick { dt: STEP }));
    let (state, effects) = game::update_all(state, events);
    (state, carry, effects)
}

fn input_events() -> Vec<Event> {
    let axis = |neg: KeyCode, pos: KeyCode| {
        f32::from(u8::from(is_key_down(pos))) - f32::from(u8::from(is_key_down(neg)))
    };
    let steer = Event::Steer {
        x: axis(KeyCode::A, KeyCode::D) + axis(KeyCode::Left, KeyCode::Right),
        y: axis(KeyCode::S, KeyCode::W) + axis(KeyCode::Down, KeyCode::Up),
    };
    let confirm = (is_key_pressed(KeyCode::Space) || is_key_pressed(KeyCode::Enter))
        .then_some(Event::Confirm);
    std::iter::once(steer).chain(confirm).collect()
}

fn play_effect(effect: Effect) {
    // Placeholder: hook up audio (e.g. macroquad::audio or kira) here.
    match effect {
        Effect::RoundStarted | Effect::Collected { .. } | Effect::RoundOver { .. } => {}
    }
}

fn draw(state: &State) {
    clear_background(Color::from_rgba(18, 20, 28, 255));
    let scale = screen_width().min(screen_height()) / (ARENA_HALF_SIZE * 2.2);
    // core's glam version may differ from macroquad's: cross the boundary as plain arrays.
    let to_screen = |[x, y]: [f32; 2]| {
        vec2(
            screen_width() / 2.0 + x * scale,
            screen_height() / 2.0 - y * scale,
        )
    };
    let arena = ARENA_HALF_SIZE * scale;
    draw_rectangle_lines(
        screen_width() / 2.0 - arena,
        screen_height() / 2.0 - arena,
        arena * 2.0,
        arena * 2.0,
        2.0,
        GRAY,
    );

    match &state.phase {
        Phase::Title => centered("Press SPACE to start", 40.0),
        Phase::Playing(round) => {
            let pickup = to_screen(round.pickup.to_array());
            let player = to_screen(round.player.to_array());
            draw_circle(pickup.x, pickup.y, PICKUP_RADIUS * scale, GOLD);
            draw_circle(player.x, player.y, 0.5 * scale, SKYBLUE);
            draw_text(
                format!("Score {}   Time {:.0}", round.score, round.time_left.ceil()),
                20.0,
                40.0,
                32.0,
                WHITE,
            );
        }
        Phase::GameOver { score } => {
            centered(&format!("Game over — score {score}. SPACE to retry"), 32.0);
        }
    }
}

fn centered(text: &str, size: f32) {
    let dims = measure_text(text, None, size as u16, 1.0);
    draw_text(
        text,
        (screen_width() - dims.width) / 2.0,
        screen_height() / 2.0,
        size,
        WHITE,
    );
}
