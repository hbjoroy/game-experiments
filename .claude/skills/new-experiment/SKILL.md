---
name: new-experiment
description: Scaffold a new game experiment in this repo (Rust core + optional wasm/TypeScript/three.js web client + optional macroquad native shell). Use when the user wants to start a new game, prototype or experiment, or asks "create a new experiment/game".
---

# New experiment

## 1. Clarify (briefly, only what changes the scaffold)

Ask or infer from the request:

- **Name** — kebab-case, e.g. `orbit-golf`.
- **Targets** — web (default), native desktop, Android, Godot? → see "Choosing a stack" in `docs/architecture.md`.
- **Client flavour for web** — plain TS + three.js (template default), React (+ react-three-fiber), Vue (+ TresJS), or 2D canvas.
- **The core loop** in one sentence — what the player does every few seconds.

Don't block on details; pick sensible defaults, state them, and record them under `## Decisions`.

## 2. Scaffold

```bash
scripts/new-experiment.sh <name> [--no-web] [--no-native] --summary "<one line>"
```

This copies `templates/rust-game`, renames `template_game` → `<snake_name>`, runs `cargo fmt`,
creates a lockfile and appends a row to `experiments/README.md`.

Variants:

- **Godot experiment**: scaffold with `--no-web --no-native`, then follow the `assets-pipeline` skill
  (Godot section) to add a `godot/` project and a gdext crate that depends on `<name>_core`.
- **bevy instead of macroquad**: scaffold with `--no-native`, then follow `native-targets` (bevy section).
- **React/Vue client**: scaffold normally, then follow `web-client` to convert `web/`.
- **TypeScript-only toy**: still scaffold (keeps README/decisions conventions); you may delete `crates/`
  and keep a pure `update(state, event)` in `web/src/core/`. Record why.

## 3. Replace the demo with the real game — core first

The template ships a tiny "collect the pickups" demo. Replace it incrementally:

1. Rewrite `crates/core/src/model.rs`: `State`, `Phase`, `Event`, `Effect` for the new game.
   Use the `game-architecture` and `rust-functional-style` skills.
2. Rewrite `crates/core/src/rules.rs` with tests first (unit + one `proptest` invariant).
3. Let the compiler guide the shells: fix `crates/web`, `web/src/types.ts`, `web/src/scene.ts`,
   `crates/native/src/main.rs`.
4. Fill in the experiment `README.md`: pitch, goal, run instructions, decisions.

## 4. Verify and commit

Run the `check` skill (`scripts/check.sh experiments/<name>`). Commit as `<name>: scaffold from template`.

## Keep the template healthy

If you improve something that every future experiment should get, change `templates/rust-game` too
and run `scripts/check.sh templates/rust-game`. The template must always build and pass its tests.
