# template-game

> One-line pitch of the experiment.

**Status:** prototype · **Targets:** web (wasm + three.js), native (macroquad)

## Goal

What question does this experiment answer? What does "done" look like?

## Run

```bash
cargo test --workspace                 # rules
cargo run -p template_game_native      # native window (WASD/arrows, SPACE)
npm install && npm run dev             # browser (forwards to web/)
```

## Structure

- `crates/core` — pure rules: `init`, `update(State, Event) -> (State, Vec<Effect>)`
- `crates/web` — wasm-bindgen handle used by `web/src/main.ts`
- `crates/native` — macroquad shell
- `web/` — Vite + TypeScript + three.js client
- `assets/source` (.blend, .xcf …) → `assets/export` (.glb, .png, .ogg)

## Decisions

- YYYY-MM-DD — Started from `templates/rust-game`.

## Ideas / next steps

- …
