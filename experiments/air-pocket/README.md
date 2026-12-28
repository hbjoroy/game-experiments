# Air Pocket

> A single-screen platformer in the spirit of *Manic Miner* (1983): grab every crystal in the
> cavern, then reach the lift before your air runs out. Three caverns, original art and levels.

**Status:** prototype · **Targets:** web (Rust → wasm, Canvas 2D), native (macroquad)

## Goal

Find out how the classic "fixed-arc jump, one screen, collect-then-exit" formula feels with our
functional-core architecture, and build a base that can grow (more caverns, new tile types,
new guardians) without rewrites.

## Play

```bash
npm install && npm run dev               # browser: http://localhost:5173 (runs in web/)
cargo run -p air_pocket_native           # native window
cargo test --workspace                   # rules, incl. "every level is completable"
```

Prerequisites: Rust via [rustup](https://rustup.rs) (on Windows, accept the Visual Studio C++ Build
Tools it offers) and Node.js 22+. The first `npm run dev` compiles the Rust core to wasm, which takes
a minute or two.

Controls: **←/→** or **A/D** move · **Space/↑/W** jump · **Space/Enter** start ·
**1–3** on the title screen start a practice game at that cavern · **M** sound on/off ·
**N** music on/off · **F** fullscreen · **T** on-screen touch controls.
A faint bar in the top-right corner (it brightens on hover) holds the same switches: TOUCH, FULLSCREEN,
SOUND and MUSIC. With TOUCH on, a mouse can also press the on-screen buttons.
Game controllers (Xbox, PlayStation, Switch Pro, most USB/Bluetooth pads): **d-pad or left stick** move ·
**A/B** (Cross/Circle) or **d-pad up** jump · **A** or **Start** start. Press a button once so the browser
notices the controller; the title screen then shows controller hints.
Touch (phones, tablets): on-screen buttons appear: **◀ ▶** for the left thumb and **JUMP** for the right.
The whole screen counts, not only the buttons. Hold a direction and tap JUMP to jump sideways. SOUND and
MUSIC buttons replace M/N; TOUCH turns the buttons off again, and the choice is remembered.

## Mechanics (inspired by the original, re-tuned for 60 Hz)

| Mechanic | Here | Original, for reference |
|----------|------|-------------------------|
| Cavern | 32×16 tiles of 8 px, one screen | 32×16 cells |
| Walk | 1 px per tick | — |
| Jump | fixed 32-tick arc, 26 px high, no steering mid-air | fixed 18-frame arc, ~20 px |
| Fall | 3 px/tick straight down, no steering; walk off ≤ 4 tiles safe, 5 fatal; jump down ≤ 2 tiles below take-off safe, 3 fatal | 4 px/frame, no steering; walk-off fatal after ~40 px; jump-down fatal ~24 px below take-off |
| Floors | one-way (jump up through, land on top) | head-bump checks walls only, so floors appear one-way too |
| Crumbling floor | sinks a pixel row at a time while stood on; gone after 32 ticks | rows shift down one pixel per step while stood on |
| Conveyor | carries you (no speed boost walking with it); pushing against it holds you still | belt adds a phantom move input; no boost; walking against it not confirmed |
| Head bump | hitting a wall overhead ends the jump and starts a fall | same |
| Sound | jump pitch peaks at the top of the arc; falling tone drops as the fall lengthens; silent landing | same shapes (beeper delay ∝ distance from jump top / fall length) |
| Hazards / guardians | touch = death; guardians patrol fixed routes | same |
| Air | counts down every tick; at 0 you die | same |
| Clearing | leftover air is counted into the score, 1 point per unit | 1 point per air unit |
| Death | cavern resets (crystals, air, crumbled floors); score kept | same |
| Lives | 3; extra life every 10,000 points | extra life every 10,000 |
| After cavern 3 | victory screen, then another lap with score and lives kept | game loops |

## Structure

- `crates/core` — pure rules, no platform deps
  - `model.rs` — types and tuning constants (`Phase`, `Run`, `Cavern`, `Player`, `Motion`, `Tile`, `Event`, `Effect`)
  - `level.rs` — text-map format and parser (`LevelError` for bad maps)
  - `levels.rs` — the three caverns
  - `physics.rs` — movement, landing, conveyors, crumbling, guardians, collisions
  - `rules.rs` — the phase state machine: `update(State, Event) -> (State, Vec<Effect>)`
  - `view.rs` — serialisable `View` for renderers (tile codes, sprites, HUD values)
  - `tests.rs` — behaviour tests, property tests, and a reachability search over every level
- `crates/web` — wasm-bindgen `Game` handle (`input`, `confirm`, `warp`, `advance`, `view`)
- `crates/native` — macroquad shell drawing the same `View` with simple shapes
- `web/` — Vite + strict TypeScript: Canvas 2D renderer at 256×192, pixel sprites, 3×5 bitmap font,
  WebAudio beeper effects, keyboard + touch input, hi-score in `localStorage`

### Adding a cavern

Add a `LevelDef` to `crates/core/src/levels.rs` (legend in `level.rs`), then run `cargo test`.
`every_level_is_completable` searches every input sequence and fails if any crystal can't be reached
**or can't be left again** (from the crystal you must be able to get back to the start without dying,
so crystals can be collected in any order), or if the lift is unreachable. It lists every problem at
once. It ignores guardians and treats crumbling floors as permanent, so timing still needs a play test.
To see what is reachable:
`cargo test -p air_pocket_core reach_map -- --ignored --nocapture`.

## Decisions

- 2026-12-06 — Started from `templates/rust-game`.
- 2026-12-06 — Mechanics researched from Wikipedia and the SkoolKit Manic Miner disassembly
  (jump arc, fall speed, air→score, cavern reset on death). Names, art, levels and sounds are original.
- 2026-12-06 — **Canvas 2D instead of three.js** for the web client: a single-screen pixel-art
  platformer gains nothing from 3D, and drawing at native 256×192 with integer upscaling keeps pixels crisp.
- 2026-12-06 — **Integer pixel physics, one `Tick` = 1/60 s, no `dt` in events**: exact, deterministic
  movement and landing (no float drift); the shell's fixed-step accumulator decides how many ticks run.
- 2026-12-06 — **Jump 26 px (vs ~20 in the original)** so floors three tiles apart are reachable with
  a 16 px tall player.
- 2026-12-06 — **One-way floors**: makes vertical routes readable; walls are the only solid tiles.
- 2026-12-06 — `View` uses compact numeric tile codes (512 per frame) instead of tagged enums to keep
  the wasm boundary cheap; everything else crosses as discriminated unions.
- 2026-12-06 — Root `package.json` forwards `npm install` / `npm run dev` to `web/`, so npm works from
  the experiment folder (tripped up a first run on Windows).
- 2026-12-06 — **Beeper sound**: constant-volume square waves, no envelopes (the original fade-out
  blips were too quiet to hear); jump pitch follows the arc, stepped death zap, rising air-count
  ticker, and an original looping tune ("Shift Change") during play. The original game's music is
  deliberately not reused. Audio is resumed on the first key/touch so browsers allow it.
- 2026-12-06 — **No dead ends**: play-testing found the top-left crystal in Lantern Gallery could be
  reached but not left alive. The completability test now also requires a way back to the start from
  every crystal; it flagged traps in all three caverns, fixed with extra ledges and moved spikes.
- 2026-12-06 — **Feel pass** from the disassembly's movement routines: airborne sound is driven by
  the core (`JumpStep`/`FallStep` effects every tick, so a cut-short jump sounds cut short), pitch
  curves match the original's shapes, landing is silent, and crumbling floors sink row by row.
  Physics already matched (no fall steering, head-bump → fall, no conveyor boost) and stays as is.
- 2026-12-06 — **Fall limit matched to the original in tiles** (was: 44 px below the jump's peak):
  `FATAL_DROP = 40` from where a fall starts, and a jump's fall counts from 16 px above take-off
  (`JUMP_FALL_CREDIT`), like the original's part-started fall counter. Walk off 4 tiles safe / 5 fatal;
  jump down 2 safe / 3 fatal. All caverns still pass the completability check.
- 2026-12-06 — **Floors stay one-way**: the original's head-bump only checks walls, so solid floors
  would move us further from it, not closer.
- 2026-12-06 — Practice warp (1–3 on title) added as an `Event::Warp`, useful for play-testing too.
- 2026-12-07 — **Belt Junction's drillbot moved to the middle platform** (cols 21–26, row 12). Play-testing
  found the top-right crystal was a trap: the robot patrolled that ledge under a two-tile ceiling, where
  you can't jump, so you could take the crystal but never get off the ledge. New test
  `walkers_can_be_jumped_over`: every walker needs three clear columns of jump headroom on its patrol.
- 2026-12-09 — **Touch controls for phones**: the whole screen is the controller (strips under ◀, ▶ and
  JUMP, split halfway between the buttons), so fingers never have to cover the game. Multi-touch gives
  direction and jump at once, so sideways jumps work. Portrait puts the buttons below the game; landscape
  puts them in the side margins. Below 2× the game scales by fractions instead of being stuck at 1×,
  and buttons and hints appear only after a touch or on a coarse pointer.
- 2026-12-12 — **Settings bar on every device** (TOUCH, FULLSCREEN, SOUND, MUSIC; keys T, F, M, N): faint
  on desktop until hovered. Input moved from Touch Events to Pointer Events, so a mouse can drive the
  on-screen pad when touch mode is on. The touch choice is saved in `localStorage`; with nothing saved,
  a coarse pointer or the first touch turns it on, but a saved "off" wins. FULLSCREEN is hidden where the
  Fullscreen API is missing (iPhone Safari).
- 2026-12-23 — **Game controllers** via the browser Gamepad API (`web/src/gamepad.ts`): pure `readPad`
  maps the "standard" layout to the same left/right/jump as keys and touch, and the shell polls it once
  per frame (the API has no button events). Several pads count as one. Stick dead zone 0.5. Browsers may
  not treat a controller press as a user gesture, so sound can stay silent until a first key or click.
- 2026-12-23 — **Installable app with offline play (PWA)**: `web/public/manifest.json` + icons, and `web/public/sw.js`, registered by `web/src/pwa.ts` in production builds only. Hashed `assets/` are cached first; everything else is network-first with a cache fallback, so a deploy shows up at once and one visit is enough to play offline. The cache is named after the worker's scope because all games share the games.bjoroy.me origin. `sw.js` and `pwa.ts` are identical copies in air-pocket, arcweld and paros: a candidate for `shared/`. Icons are drawn from the game's own miner and crystal sprites.
- 2026-12-28 — **One visit really is enough for offline play**: the first version lost files in two ways. The page sent its list of loaded files once, so anything still downloading then was never cached; and the worker deleted every cached asset missing from that list, which an offline reload sends before most files have been asked for, so it wiped its own cache. Now `pwa.ts` reports every download as it finishes (`PerformanceObserver`), and `sw.js` only drops assets the running build no longer mentions, found by following file names through the page's own scripts and styles. Rejected: a build-time list of every file to download up front, because it needs a build step in each game and would make paros fetch its whole town. `sw.js` and `pwa.ts` are still identical in air-pocket, arcweld and paros.

## Ideas / next steps

- Sound in the native shell (`macroquad::audio`); more tunes per cavern.
- More tile types: switches that open walls, keys that move, a light-beam that drains air.
- Touch: optional swipe-up-to-jump, vibration on death (`navigator.vibrate`).
- Pause (`Phase::Paused(Run)`), level timer stats, cavern select once cleared.
- Pixel-perfect guardian collision from sprite masks; sprites shared between web and native.
- More caverns, then a level editor writing the text-map format.
