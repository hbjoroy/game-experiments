//! wasm-bindgen shell: owns the single mutable [`State`] handle for the browser.
//!
//! The TypeScript client calls `send` for discrete input, `advance` once per animation
//! frame, and reads `view()` to render. Effects come back as plain JS objects.

use arcweld_core::{self as game, Event, FixedStep, State};
use wasm_bindgen::prelude::*;

const STEP: f32 = 1.0 / 60.0;
const MAX_STEPS_PER_FRAME: u32 = 5;

#[wasm_bindgen(start)]
pub fn start() {
    console_error_panic_hook::set_once();
}

#[wasm_bindgen]
pub struct Game {
    state: State,
    carry: f32,
}

#[wasm_bindgen]
impl Game {
    /// `seed` is a JS number; use e.g. `Date.now() >>> 0`.
    #[wasm_bindgen(constructor)]
    pub fn new(seed: u32) -> Game {
        Game {
            state: game::init(u64::from(seed)),
            carry: 0.0,
        }
    }

    /// Apply one event (`{ kind: "Steer", direction: "Up" }`, `{ kind: "Confirm" }`, …). Returns effects.
    pub fn send(&mut self, event: JsValue) -> Result<JsValue, JsError> {
        let event: Event = serde_wasm_bindgen::from_value(event)?;
        self.apply(std::iter::once(event))
    }

    /// Advance real time by `frame_dt` seconds using a fixed simulation step. Returns effects.
    pub fn advance(&mut self, frame_dt: f32) -> Result<JsValue, JsError> {
        let FixedStep { steps, carry } =
            game::fixed_steps(self.carry, frame_dt, STEP, MAX_STEPS_PER_FRAME);
        self.carry = carry;
        self.apply((0..steps).map(|_| Event::Tick))
    }

    /// Small render-facing snapshot.
    pub fn view(&self) -> Result<JsValue, JsError> {
        Ok(serde_wasm_bindgen::to_value(&self.state)?)
    }

    pub fn floor(&self) -> Vec<u8> {
        self.state.floor.clone()
    }

    pub fn rails(&self) -> Vec<u8> {
        self.state.rails.clone()
    }

    pub fn width() -> usize {
        game::WIDTH
    }
    pub fn height() -> usize {
        game::HEIGHT
    }
    pub fn step() -> u8 {
        game::STEP_TICKS
    }
    pub fn mine_step() -> usize {
        game::MINE_STEP
    }
}

impl Game {
    /// The one place the shell mutates: swap in the next state.
    fn apply(&mut self, events: impl IntoIterator<Item = Event>) -> Result<JsValue, JsError> {
        let (state, effects) = game::update_all(std::mem::take(&mut self.state), events);
        self.state = state;
        Ok(serde_wasm_bindgen::to_value(&effects)?)
    }
}
