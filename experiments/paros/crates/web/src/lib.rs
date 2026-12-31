//! wasm-bindgen shell: owns the world and the single mutable [`State`] handle for the browser.
//!
//! The TypeScript client builds a `Game` from the text of `base.json` (or a full `world.json`),
//! feeds it the chunks near the player with `load_chunk` / `drop_chunk` (see
//! `docs/streaming.md`), calls `send` for input, `advance` once per animation frame, and reads
//! `view()` to render.

use paros_core::{self as game, Chunk, ChunkId, Event, FixedStep, Phase, State, World};
use wasm_bindgen::prelude::*;

const STEP: f32 = 1.0 / 60.0;
const MAX_STEPS_PER_FRAME: u32 = 5;

#[wasm_bindgen(start)]
pub fn start() {
    console_error_panic_hook::set_once();
}

/// How big people are drawn, against the heights in the data ([`game::movement::BODY`]).
#[wasm_bindgen]
pub fn body_scale() -> f32 {
    game::movement::BODY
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
    /// `world_json` is the text of `base.json` (streamed: load chunks before the player can
    /// move) or of a full `world.json` (always ready); `seed` e.g. `Date.now() >>> 0`.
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

    /// Settle the home's neighbourhood in, from the text of `neighbourhood.json`: the people
    /// around the home and the spots the day uses. Call it before the game starts.
    pub fn add_neighbourhood(&mut self, json: &str) -> Result<(), JsError> {
        // On a copy, so that broken text leaves the world as it was. Done once, at start-up.
        self.world = self.world.clone().with_neighbourhood(json)?;
        Ok(())
    }

    /// Open the home up, from the text of `home.json`: the game then begins in its bed. Call it
    /// before the game starts.
    pub fn add_home(&mut self, json: &str) -> Result<(), JsError> {
        self.world = self.world.clone().with_home(json)?;
        Ok(())
    }

    /// Apply one event (`{ kind: "Move", x, y, pace }`, `{ kind: "Jump" }`, …). Returns effects.
    pub fn send(&mut self, event: JsValue) -> Result<JsValue, JsError> {
        let event: Event = serde_wasm_bindgen::from_value(event)?;
        self.apply(std::iter::once(event))
    }

    /// Load tile `(i, j)` from the text of `c_<i>_<j>.json` (`"{}"` for a tile absent from the
    /// manifest), replacing it if already loaded.
    pub fn load_chunk(&mut self, i: i32, j: i32, json: &str) -> Result<(), JsError> {
        // Parse before taking the world, so a broken chunk leaves the loaded world untouched.
        let id = ChunkId { i, j };
        let chunk = Chunk::from_json(id, json)?;
        self.world = std::mem::take(&mut self.world).with_loaded_chunk(id, chunk);
        Ok(())
    }

    /// Forget tile `(i, j)` (no-op if it was not loaded).
    pub fn drop_chunk(&mut self, i: i32, j: i32) {
        self.world = std::mem::take(&mut self.world).without_chunk(ChunkId { i, j });
    }

    /// Whether the simulation can run: always on the title card; while exploring, whether the
    /// 3×3 tiles around the player are loaded.
    pub fn ready(&self) -> bool {
        match &self.state.phase {
            Phase::Title => true,
            Phase::Exploring(e) => self.world.ready_at(e.player.pos.truncate()),
        }
    }

    /// Advance real time by `frame_dt` seconds using a fixed simulation step. Returns effects.
    /// While not [`Game::ready`] nothing moves and no time debt builds up.
    pub fn advance(&mut self, frame_dt: f32) -> Result<JsValue, JsError> {
        if !self.ready() {
            self.carry = 0.0;
            self.previous = self.player_pos();
            return Ok(serde_wasm_bindgen::to_value(&Vec::<game::Effect>::new())?);
        }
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
