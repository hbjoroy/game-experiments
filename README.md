# game-experiments

Independent game experiments, mostly in Rust (edition 2024) with a pure functional core, shipped to the web
(WASM + TypeScript + three.js, optionally React/Vue) and natively (macroquad, bevy, Tauri, Godot).

- **Start here:** [`CLAUDE.md`](CLAUDE.md) — conventions and workflow (for humans and Claude alike).
- **Architecture:** [`docs/architecture.md`](docs/architecture.md) · **Style:** [`docs/rust-style.md`](docs/rust-style.md) · **Libraries:** [`docs/libraries.md`](docs/libraries.md)
- **Skills (playbooks for Claude):** [`.claude/skills/`](.claude/skills)
- **Experiments:** [`experiments/`](experiments/README.md)
- **Play online:** https://games.bjoroy.me — published from [`site/`](site/README.md) via ArgoCD

```bash
scripts/new-experiment.sh orbit-golf --summary "Mini golf with gravity wells"
scripts/check.sh experiments/orbit-golf
```

## Prerequisites

- Rust via rustup (toolchain pinned by `rust-toolchain.toml`, includes the `wasm32-unknown-unknown` target)
- Node.js 22+ and npm
- Optional: Blender, Godot 4, Android SDK/NDK, Docker (macroquad Android builds)
