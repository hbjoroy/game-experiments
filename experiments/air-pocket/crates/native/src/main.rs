//! Native shell using macroquad (desktop; Android and wasm also supported by macroquad).
//!
//! Draws the core's `View` with simple shapes at 3× scale. The web client is the
//! primary, pixel-art presentation; this shell proves the core runs natively unchanged.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use air_pocket_core::level::Theme;
use air_pocket_core::{
    self as game, BlowView, BreathView, Button, ChargeView, Controls, CordView, CraneView, Drift,
    EngineView, Event, FixedStep, HAMMER_H, HAMMER_W, HammerView, LatchView, Lock, Look,
    PowderView, Scene, State, TICKS_PER_SECOND, View, Works,
};
use macroquad::prelude::*;

const SCALE: f32 = 3.0;
const SCREEN_W: f32 = 256.0;
const SCREEN_H: f32 = 192.0;
const PLAY_H: f32 = 128.0;
const MAX_STEPS_PER_FRAME: u32 = 5;
/// Practice: the first cavern, the second, …
const CAVERN_KEYS: [KeyCode; 6] = [
    KeyCode::Key1,
    KeyCode::Key2,
    KeyCode::Key3,
    KeyCode::Key4,
    KeyCode::Key5,
    KeyCode::Key6,
];

fn window_conf() -> Conf {
    Conf {
        window_title: "Air Pocket".to_owned(),
        window_width: (SCREEN_W * SCALE) as i32,
        window_height: (SCREEN_H * SCALE) as i32,
        window_resizable: false,
        ..Default::default()
    }
}

#[macroquad::main(window_conf)]
async fn main() {
    let Ok(initial) = game::init() else {
        eprintln!("failed to load levels");
        return;
    };
    // The shell's only mutable binding: the current state, timestep carry and last controls.
    let mut world = (initial, 0.0_f32, Controls::default());
    loop {
        let (state, carry, controls) = frame(world.0, world.1, world.2, get_frame_time());
        draw(&game::view(&state));
        world = (state, carry, controls);
        next_frame().await;
    }
}

/// One frame: input events, then fixed simulation steps. Pure apart from reading input.
fn frame(state: State, carry: f32, last: Controls, frame_dt: f32) -> (State, f32, Controls) {
    let step = 1.0 / TICKS_PER_SECOND as f32;
    let FixedStep { steps, carry } = game::fixed_steps(carry, frame_dt, step, MAX_STEPS_PER_FRAME);
    let controls = read_controls();
    let events = (controls != last)
        .then_some(Event::Input(controls))
        .into_iter()
        .chain(
            (is_key_pressed(KeyCode::Enter) || is_key_pressed(KeyCode::Space))
                .then_some(Event::Confirm),
        )
        .chain(
            CAVERN_KEYS
                .into_iter()
                .position(is_key_pressed)
                .map(|level| Event::Warp { level }),
        )
        .chain((0..steps).map(|_| Event::Tick));
    // Effects (sound) are not wired up natively yet.
    let (state, _effects) = game::update_all(state, events);
    (state, carry, controls)
}

fn read_controls() -> Controls {
    let any = |keys: &[KeyCode]| keys.iter().any(|&k| is_key_down(k));
    let drift = match (
        any(&[KeyCode::Left, KeyCode::A]),
        any(&[KeyCode::Right, KeyCode::D]),
    ) {
        (true, false) => Drift::Left,
        (false, true) => Drift::Right,
        (true, true) | (false, false) => Drift::Still,
    };
    let button = |keys: &[KeyCode]| {
        if any(keys) {
            Button::Held
        } else {
            Button::Released
        }
    };
    Controls {
        drift,
        jump: button(&[KeyCode::Space, KeyCode::Up, KeyCode::W]),
        hop: button(&[KeyCode::Down, KeyCode::S]),
    }
}

// ── Drawing ─────────────────────────────────────────────────────────────────

struct Colors {
    bg: Color,
    floor: Color,
    wall: Color,
    crumble: Color,
    belt: Color,
    hazard: Color,
    band: Color,
}

fn colors(theme: Theme) -> Colors {
    let c = |hex: u32| Color::from_hex(hex);
    match theme {
        Theme::Amber => Colors {
            bg: c(0x12_0c06),
            floor: c(0xe0_a84a),
            wall: c(0x7a_3e1d),
            crumble: c(0xc9_8a3a),
            belt: c(0xb8_c0c8),
            hazard: c(0xff_5a5a),
            band: c(0x8a_5a20),
        },
        Theme::Moss => Colors {
            bg: c(0x07_120b),
            floor: c(0x7f_cf5f),
            wall: c(0x2e_5a44),
            crumble: c(0xa8_c870),
            belt: c(0xc8_d0b8),
            hazard: c(0xff_4fa0),
            band: c(0x2e_5a44),
        },
        Theme::Ember => Colors {
            bg: c(0x14_0605),
            floor: c(0xff_8a3d),
            wall: c(0x6a_1c14),
            crumble: c(0xff_b36b),
            belt: c(0xd0_c0b8),
            hazard: c(0xff_e14d),
            band: c(0x6a_1c14),
        },
        Theme::Brass => Colors {
            bg: c(0x05_0814),
            floor: c(0xe0_a040),
            wall: c(0x3a_3a66),
            crumble: c(0xd0_a060),
            belt: c(0xb8_bcd0),
            hazard: c(0xff_7a3d),
            band: c(0x3a_3a66),
        },
        Theme::Malachite => Colors {
            bg: c(0x03_100e),
            floor: c(0xe0_8a48),
            wall: c(0x1c_5a48),
            crumble: c(0xa8_7048),
            belt: c(0xb8_d0c8),
            hazard: c(0xff_5a30),
            band: c(0x1c_5a48),
        },
        Theme::Brick => Colors {
            bg: c(0x0c_0b0f),
            floor: c(0xd8_a838),
            wall: c(0x6a_3024),
            crumble: c(0x9a_7a50),
            belt: c(0xb0_b8c4),
            hazard: c(0xff_6a30),
            band: c(0x24_5040),
        },
    }
}

fn block(x: f32, y: f32, w: f32, h: f32, color: Color) {
    draw_rectangle(x * SCALE, y * SCALE, w * SCALE, h * SCALE, color);
}

/// Where on the screen something in the cavern is. A round cavern is wider than the screen: it turns
/// with the player in the middle.
fn screen_x(s: &Scene, x: i32) -> f32 {
    let width = s.cols * 8;
    let middle = SCREEN_W as i32 / 2 - 4;
    if width as f32 > SCREEN_W {
        ((x - s.player.x + width / 2).rem_euclid(width) - width / 2 + middle) as f32
    } else {
        x as f32
    }
}

/// The same for up and down: a tall cavern scrolls with the player.
fn screen_y(s: &Scene, y: i32) -> f32 {
    let play = PLAY_H as i32;
    (y - (s.player.y + 8 - play / 2).clamp(0, (s.rows * 8 - play).max(0))) as f32
}

fn text(s: &str, x: f32, y: f32, size: f32, color: Color) {
    draw_text(s, x * SCALE, y * SCALE, size * SCALE, color);
}

fn centred(s: &str, y: f32, size: f32, color: Color) {
    let w = measure_text(s, None, (size * SCALE) as u16, 1.0).width;
    draw_text(
        s,
        (screen_width() - w) / 2.0,
        y * SCALE,
        size * SCALE,
        color,
    );
}

fn draw(view: &View) {
    clear_background(BLACK);
    match view {
        View::Title { levels } => {
            centred("AIR POCKET", 40.0, 24.0, GOLD);
            centred(
                "Grab every crystal, then ride the lift out.",
                64.0,
                8.0,
                WHITE,
            );
            levels.iter().enumerate().for_each(|(i, name)| {
                centred(
                    &format!("{}. {name}", i + 1),
                    90.0 + i as f32 * 10.0,
                    8.0,
                    GREEN,
                );
            });
            centred(
                "Arrows/A D move, Space/Up jump, Down hop, 1-6 practice",
                150.0,
                8.0,
                GRAY,
            );
            centred("Press SPACE to start", 172.0, 10.0, WHITE);
        }
        View::GameOver { score } => {
            centred("GAME OVER", 80.0, 24.0, RED);
            centred(
                &format!("Score {score}   -   SPACE to retry"),
                110.0,
                10.0,
                WHITE,
            );
        }
        View::Playing(scene) => draw_scene(scene),
        View::Dying(scene) => {
            draw_scene(scene);
            block(0.0, 0.0, SCREEN_W, PLAY_H, Color::new(1.0, 0.1, 0.1, 0.4));
        }
        View::Completing(scene) => {
            draw_scene(scene);
            centred("LIFT ACTIVATED", 60.0, 12.0, WHITE);
        }
        View::Victory(scene) => {
            draw_scene(scene);
            centred(
                "ALL CAVERNS CLEARED!  SPACE: another shift",
                60.0,
                9.0,
                GOLD,
            );
        }
    }
}

/// Levers, dynamite, powder barrels and the crane.
fn draw_devices(s: &Scene, c: &Colors) {
    let lever = match (s.latch, s.works) {
        (LatchView::Shut, Works::Gates) => RED,
        (LatchView::Shut, Works::Belts) => ORANGE,
        (LatchView::Open { .. }, Works::Gates | Works::Belts) => GREEN,
    };
    s.levers.iter().for_each(|p| {
        let (x, y) = (screen_x(s, p.x), screen_y(s, p.y));
        block(x + 3.0, y + 1.0, 2.0, 7.0, lever);
    });
    s.charges.iter().for_each(|charge| {
        let (x, y) = match *charge {
            ChargeView::Stowed { x, y } | ChargeView::Lit { x, y, .. } => (x, y),
            ChargeView::Carried => (s.player.x, s.player.y + 6),
        };
        block(
            screen_x(s, x) + 1.0,
            screen_y(s, y) + 4.0,
            6.0,
            4.0,
            c.hazard,
        );
    });
    if let PowderView::Laid {
        plunger,
        kegs,
        cord,
    } = &s.powder
    {
        let (gone, handle) = match *cord {
            CordView::Whole => (0, 0.0),
            CordView::Burning { gone, .. } => (gone, 3.0),
            CordView::Burnt => (kegs.len(), 3.0),
        };
        let (x, y) = (screen_x(s, plunger.x), screen_y(s, plunger.y));
        block(x + 1.0, y + 4.0, 6.0, 4.0, RED);
        block(x + 2.0, y + handle, 4.0, 1.0, WHITE);
        kegs.iter().enumerate().skip(gone).for_each(|(i, keg)| {
            let burning = matches!(cord, CordView::Burning { .. });
            let next = burning && i == gone && (s.tick / 6).is_multiple_of(2);
            let color = if next { WHITE } else { c.hazard };
            block(
                screen_x(s, keg.x) + 1.0,
                screen_y(s, keg.y),
                6.0,
                8.0,
                color,
            );
        });
    }
    if let CraneView::Running { x, y, .. } = s.crane {
        block(screen_x(s, x), screen_y(s, y), 24.0, 4.0, c.belt);
    }
    draw_engine(s, c);
    s.hammers.iter().for_each(|h| draw_hammer(s, h, c));
}

fn draw_engine(s: &Scene, c: &Colors) {
    if let EngineView::Running {
        x,
        top,
        bottom,
        wide,
        stroke,
        raised,
        ..
    } = s.engine
    {
        for (x, up) in [(x, raised), (x + wide, stroke as f32 - raised)] {
            let left = screen_x(s, x);
            let long = (bottom - top) as f32;
            block(left + 7.0, screen_y(s, top), 2.0, long, DARKBROWN);
            (0..(bottom - top) / stroke).for_each(|k| {
                let y = screen_y(s, bottom - k * stroke) - up;
                block(left, y, wide as f32, 3.0, c.floor);
            });
        }
    }
}

fn draw_hammer(s: &Scene, hammer: &HammerView, c: &Colors) {
    let (left, floor) = (screen_x(s, hammer.x), screen_y(s, hammer.y));
    let (wide, high) = (HAMMER_W as f32, HAMMER_H as f32);
    block(left, floor - hammer.lift as f32 - high, wide, high, c.belt);
    if let BlowView::Warn { .. } | BlowView::Fall { .. } = hammer.blow {
        block(left, floor, wide, 3.0, RED);
    }
}

fn draw_tiles(s: &Scene, c: &Colors) {
    s.tiles.iter().zip(0..).for_each(|(&code, i)| {
        let (x, y) = (screen_x(s, i % s.cols * 8), screen_y(s, i / s.cols * 8));
        match code {
            1 => block(x, y, 8.0, 3.0, c.floor),
            2 => block(x, y, 8.0, 8.0, c.wall),
            3 | 4 => block(x, y, 8.0, 3.0, c.belt),
            5 => draw_triangle(
                vec2(x * SCALE, (y + 8.0) * SCALE),
                vec2((x + 8.0) * SCALE, (y + 8.0) * SCALE),
                vec2((x + 4.0) * SCALE, (y + 1.0) * SCALE),
                c.hazard,
            ),
            6 => block(x, y, 7.0, 7.0, c.crumble),
            7 => block(x + 2.0, y, 4.0, 8.0, c.belt),
            16 => block(x + 2.0, y, 4.0, 1.0, c.belt),
            17 => {
                let color = match s.breath {
                    BreathView::Rest => c.floor,
                    BreathView::Swell { .. } => ORANGE,
                    BreathView::Blow { .. } => WHITE,
                };
                block(x, y, 8.0, 4.0, color);
            }
            18 => block(x, y, 8.0, 8.0, ORANGE),
            19 => block(x, y, 8.0, 8.0, Color::new(0.6, 0.9, 1.0, 0.4)),
            20 => block(x, y, 8.0, 8.0, c.belt),
            8..=15 => block(x, y, 8.0 - f32::from(code - 8), 3.0, c.crumble),
            _ => {}
        }
    });
}

fn draw_scene(s: &Scene) {
    let c = colors(s.theme);
    block(0.0, 0.0, SCREEN_W, PLAY_H, c.bg);
    draw_tiles(s, &c);
    draw_devices(s, &c);
    let exit_color = match s.exit.lock {
        Lock::Open if (s.tick / 6).is_multiple_of(2) => WHITE,
        Lock::Open => GOLD,
        Lock::Locked => DARKGRAY,
    };
    draw_rectangle_lines(
        screen_x(s, s.exit.x) * SCALE,
        screen_y(s, s.exit.y) * SCALE,
        16.0 * SCALE,
        16.0 * SCALE,
        2.0 * SCALE,
        exit_color,
    );
    s.items.iter().for_each(|p| {
        draw_poly(
            (screen_x(s, p.x) + 4.0) * SCALE,
            (screen_y(s, p.y) + 4.0) * SCALE,
            4,
            3.0 * SCALE,
            45.0,
            if (s.tick / 8).is_multiple_of(2) {
                SKYBLUE
            } else {
                PINK
            },
        );
    });
    s.guardians.iter().for_each(|g| {
        let (w, h) = g.look.size();
        let color = match g.look {
            Look::Rockling => BROWN,
            Look::Drillbot => LIGHTGRAY,
            Look::Lampmoth => VIOLET,
            Look::Cart => DARKBROWN,
        };
        block(
            screen_x(s, g.x),
            screen_y(s, g.y),
            w as f32,
            h as f32,
            color,
        );
    });
    let (px, py) = (screen_x(s, s.player.x), screen_y(s, s.player.y));
    block(px + 1.0, py + 6.0, 6.0, 10.0, BLUE);
    block(px + 2.0, py + 2.0, 4.0, 4.0, BEIGE);
    block(px + 1.0, py, 6.0, 2.0, YELLOW);

    // HUD, over what a tall cavern has below the picture
    block(0.0, PLAY_H, SCREEN_W, SCREEN_H - PLAY_H, BLACK);
    block(0.0, PLAY_H, SCREEN_W, 9.0, c.band);
    centred(
        &format!("{}/{}  {}", s.level + 1, s.level_count, s.name),
        PLAY_H + 7.0,
        8.0,
        WHITE,
    );
    text("AIR", 6.0, PLAY_H + 20.0, 8.0, WHITE);
    let frac = if s.air_max > 0 {
        s.air as f32 / s.air_max as f32
    } else {
        0.0
    };
    block(22.0, PLAY_H + 14.0, 228.0, 5.0, DARKGRAY);
    block(
        22.0,
        PLAY_H + 14.0,
        228.0 * frac,
        5.0,
        if frac < 0.2 { RED } else { SKYBLUE },
    );
    text(
        &format!("SCORE {:06}   LIVES {}", s.score, s.lives),
        6.0,
        PLAY_H + 34.0,
        8.0,
        WHITE,
    );
}
