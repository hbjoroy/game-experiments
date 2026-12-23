# Game Experiments

A collection of independent game experiments. Each experiment lives in `experiments/<name>/`,
is self-contained, and can be built, run and thrown away on its own.

## Non-negotiables

- **Rust, edition 2024, latest stable toolchain** (`rust-toolchain.toml` at the root). Never downgrade the edition.
- **Functional style, minimal `mut`.** Prefer expressions, iterator chains, folds, enums and
  pure functions `fn(State, Input) -> State`. `mut` is allowed only at the imperative shell
  (render loop, I/O, FFI handles) or in a tightly scoped local where it is clearly simpler —
  never in game rules. See `docs/rust-style.md` and the `rust-functional-style` skill.
- **Functional core, imperative shell.** Game rules live in a pure `core` crate with no I/O,
  no rendering, no clock, no global RNG. Platform shells (web, native, Android) adapt it.
  See `docs/architecture.md` and the `game-architecture` skill.
- **Make illegal states unrepresentable.** Model states, events and effects as enums
  ("union types"); match exhaustively; avoid `bool` flags and `Option` soup.
- **Trusted libraries over hand-rolling**, but keep the dependency list short and justified.
  Approved list: `docs/libraries.md`. Adding something not on it: say why in the experiment README.
- **Each experiment is independent.** No cross-experiment imports. If something is worth
  sharing, copy it first; promote to `shared/` only after the third copy (rule of three).

## Repository layout

```
CLAUDE.md                 this file — read first
docs/                     architecture, style, libraries, platform notes
.claude/skills/           task playbooks (new experiment, web/wasm, native, assets, checks)
templates/rust-game/      the scaffold copied by scripts/new-experiment.sh (must always build)
scripts/                  repo tooling (new-experiment.sh, check.sh)
site/                     games.bjoroy.me: catalogue, nginx image, Helm chart, deploy tooling
services/api/             the shared backend at games.bjoroy.me/api/: sign-in, gamer tags, leaderboards
experiments/<name>/       one game experiment each, see experiments/README.md
```

Standard experiment layout (from the template):

```
experiments/<name>/
  README.md               goal, how to run, decisions log, status
  Cargo.toml              own workspace: shared lints + dependency versions
  crates/core/            pure game rules (state, events, update, tests) — no platform deps
  crates/web/             wasm-bindgen shell exposing core to TypeScript   (optional)
  crates/native/          desktop/mobile shell, e.g. macroquad or bevy     (optional)
  web/                    Vite + TypeScript client (three.js / React / Vue) (optional)
  assets/                 source (.blend) and exported (.glb, .png, .ogg) assets
```

## Workflow

1. New experiment → use the `new-experiment` skill (wraps `scripts/new-experiment.sh`).
2. Start every feature in `core` with a test, then wire it into a shell.
3. Before committing → run the `check` skill (`scripts/check.sh experiments/<name>`):
   `cargo fmt --check`, `cargo clippy -D warnings`, `cargo test`, wasm build, and `npm run build`
   / typecheck when a `web/` exists.
4. Keep the experiment's `README.md` "Decisions" section current — short dated entries on
   why a library, architecture or target was chosen. This is how experiments evolve safely.
5. Register the experiment in `experiments/README.md`.
6. To publish a web game on https://games.bjoroy.me → the `publish-game` skill (add it to `site/games.json`;
   merging to `main` builds the image and deploys it via ArgoCD, with no further steps).

## Commands (inside an experiment)

```bash
cargo test --workspace                                   # core logic
cargo clippy --workspace --all-targets -- -D warnings
cargo run -p <name>_native                               # native shell, if present
npm install && npm run dev                               # web client (root package.json forwards to web/)
```

## Skills index

| Skill | Use when |
|-------|----------|
| `new-experiment` | Starting a new game/experiment |
| `rust-functional-style` | Writing or reviewing any Rust in this repo |
| `game-architecture` | Designing state, events, game loop, adding features, evolving a design |
| `web-client` | Rust→WASM, TypeScript, three.js, React/Vue clients |
| `native-targets` | Windows, Linux, macOS, Android builds (macroquad, bevy, Tauri) |
| `assets-pipeline` | Blender, Godot, glTF, textures, audio |
| `check` | Before committing; verifying an experiment builds and runs |
| `publish-game` | Putting a web game online at games.bjoroy.me, updating or removing it |

## Branches and sessions

- `main` is the shared base and GitHub's default branch: always buildable, holds every experiment.
- Each Claude session works on its own branch (`claude/...`) created from `main`, usually one
  session per experiment. When a chunk of work is done, merge it into `main` with a pull request
  so the next session starts from it.
- Switching experiments: start a new session and point it at the experiment's README
  ("continue <name>, read its README first"). The README's Decisions and Ideas sections are the
  hand-over notes, so keep them current before ending a session.

## Conventions

- Commit messages: imperative, prefixed with the experiment name, e.g. `orbit: add gravity wells`.
  Repo-wide changes use `repo:`.
- No `unsafe` in game code (`unsafe_code = "forbid"` in the template lints).
- No `unwrap()`/`expect()` in `core` outside tests; return `Result` with `thiserror` enums.
- Determinism: randomness comes from a seeded RNG passed in or stored in state; time comes in as an input (`dt`).
- TypeScript: `strict: true`, no `any`, prefer `readonly` and discriminated unions mirroring Rust enums.
