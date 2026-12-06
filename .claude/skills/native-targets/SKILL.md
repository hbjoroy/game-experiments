---
name: native-targets
description: Build experiments as native apps for Windows, Linux, macOS and Android — macroquad shell (template default), bevy, or Tauri v2 wrapping the web client — including cross-compilation and packaging. Use when the user asks for a desktop/mobile build, an .exe/.apk, or wants to switch the native shell to bevy.
---

# Native targets

Core stays unchanged for every target; only the shell differs.

## Option A — macroquad (template default)

`crates/native` — quick 2D/simple 3D, one codebase for desktop, Android, iOS and wasm.

```bash
cargo run -p <name>_native              # desktop, current OS
cargo build -p <name>_native --release
```

- **Windows** from Linux: `rustup target add x86_64-pc-windows-gnu`, install `mingw-w64`, then
  `cargo build -p <name>_native --release --target x86_64-pc-windows-gnu`. On Windows itself use the
  default MSVC toolchain. Hide the console in release: `#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]`.
- **Android**: macroquad's documented path is the `notfl3/cargo-apk` docker image
  (`docker run --rm -v $(pwd):/root/src -w /root/src notfl3/cargo-apk cargo quad-apk build --release`).
  Add `[package.metadata.android]` (package name, label, icons, `assets = "assets/export"`) to the native
  crate. Touch input: `touches()`; treat a tap as `Event::Confirm`.
- Note: macroquad pins its own `glam`; convert at the boundary via arrays (`v.to_array()`), as the template does.

## Option B — bevy

For larger games needing ECS, scheduling, asset hot-reload, PBR, audio, UI. Native-first, wasm possible.

- Replace `crates/native` deps with `bevy = "<latest>"` (check `cargo search bevy`), enable
  `dynamic_linking` feature only for local dev builds.
- Keep the pure core: a bevy `Resource` holds `State`; one system translates input to `Event`s and does
  `*state = update(std::mem::take(&mut *state), event)`; render systems read it. Effects → bevy events.
- If the design moves *into* ECS components, record the decision and keep rule functions pure
  (`fn(&Component, …) -> Component`) so they remain unit-testable.
- Android/iOS: follow bevy's `examples/mobile` setup (`cargo-apk`/`xbuild`), check bevy's current docs.

## Option C — Tauri v2 around the web client

Best when the web client is the primary product and we want installable desktop/mobile apps.

```bash
cd experiments/<name>
npm create tauri-app@latest -- --template vanilla-ts   # or: npm i -D @tauri-apps/cli && npx tauri init
```

Point `frontendDist` to `../web/dist` and `devUrl` to the Vite dev server; `beforeBuildCommand: "npm --prefix web run build"`.
`npx tauri build` (desktop), `npx tauri android init && npx tauri android build` (needs Android SDK/NDK, JDK 17).
Put the Tauri crate in `crates/tauri` so it joins the workspace.

## Choosing

| Want | Pick |
|------|------|
| fastest path to a native window, simple graphics | macroquad |
| big game, many systems, native polish | bevy |
| web client is the game; also ship desktop/mobile | Tauri v2 |
| artists/editor-driven scenes | Godot (see `assets-pipeline`) |

Record the choice and target list in the experiment README.

## Verifying

Cloud sessions are headless Linux: `cargo build`/`clippy` for native crates works; running a window does
not. Say so and verify via tests + build, or use the web build + Playwright for visual checks.
