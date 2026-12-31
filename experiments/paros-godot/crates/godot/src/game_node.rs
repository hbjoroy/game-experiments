//! The node `GDScript` talks to.

#![forbid(unsafe_code)]

use godot::prelude::*;
use paros_godot_core::{
    self as game, Effect, Event, Explore, FixedStep, Gait, Motion, Pace, Phase, State, World,
};

use crate::frame::{between, steer, to_godot};

const STEP: f32 = 1.0 / 60.0;
const MAX_STEPS_PER_FRAME: u32 = 5;

/// Owns the world and the state, and steps the rules at a fixed 60 Hz whatever the frame rate.
#[derive(GodotClass)]
#[class(base=Node)]
pub struct ParosGame {
    world: World,
    state: State,
    carry: f32,
    /// The player's feet before the latest fixed step, for render interpolation.
    previous: [f32; 3],
    base: Base<Node>,
}

#[godot_api]
impl INode for ParosGame {
    fn init(base: Base<Node>) -> Self {
        Self {
            world: World::default(),
            state: State::default(),
            carry: 0.0,
            previous: [0.0; 3],
            base,
        }
    }
}

#[godot_api]
impl ParosGame {
    /// Something the rules ask the shell to do: `{ "kind": "Landed", "speed": 4.2 }`, as JSON.
    #[signal]
    fn effect(json: GString);

    /// Load the town, its people and the home from the text of their JSON files. Returns what is
    /// wrong with them, or nothing.
    #[func]
    fn open_town(
        &mut self,
        town: GString,
        neighbourhood: GString,
        home: GString,
        seed: u32,
    ) -> GString {
        let world = World::from_json(&town.to_string())
            .and_then(|w| w.with_neighbourhood(&neighbourhood.to_string()))
            .and_then(|w| w.with_home(&home.to_string()));
        match world {
            Ok(world) => {
                self.world = world;
                self.state = game::init(u64::from(seed));
                GString::new()
            }
            Err(e) => GString::from(&e.to_string()),
        }
    }

    /// Leave the title card.
    #[func]
    fn begin(&mut self) {
        self.apply([Event::Start]);
        self.previous = self.feet();
    }

    /// Steer: `push.x` right and `push.y` forward, each -1..=1, under a camera looking along
    /// `yaw`. `pace` is "Walk", "Run" or "Sprint".
    #[func]
    fn steer(&mut self, push: Vector2, yaw: f32, pace: GString) {
        let [x, y] = steer(push.x, push.y, yaw);
        let pace = match pace.to_string().as_str() {
            "Walk" => Pace::Walk,
            "Sprint" => Pace::Sprint,
            _ => Pace::Run,
        };
        self.apply([Event::Move { x, y, pace }]);
    }

    #[func]
    fn jump(&mut self) {
        self.apply([Event::Jump]);
    }

    /// Let go of a wall.
    #[func]
    fn let_go(&mut self) {
        self.apply([Event::Drop]);
    }

    #[func]
    fn interact(&mut self) {
        self.apply([Event::Interact]);
    }

    #[func]
    fn choose(&mut self, index: u8) {
        self.apply([Event::Choose { index }]);
    }

    /// Development aid: stand at a map position (metres east and north), on the highest floor
    /// below `below`.
    #[func]
    fn teleport(&mut self, x: f32, y: f32, below: f32) {
        self.apply([Event::Teleport {
            x,
            y,
            below: Some(below),
        }]);
        self.previous = self.feet();
    }

    /// Advance by a frame's real time.
    #[func]
    fn advance(&mut self, delta: f64) {
        let FixedStep { steps, carry } =
            game::fixed_steps(self.carry, delta as f32, STEP, MAX_STEPS_PER_FRAME);
        self.carry = carry;
        for _ in 0..steps {
            self.previous = self.feet();
            self.apply([Event::Tick { dt: STEP }]);
        }
    }

    #[func]
    fn exploring(&self) -> bool {
        self.explore().is_some()
    }

    /// The player's feet in Godot's axes, smoothed between fixed steps.
    #[func]
    fn player_position(&self) -> Vector3 {
        Vector3::from_array(to_godot(between(
            self.previous,
            self.feet(),
            self.carry / STEP,
        )))
    }

    /// Rotation about Godot's `y`, radians.
    #[func]
    fn player_heading(&self) -> f32 {
        self.explore().map_or(0.0, |e| e.player.heading)
    }

    /// Speed over the ground, metres per second.
    #[func]
    fn player_speed(&self) -> f32 {
        self.explore().map_or(0.0, |e| e.player.vel.length())
    }

    /// What the body is doing: "Idle", "Walk", "Run", "Sprint", "Airborne", "Climbing",
    /// "Mantling", "Swimming", "Lying" or `"GettingUp"`.
    #[func]
    fn player_motion(&self) -> GString {
        GString::from(
            self.explore()
                .map_or("Idle", |e| motion_name(e.player.motion)),
        )
    }

    /// How far a scripted move (mantling, getting up) has come, 0..=1.
    #[func]
    fn motion_progress(&self) -> f32 {
        self.explore().map_or(0.0, |e| match e.player.motion {
            Motion::Mantling { t, .. } | Motion::GettingUp { t, .. } => t,
            _ => 0.0,
        })
    }

    /// Whether the player is in a room of the home.
    #[func]
    fn indoors(&self) -> bool {
        self.explore()
            .is_some_and(|e| !matches!(self.world.setting(e.player.pos), game::Setting::Outdoors))
    }

    /// Everything the HUD shows, as JSON (`paros_godot_core::View`).
    #[func]
    fn view(&self) -> GString {
        json(&game::view(&self.world, &self.state))
    }

    /// How big people are drawn, against the heights in the data (`movement::BODY`).
    #[func]
    fn body_scale() -> f32 {
        game::movement::BODY
    }

    /// Height of the ground at a map position, for placing things that are only drawn.
    #[func]
    fn ground_height(&self, x: f32, y: f32) -> f32 {
        self.world.land_height([x, y].into())
    }

    /// The one place the shell mutates: swap in the next state, then pass its effects on.
    fn apply<const N: usize>(&mut self, events: [Event; N]) {
        let (state, effects) =
            game::update_all(&self.world, std::mem::take(&mut self.state), events);
        self.state = state;
        for effect in effects {
            self.announce(effect);
        }
    }

    fn announce(&mut self, effect: Effect) {
        let text = json(&effect);
        self.signals().effect().emit(&text);
    }

    fn explore(&self) -> Option<&Explore> {
        match &self.state.phase {
            Phase::Exploring(explore) => Some(explore),
            Phase::Title => None,
        }
    }

    fn feet(&self) -> [f32; 3] {
        self.explore().map_or([0.0; 3], |e| e.player.pos.to_array())
    }
}

const fn motion_name(motion: Motion) -> &'static str {
    match motion {
        Motion::Lying { .. } => "Lying",
        Motion::GettingUp { .. } => "GettingUp",
        Motion::Grounded { gait } => match gait {
            Gait::Idle => "Idle",
            Gait::Walk => "Walk",
            Gait::Run => "Run",
            Gait::Sprint => "Sprint",
        },
        Motion::Airborne { .. } => "Airborne",
        Motion::Climbing { .. } => "Climbing",
        Motion::Mantling { .. } => "Mantling",
        Motion::Swimming => "Swimming",
    }
}

/// The rules' data always serialises; should it ever not, Godot sees an empty object.
fn json(value: &impl serde::Serialize) -> GString {
    GString::from(&serde_json::to_string(value).unwrap_or_else(|_| "{}".to_owned()))
}
