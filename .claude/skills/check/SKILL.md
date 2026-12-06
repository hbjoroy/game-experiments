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
5. If `web/` exists: `npm ci` (first time) and `npm run build` (wasm-pack from the npm dev dependency →
   `tsc --noEmit` → `vite build`), then `scripts/web-smoke.mjs` loads `web/dist` in headless Chromium,
   presses Space, screenshots and fails on page/console errors.

## Seeing it run

- Web: `node scripts/web-smoke.mjs experiments/<name>/web/dist out.png press:Space down:ArrowRight wait:800 up:ArrowRight`
  — scripted key presses, screenshots (`shot:file.png` mid-run), fails on page/console errors. Look at the
  screenshot (Read tool) before claiming it works.
- Native: headless environments can only build; say that the window wasn't run.

## Report

State what passed, what was skipped and why (e.g. "wasm-pack not installed — web build not verified").
Never claim a check passed that didn't run.
