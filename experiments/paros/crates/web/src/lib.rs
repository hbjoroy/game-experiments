//! wasm-bindgen shell: owns the world and the single mutable [`State`] handle for the browser.
//!
//! The TypeScript client builds a `Game` from the text of `world.json`, calls `send` for
//! input, `advance` once per animation frame, and reads `view()` to render.

use paros_core::{self as game, Event, FixedStep, Phase, State, World};
use wasm_bindgen::prelude::*;

const STEP: f32 = 1.0 / 60.0;
const MAX_STEPS_PER_FRAME: u32 = 5;

#[wasm_bindgen(start)]
pub fn start() {
    console_error_panic_hook::set_once();
}

#[wasm_bindgen]
pub struct Game {
    world: World,
    state: State,
    carry: f32,
    /// Player feet position before the latest fixed step, for render interpolation.
    previous: [f32; 3],
}

#[wasm_bindgen]
impl Game {
    /// `world_json` is the text of `assets/export/world.json`; `seed` e.g. `Date.now() >>> 0`.
    #[wasm_bindgen(constructor)]
    pub fn new(world_json: &str, seed: u32) -> Result<Game, JsError> {
        let world = World::from_json(world_json)?;
        Ok(Game {
            world,
            state: game::init(u64::from(seed)),
            carry: 0.0,
            previous: [0.0; 3],
        })
    }

    /// Apply one event (`{ kind: "Move", x, y, pace }`, `{ kind: "Jump" }`, …). Returns effects.
    pub fn send(&mut self, event: JsValue) -> Result<JsValue, JsError> {
        let event: Event = serde_wasm_bindgen::from_value(event)?;
        self.apply(std::iter::once(event))
    }

    /// Advance real time by `frame_dt` seconds using a fixed simulation step. Returns effects.
    pub fn advance(&mut self, frame_dt: f32) -> Result<JsValue, JsError> {
        let FixedStep { steps, carry } =
            game::fixed_steps(self.carry, frame_dt, STEP, MAX_STEPS_PER_FRAME);
        self.carry = carry;
        let effects = (0..steps).try_fold(Vec::new(), |effects, _| {
            self.previous = self.player_pos();
            let (state, new) = game::update(
                &self.world,
                std::mem::take(&mut self.state),
                Event::Tick { dt: STEP },
            );
            self.state = state;
            Ok::<_, JsError>(effects.into_iter().chain(new).collect::<Vec<_>>())
        })?;
        Ok(serde_wasm_bindgen::to_value(&effects)?)
    }

    /// Render-facing view: `{ phase: { kind: "Exploring", player, … }, prompt }`.
    pub fn view(&self) -> Result<JsValue, JsError> {
        Ok(serde_wasm_bindgen::to_value(&game::view(
            &self.world,
            &self.state,
        ))?)
    }

    /// How far the render time is between the previous and the current fixed step (0..1).
    pub fn alpha(&self) -> f32 {
        self.carry / STEP
    }

    /// Player position before the latest step, `[x, y, z]`.
    pub fn previous(&self) -> Vec<f32> {
        self.previous.to_vec()
    }
}

impl Game {
    /// The one place the shell mutates: swap in the next state.
    fn apply(&mut self, events: impl IntoIterator<Item = Event>) -> Result<JsValue, JsError> {
        let was_title = matches!(self.state.phase, Phase::Title);
        let (state, effects) =
            game::update_all(&self.world, std::mem::take(&mut self.state), events);
        self.state = state;
        if was_title {
            self.previous = self.player_pos();
        }
        Ok(serde_wasm_bindgen::to_value(&effects)?)
    }

    fn player_pos(&self) -> [f32; 3] {
        match &self.state.phase {
            Phase::Exploring(e) => e.player.pos.to_array(),
            Phase::Title => [0.0; 3],
        }
    }
}
