---
name: rust-functional-style
description: House Rust style for this repo — edition 2024, functional and expression-oriented, minimal `mut`, enums as union types, folds instead of loops, pure functions. Use whenever writing, refactoring or reviewing Rust code here.
---

# Rust functional style

Full guide with rationale: `docs/rust-style.md`. This is the working checklist.

## While writing

- **Signature first**: can it be `fn(T, …) -> T` (consume and return) or `fn(&T) -> U` (query)?
  Avoid `&mut T` parameters in `core`.
- **No `let mut` in core rules.** Reach for, in order:
  1. struct update syntax `Round { score, ..round }`;
  2. iterator adaptors + `collect`;
  3. `fold` / `try_fold` / `scan` / `iter::successors` (the stack-safe form of tail recursion);
  4. direct recursion, **only when depth is bounded** (Rust has no guaranteed TCO; `become` is unstable);
  5. a scoped `let mut` with a comment why, as the last resort.
- **Shell code** may hold one mutable handle; mutate by whole-value replacement:
  `self.state = update(std::mem::take(&mut self.state), event)`.
- **Model with enums**: one-of ⇒ enum with data in variants; never `bool` + `Option` combos.
  Newtypes for ids and units. Exhaustive `match`; no `_ =>` on our own enums.
- **Errors**: `thiserror` enums + `?` in core; `anyhow` in binaries. No `unwrap`/`expect` outside tests.
- **Combinators**: `map`, `and_then`, `filter`, `then_some`, `map_or`, `let … else`, `matches!`.
- **Randomness and time are inputs**: an `Rng` value in state (pure `next(self) -> (T, Self)`), `dt` in events.
- **Derives**: `Debug, Clone, PartialEq` always; `Copy` for small values; `serde` for boundary/save types.
- **Edition 2024 features** are welcome: let chains (`if let Some(x) = a && x > 3`), `async` closures,
  `impl Trait` in more positions, RPIT lifetime capture rules.

## Patterns

```rust
// Pure RNG threading
let (x, rng) = rng.range_f32(-1.0, 1.0);
let (y, rng) = rng.range_f32(-1.0, 1.0);

// Batch events with effects
events.into_iter().fold((state, Vec::new()), |(s, fx), e| {
    let (s, new) = update(s, e);
    (s, fx.into_iter().chain(new).collect())
})

// Unbounded "loop until" without mut or deep recursion
std::iter::successors(Some(start), |s| step(s)).take_while(|s| !s.done()).last()

// Early exit with a value
items.iter().try_fold(acc, |acc, it| if bad(it) { ControlFlow::Break(acc) } else { ControlFlow::Continue(add(acc, it)) })
```

## When reviewing

Flag, in priority order: `&mut` in core APIs → `let mut` in rules → bool/option flags that should be an
enum → `_ =>` on own enums → `unwrap` outside tests → `for` loops that are a `map`/`fold` → I/O, clock or
global state reaching into core.

## Before finishing

`cargo fmt --all && cargo clippy --workspace --all-targets -- -D warnings && cargo test --workspace`
(or the `check` skill). Clippy pedantic is on; fix, don't `#[allow]`, unless it's a documented game-numeric cast.
