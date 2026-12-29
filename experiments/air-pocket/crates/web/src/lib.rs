//! wasm-bindgen shell: owns the single mutable [`State`] handle for the browser.
//!
//! The TypeScript client calls `input` when controls change, `confirm` for Enter/Space,
//! `advance` once per animation frame, and reads `view()` to draw. Effects come back as
//! plain JS objects (`{ kind: "Jumped" }`, …).

use air_pocket_core::{self as game, Controls, Event, FixedStep, State, TICKS_PER_SECOND};
use wasm_bindgen::prelude::*;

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
    #[wasm_bindgen(constructor)]
    pub fn new() -> Result<Game, JsError> {
        Ok(Game {
            state: game::init()?,
            carry: 0.0,
        })
    }

    /// Current controls: `{ drift: "Left" | "Still" | "Right", jump, hop: "Released" | "Held" }`.
    pub fn input(&mut self, controls: JsValue) -> Result<JsValue, JsError> {
        let controls: Controls = serde_wasm_bindgen::from_value(controls)?;
        self.apply(std::iter::once(Event::Input(controls)))
    }

    pub fn confirm(&mut self) -> Result<JsValue, JsError> {
        self.apply(std::iter::once(Event::Confirm))
    }

    /// Practice: start at cavern `level` (0-based). Ignored outside the title/game-over screens.
    pub fn warp(&mut self, level: usize) -> Result<JsValue, JsError> {
        self.apply(std::iter::once(Event::Warp { level }))
    }

    /// Advance real time by `frame_dt` seconds in fixed simulation steps. Returns effects.
    pub fn advance(&mut self, frame_dt: f32) -> Result<JsValue, JsError> {
        let step = 1.0 / TICKS_PER_SECOND as f32;
        let FixedStep { steps, carry } =
            game::fixed_steps(self.carry, frame_dt, step, MAX_STEPS_PER_FRAME);
        self.carry = carry;
        self.apply((0..steps).map(|_| Event::Tick))
    }

    /// Render-facing view (see `View` in the core crate and `web/src/types.ts`).
    pub fn view(&self) -> Result<JsValue, JsError> {
        Ok(serde_wasm_bindgen::to_value(&game::view(&self.state))?)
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
