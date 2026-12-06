---
name: game-architecture
description: Design and evolve a game's structure here — functional core / imperative shell, State/Event/Effect enums, phase state machines, fixed timestep, determinism, adding features incrementally. Use when designing a new game's model, adding a mechanic, splitting a growing update function, or deciding between macroquad, bevy, three.js or Godot.
---

# Game architecture

Read `docs/architecture.md` once per session for the full picture. Workflow:

## Designing a model (new game or big feature)

1. Write the **core loop** in one sentence and list the **phases** (title, playing, paused, level-complete…).
2. Sketch, in this order, in `crates/core/src/model.rs`:
   - `enum Phase` — top-level state machine, data inside variants;
   - `struct State { phase, rng, tick, … }` — everything needed to reproduce the game;
   - `enum Event` — every input the world can receive (`Tick { dt }`, player intents, loaded data);
   - `enum Effect` — every request to the outside world (sound, save, vibrate, analytics).
3. Write `update(State, Event) -> (State, Vec<Effect>)` as a `match (phase, event)` that dispatches to
   small pure functions, one per meaningful transition. Explicit no-op arm at the end.
4. Add tests for each transition and a proptest invariant (bounds, conservation, determinism).
5. Only then touch shells.

Present the enums to the user before implementing when the design is non-obvious — they are the cheapest
thing to change.

## Adding a mechanic (iterative evolution)

- Add an `Event` and/or `Effect` variant or a field inside the right `Phase` variant.
- Compile; follow every exhaustiveness error — that is the change list.
- Test in core; then render in the shell; then add the effect handler (sound etc.).
- One mechanic per commit: `<exp>: add <mechanic>`.
- Add a dated line in the README `## Decisions` when the change was a choice, not just work.

## When update grows

- Split by phase: `rules/title.rs`, `rules/playing.rs`, … each `fn(…) -> (State, Vec<Effect>)`.
- Within a phase, split by system: `fn movement(world, dt) -> World`, `fn collisions(world) -> (World, Vec<Effect>)`,
  composed with a fold or a small pipeline.
- Many entities: struct-of-vecs or `hecs`, systems still pure. Need plugins/scheduling/ECS at scale → bevy
  in the shell, keep rules as pure functions (record the decision).
- Need undo/rewind/AI look-ahead: persistent collections (`rpds`/`im`), keep old states.

## Level-based games: prove levels are completable

Pure movement makes a search test cheap: from the start state, explore every input combination with
`step_player` (a `HashSet` of player states), prune deaths, and assert every collectible and the exit is
reachable **and that you can get back from each collectible** (search again from the states touching it).
Reachability alone misses one-way traps — a ledge you can climb onto but not leave alive. It catches unwinnable layouts the moment a map changes. See `every_level_is_completable` and
the `reach_map` debug test in `experiments/air-pocket/crates/core/src/tests.rs`.

Prefer integer pixel positions and a fixed `Tick` (no `dt`) for platformers: exact landings, no float
drift, trivially deterministic.

## Time and determinism

- Shell owns the clock; uses `fixed_steps(carry, frame_dt, STEP, MAX)` from core and sends `Tick { dt: STEP }`.
- Rendering may interpolate and animate cosmetically; nothing cosmetic flows back into core.
- RNG lives in state, seeded at `init`. Same seed + event log ⇒ same game. Log events to reproduce bugs.

## Picking the stack

See the table in `docs/architecture.md` ("Choosing a stack"). Default: core + wasm + three.js for the web,
macroquad for quick native. Record the choice in the README.
