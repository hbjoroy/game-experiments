# Architecture

Designed for **iterative evolution**: start with the smallest playable thing, then grow it
without rewrites. The structure below keeps the rules testable and the platforms swappable.

## Functional core, imperative shell

```
             ┌──────────────────────── shell (per platform) ────────────────────────┐
 input ──▶   │ collect raw input ─▶ map to core::Event                              │
 clock ──▶   │ fixed-timestep accumulator ─▶ Event::Tick { dt }                     │
             │                                                                      │
             │        state' , effects = core::update(state, event)   ◀── pure      │
             │                                                                      │
             │ run effects (audio, save, network)   render(view(&state'))           │
             └──────────────────────────────────────────────────────────────────────┘
```

### The core contract

```rust
pub struct State { /* all game state, incl. rng: ChaCha8Rng and tick: u64 */ }
pub enum Event { Tick { dt: f32 }, Input(Input), /* … */ }
pub enum Effect { /* sounds, saves, haptics — things the shell must do */ }

pub fn init(config: Config, seed: u64) -> State;
pub fn update(state: State, event: Event) -> (State, Vec<Effect>);
pub fn view(state: &State) -> View;   // optional: render-friendly projection
```

Properties this buys us:

- **Testable**: every rule is a pure function; tests need no window, GPU or browser.
- **Deterministic**: same seed + same event log ⇒ same state. Enables replays, rewind,
  lock-step multiplayer, and reproducible bug reports (save the event log).
- **Portable**: `core` compiles for native, wasm32 and Android unchanged; it must not depend on
  `web-sys`, `macroquad`, `bevy`, `std::time` or `std::fs`.
- **Evolvable**: adding a feature = add an `Event`/`Effect` variant or a state field, let the
  compiler's exhaustiveness checks point to every place that must change.

### Inside core: compose small reducers

Split `update` by concern; each sub-reducer owns a slice of state:

```rust
pub fn update(state: State, event: Event) -> (State, Vec<Effect>) {
    let State { phase, rng, tick } = state;           // destructure: no partial moves later
    match (phase, event) {
        (Phase::Title, Event::Confirm) => start_game(rng, tick),
        (Phase::Playing(round), Event::Tick { dt }) => play_tick(round, dt, rng, tick + 1),
        (Phase::Playing(round), Event::Pause) => pause(round, rng, tick),
        (phase, _) => (State { phase, rng, tick }, vec![]), // explicit no-op
    }
}
```

See `templates/rust-game/crates/core/src/rules.rs` for a complete, tested example.

Use a state machine (`enum Phase`) at the top, and plain data + pure systems below it.

### Systems over entities (when there are many things)

For games with many entities, keep data-oriented structs of components and write systems as
pure functions `fn(&World) -> Changes` or `fn(World) -> World`. If an experiment genuinely needs a
full ECS (hundreds of system interactions, plugins), use **bevy** in the shell and keep the
rule-heavy parts as pure functions called from bevy systems. Record that decision in the README.

## Game loop

- **Fixed timestep** for simulation (e.g. 60 Hz) using an accumulator in the shell; render with
  interpolation if needed. `core` never reads a clock.
- Variable `dt` only for purely cosmetic animation in the renderer.
- Input is sampled per frame, translated into `Event`s, and fed before the ticks for that frame.

## Shell responsibilities

| Shell | Owns | Talks to core via |
|-------|------|-------------------|
| `crates/web` (wasm-bindgen) | the `State` handle, effect queue | `#[wasm_bindgen]` methods taking/returning serde values or typed arrays |
| `web/` (TypeScript) | DOM, three.js scene, input, audio, UI framework | the wasm module |
| `crates/native` (macroquad/bevy) | window, input, rendering, audio | direct Rust calls |
| Tauri / Android wrappers | packaging | reuse `web/` or `native` |

The TypeScript side should *mirror* core enums as discriminated unions (`{ kind: "Playing", score }`)
— generate them with `tsify` where practical, so the boundary stays typed.

## Choosing a stack per experiment

| Need | Choose |
|------|--------|
| 2D, quick prototype, native + web from one codebase | `core` + `macroquad` native shell (also builds to wasm) |
| 2D pixel art in the browser, single screen | `core` → wasm + TypeScript + Canvas 2D at native resolution, integer upscaling (see `experiments/air-pocket`) |
| 3D in the browser, rich UI/menus | `core` → wasm + TypeScript + three.js; React (react-three-fiber) or Vue (TresJS) for UI |
| Logic-light web toy | TypeScript only is fine — still keep a pure `update` function |
| Large 2D/3D game with many systems, native first | `bevy` |
| Heavy editor/scene work, artists involved | Godot 4 with Rust via `godot` (gdext) crate, core stays a plain crate |
| Desktop/mobile app wrapping a web game | Tauri v2 around `web/` |

## Evolving an experiment

1. **Slice vertically**: one feature from event → rule → render → test, end to end.
2. **Grow the enum, not the flags**: new mode? new `Phase` variant. New interaction? new `Event`.
3. **Refactor freely in core** — tests keep you safe; shells are thin and cheap to adjust.
4. **Log decisions** in the experiment README (`## Decisions`, dated one-liners).
5. **Extract** a shared crate only after the third experiment wants it.
