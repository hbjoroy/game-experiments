# Approved libraries

Well-known, maintained, widely used. Pin versions in each experiment's `[workspace.dependencies]`
and let `cargo update` / `npm update` move them deliberately. Check for the latest version when
starting an experiment (`cargo search <crate>`, `npm view <pkg> version`).

## Rust — core (platform-independent)

| Crate | Use |
|-------|-----|
| `serde` (+ `serde_json`, `ron`) | (de)serialisation of state, saves, level data |
| `glam` | vectors, matrices, quaternions (`serde` feature) |
| `rand` + `rand_chacha` | deterministic, seedable RNG stored in state |
| `thiserror` | error enums in libraries |
| `rpds` / `im` | persistent (immutable) collections for undo/rewind/look-ahead |
| `itertools` | extra iterator adaptors |
| `hecs` | minimal ECS when a full engine is overkill |
| `proptest`, `insta` | property and snapshot tests (dev-dependencies) |

## Rust — shells

| Crate | Use |
|-------|-----|
| `macroquad` | simple 2D/3D, native + wasm + Android from one codebase |
| `bevy` | full engine / ECS, native-first, also wasm |
| `wgpu`, `winit` | custom renderer when engines get in the way |
| `wasm-bindgen`, `js-sys`, `web-sys` | Rust ↔ JS boundary |
| `serde-wasm-bindgen`, `tsify` | pass structured data to TS with generated types |
| `console_error_panic_hook` | readable panics in the browser console |
| `kira` | audio (native) |
| `anyhow` | errors in binaries/tools |
| `godot` (gdext) | Rust in Godot 4 |
| `tauri` (v2) | desktop + mobile wrapper around a web client |

## Rust — servers

| Crate | Use |
|-------|-----|
| `axum`, `tower-http`, `tokio` | HTTP server |
| `sqlx` | Postgres with plain SQL and embedded migrations |
| `openidconnect` | sign-in with Authentik |
| `tracing`, `tracing-subscriber` | logs |

## Web (TypeScript)

| Package | Use |
|---------|-----|
| `vite`, `typescript` | build/dev server, strict TS |
| `vite-plugin-wasm` (optional) | import wasm without wasm-pack's `web` target |
| `three` (+ `@types/three`) | 3D rendering — "three.js" |
| `@react-three/fiber`, `@react-three/drei` | three.js in React |
| `@tresjs/core`, `@tresjs/cientos` | three.js in Vue |
| `react` / `vue` | UI, menus, HUD |
| `zustand` / `pinia` | client UI state (game state stays in core) |
| `howler` | web audio |
| `vitest`, `@playwright/test` | tests, browser smoke tests |

## Tools

| Tool | Use |
|------|-----|
| `wasm-pack` | build `crates/web` into an npm-style package for Vite |
| `trunk` | Rust-only web apps (no TS) |
| `cargo-ndk`, `cargo-apk`/`xbuild` | Android builds |
| Blender (headless `blender -b -P script.py`) | modelling, glTF export |
| Godot 4 | scenes/editor-heavy experiments |
| `gltf-transform` (npm) | optimise .glb (draco/meshopt, texture compression) |
