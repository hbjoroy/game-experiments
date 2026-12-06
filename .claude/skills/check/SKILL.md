---
name: check
description: Run the quality gate for an experiment or the template — rustfmt, clippy (host + wasm32, -D warnings), cargo test, and the web build (wasm-pack, tsc, vite). Use before every commit, after scaffolding, or when the user asks to verify/build/test an experiment.
---

# Check

```bash
scripts/check.sh experiments/<name>           # full gate
scripts/check.sh experiments/<name> --quick   # skip web build
scripts/check.sh templates/rust-game          # after changing the template
```

What it runs (in order, stops at first failure):

1. `cargo fmt --all -- --check` — on failure run `cargo fmt --all` and re-check.
2. `cargo clippy --workspace --all-targets -- -D warnings`
3. `cargo test --workspace`
4. `cargo clippy` for `*_core` and `*_web` with `--target wasm32-unknown-unknown` — catches
   accidental platform deps in core.
5. If `web/` exists and `wasm-pack` is installed: `npm ci` (first time) and `npm run build`
   (wasm-pack → `tsc --noEmit` → `vite build`). Missing wasm-pack is a warning, not a pass — mention it.

## Seeing it run

- Web: `npm run build && npx vite preview --port 4173` in the background, then a short Playwright script
  (`require('playwright')`, `chromium.launch()`, no install needed in cloud sessions): load, wait for canvas,
  press Space, wait 1 s, screenshot (deviceScaleFactor 1 for your own check, 2 if the user will see it),
  and fail on `console` errors / `pageerror`.
- Native: headless environments can only build; say that the window wasn't run.

## Report

State what passed, what was skipped and why (e.g. "wasm-pack not installed — web build not verified").
Never claim a check passed that didn't run.
