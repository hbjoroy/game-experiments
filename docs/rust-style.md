# Rust style guide

Idiomatic, modern (edition 2024) Rust with a functional bias. The goal is code that is easy to
reason about and easy to change: values in, values out.

## 1. Minimise `mut`

Default to immutable bindings and owned values that are transformed and returned.

```rust
// Prefer: consume and return a new value
pub fn step(world: World, dt: f32) -> World {
    World {
        bodies: world.bodies.into_iter().map(|b| b.integrate(dt)).collect(),
        tick: world.tick + 1,
        ..world
    }
}

// Avoid in core logic
pub fn step(world: &mut World, dt: f32) {
    for b in &mut world.bodies { b.integrate_in_place(dt); }
    world.tick += 1;
}
```

Moving a `Vec` into a function and collecting a new one is cheap (often reuses the allocation via
in-place `collect` specialisation). Don't fear it; measure before optimising.

`mut` is acceptable:

- at the **imperative shell**: the frame loop, a wasm-bindgen handle, a renderer, I/O buffers;
- for a **builder or accumulator in a short, local scope** where a fold would be less readable;
- in **measured hot paths** — leave a comment `// perf: mut for <reason>, measured <how>`.

When using `mut` in the shell, keep it to *one* reassignment of the whole state:

```rust
self.state = core::update(std::mem::take(&mut self.state), event);
```

## 2. Loops → iterators, folds and recursion

| Imperative habit | Functional replacement |
|------------------|------------------------|
| `for` + `push` | `map` / `filter` / `filter_map` / `flat_map` + `collect` |
| accumulator variable | `fold`, `try_fold`, `sum`, `product`, `reduce` |
| running state over a sequence | `scan` |
| `while` with a cursor | `std::iter::successors`, `std::iter::from_fn` (closure state is local), recursion |
| early exit | `find`, `find_map`, `any`, `all`, `position`, `try_fold` with `ControlFlow` |
| index juggling | `zip`, `enumerate`, `windows`, `chunks`, `rev` |

### About tail recursion

Rust does **not guarantee tail-call optimisation** on stable (the `become` keyword is still
unstable). LLVM often optimises self tail calls in release builds, but not in debug builds, and
the wasm target may not. Therefore:

- Recursion is welcome when the **depth is bounded and small** (tree walks, grammar parsing,
  game trees with a depth limit, state machines with a few hops).
- For **unbounded iteration** (game loops, simulations over N ticks, flood fills over large
  maps) express the tail-recursive idea as `fold` / `try_fold` / `successors` — they are the
  stack-safe equivalent of a tail-recursive loop.

```rust
// Tail-recursive in spirit, stack-safe in practice
pub fn simulate(world: World, ticks: u32, dt: f32) -> World {
    (0..ticks).fold(world, |w, _| step(w, dt))
}

// Bounded recursion is fine
fn depth(node: &Node) -> usize {
    match node {
        Node::Leaf => 0,
        Node::Branch(l, r) => 1 + depth(l).max(depth(r)),
    }
}
```

## 3. Enums are the main modelling tool

Use enums (sum types / tagged unions) for anything that is "one of":

```rust
pub enum Phase {
    Title,
    Playing { level: LevelId, score: u32 },
    Paused { resume_to: Box<Phase> },
    GameOver { final_score: u32 },
}

pub enum Event { Tick { dt: f32 }, Input(Input), Loaded(LevelData) }

pub enum Effect { PlaySound(SoundId), SaveProgress(Save), Vibrate { ms: u32 } }
```

- Put data **inside** variants instead of beside them; no `is_paused: bool` + `score: Option<u32>`.
- Match exhaustively; avoid `_ =>` on your own enums so adding a variant forces you to visit every site.
- Newtypes for identifiers and units: `struct EntityId(u32)`, `struct Meters(f32)`.
- Typestate (generic marker types) when an API must enforce order at compile time.
- Use `#[non_exhaustive]` only on enums that cross a crate boundary to *other* projects — not internally.

## 4. Errors

- `core`: `thiserror` enums, `Result<T, CoreError>`, `?` everywhere. No `unwrap`/`expect`/`panic!` outside tests.
- Shells / tools: `anyhow` is fine for binaries.
- Prefer `Option`/`Result` combinators (`map`, `and_then`, `ok_or`, `unwrap_or_default`) over nested `match`/`if let`; use `let ... else` for early returns.

## 5. Data and ownership

- Derive the cheap things: `Debug, Clone, PartialEq` (and `Copy`, `Eq`, `Hash`, `Default` when meaningful), `serde` when the type crosses a boundary or is saved.
- Small values: `Copy` and pass by value. Larger state: pass by value and return it (move semantics), or borrow `&` for read-only queries.
- When states must be kept side by side (undo, rewind, AI look-ahead), use persistent collections (`rpds` / `im`) for cheap structural sharing.
- Use `glam` for vectors and matrices; they are `Copy` and work great in pure functions.

## 6. Traits and generics

- Traits for **capabilities at the boundary** (e.g. `trait Renderer`, `trait Storage`), not for modelling closed sets — closed sets are enums.
- Prefer `impl Trait` in argument position and static dispatch; `dyn` at plugin-like seams only.

## 7. Modules and visibility

- One concept per module; `pub(crate)` by default, `pub` only what shells need.
- `core` exposes a small surface: `State`, `Event`, `Effect`, `init`, `update`, and read-only view helpers.

## 8. Tests

- Unit tests next to code (`#[cfg(test)] mod tests`). Pure functions make tests trivial: build a state, apply events, assert.
- Property tests with `proptest` for invariants (score never decreases, entities stay in bounds, update is deterministic for a given seed).
- Snapshot tests with `insta` for complex state when helpful.

## 9. Lints

The template's workspace `[workspace.lints]` forbids `unsafe_code` and enables `clippy::pedantic`
(warn) with a few noisy lints allowed. CI-style checks run with `-D warnings`.
There is no lint against `mut`; reviewers (and Claude) enforce §1 by hand.
