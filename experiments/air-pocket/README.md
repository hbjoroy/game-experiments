# Air Pocket

> A single-screen platformer in the spirit of *Manic Miner* (1983): grab every crystal in the
> cavern, then reach the lift before your air runs out. Six caverns, original art and levels.
> The third one starts as pixels and unfolds into 3D; in the fourth the camera turns as you climb; the fifth
> rolls itself up into a tower that you walk round; the sixth goes down into a mine two screens deep.

**Status:** prototype · **Targets:** web (Rust → wasm, Canvas 2D and three.js), native (macroquad)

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

Controls: **←/→** or **A/D** move · **Space/↑/W** jump · **↓/S** hop off the front of a catwalk (3D caverns) ·
**Space/Enter** start ·
**1–6** on the title screen start a practice game at that cavern · **M** sound on/off ·
**N** music normal/low/off · **F** fullscreen · **T** on-screen touch controls.
A faint bar in the top-right corner (it brightens on hover) holds the same switches: TOUCH, FULLSCREEN,
SOUND and MUSIC. With TOUCH on, a mouse can also press the on-screen buttons.
Game controllers (Xbox, PlayStation, Switch Pro, most USB/Bluetooth pads): **d-pad or left stick** move ·
**A/B** (Cross/Circle) or **d-pad up** jump · **d-pad or stick down** hop off · **A** or **Start** start. Press a button once so the browser
notices the controller; the title screen then shows controller hints.
Touch (phones, tablets): on-screen buttons appear: **◀ ▶** for the left thumb and **JUMP** for the right.
In the 3D caverns a **DROP** button joins them.
The whole screen counts, not only the buttons. Hold a direction and tap JUMP to jump sideways. SOUND and
MUSIC buttons replace M/N; TOUCH turns the buttons off again. That choice and the music level are remembered.

## Mechanics (inspired by the original, re-tuned for 60 Hz)

| Mechanic | Here | Original, for reference |
|----------|------|-------------------------|
| Cavern | 32×16 tiles of 8 px, one screen (the fifth is 64 wide and joined at the ends, the sixth 28 rows high) | 32×16 cells |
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
| After cavern 6 | victory screen, then another lap with score and lives kept | game loops |

### Furnace Deep: into the screen

The rules stay side-on: left, right and jump work as before, and the picture shows where things are in depth.

| Mechanic | How it works |
|----------|--------------|
| Terraces | each catwalk level sits two tiles further into the screen than the one below. You jump up in front of a catwalk and land inwards on it; walking off an end brings you out again |
| Hop (Down) | off the front of the catwalk you stand on, anywhere along it; counts as a fall from there |
| Guardians and spikes | only touch you when you are at their depth, within a tile |
| Lever and gates | touching any lever opens every gate. Six seconds after you let go they shut; a gate waits for whoever stands in it |
| Dynamite and rubble | touch the crate to carry the charge, walk into rubble to set it. The fuse burns 2.5 s; the blast reaches about four tiles to each side, clears the rubble, and takes guardians and the player with it. The catwalk above is safe |

No new buttons are needed to finish: the hop is a shortcut, and levers, gates and dynamite work by touch.

### Brass Foundry: in time with the band

| Mechanic | How it works |
|----------|--------------|
| Horns | every horn blows on the long beat of the tune (9/8: 2+2+2+**3**), once per bar of 1.65 s. Whoever stands on one is thrown up two levels, 51 px. The direction held at that moment is the direction of the throw. For half a second before, the horn swells and glows, so it also works with the sound off |
| Crane | a bucket that goes back and forth over the molten brass on a fixed route, with a stop at each end. It carries you like a conveyor and can be jumped onto from both ledges |
| Molten brass | deadly, at any depth: it fills the ground between the terraces |
| Gate | one, on the top level, open for six seconds. From the lever by horn it takes half of that, whenever in the bar you let go |

The horns are the only way to the top level (three crystals, the gate and the lift). They never hurt by themselves, but they
do throw you into a moth if one happens to be there.

### Malachite Shaft: round the tower

| Mechanic | How it works |
|----------|--------------|
| Round cavern | 64 tiles, joined at the ends: walk on in one direction and you are back where you began. Catwalks, guardians, the cart and the cord all pass the joint. The player stays in the middle of the picture and the tower turns, so left is still left. The map at the top shows all of it, unrolled |
| Plunger and cord | walk into the box and a spark runs along the cord to five powder barrels, one after the other, up and round the tower |
| Powder barrels | the first goes off 1.5 to 3.1 s after the push, then one every 1.6 s: on the beat of the tune, with three ticks to count each one in. The blast is that of the dynamite, about four tiles to each side, and takes guardians and the player with it. The catwalks above and below are safe |
| Frozen crystals | five of the ten are in blocks of ice. Each block stands beside a barrel, and only a blast breaks it |
| Ore cart | goes round the foot of the tower, always to the left. Its bell rings and its lamp shows before it comes round the corner. Touching it is deadly; jump over it |

The barrels can be set off first or last: the automatic player finishes both ways.

### Hammer Hall: down into the mine

| Mechanic | How it works |
|----------|--------------|
| Tall cavern | 28 rows: a machine hall on top of its coal mine. It opens with all of it in the picture, then the camera dives in to the player and follows up and down. A map at the side shows the whole mine |
| Man engine | two rods with steps, side by side in the shaft, as in the mines of the Harz from the 1830s. One goes up three tiles while the other goes down; then both stand still for a second. Stay on a step and it takes you back; step across at every stop and you keep going the same way. Arrows on the steps show where each goes next: gold up, blue down. It never hurts by itself |
| Steam hammers | four, in two pairs. Each strikes once in a bar of 1.9 s, on its own beat, and the floor under it glows red for half a second before. There is a safe spot between the two of a pair |
| Belts and lever | the conveyors of Belt Junction, with coal on them. Two belts run against you on the way to a crystal, one of them under a roof too low to jump; the lever turns both round for six seconds after you let go |

Everything keeps time with the tune: a hammer on every beat, the man engine sets off on the third.

## Structure

- `crates/core` — pure rules, no platform deps
  - `model.rs` — types and tuning constants (`Phase`, `Run`, `Cavern`, `Player`, `Motion`, `Tile`, `Event`, `Effect`)
  - `level.rs` — text-map format and parser (`LevelError` for bad maps)
  - `levels.rs` — the six caverns
  - `physics.rs` — movement, landing, conveyors, crumbling, guardians, collisions, depth,
    horns, the crane, the man engine, steam hammers, the joint of a round cavern
  - `devices.rs` — levers, gates, belts that turn, dynamite, rubble, powder barrels
  - `rules.rs` — the phase state machine: `update(State, Event) -> (State, Vec<Effect>)`
  - `view.rs` — serialisable `View` for renderers (tile codes, sprites, HUD values)
  - `tests.rs` — behaviour tests, property tests, a reachability search over every level, and an
    automatic player that finishes the 3D caverns under the full rules
- `crates/web` — wasm-bindgen `Game` handle (`input`, `confirm`, `warp`, `advance`, `view`)
- `crates/native` — macroquad shell drawing the same `View` with simple shapes
- `web/` — Vite + strict TypeScript: Canvas 2D renderer at 256×192, pixel sprites, 3×5 bitmap font,
  WebAudio beeper effects, keyboard + touch input, hi-score in `localStorage`
  - `src/deep/` — the 3D caverns, a separate download: `stage.ts` (camera, light, the unfolding, glow),
    `cave.ts` (rock and ironwork built from the tile map), `props.ts` (crystals, levers, gates, dynamite,
    lift), `foundry.ts` (horns, crane), `powder.ts` (barrels, cord, ice), `actors.ts` (miner, guardians), `sparks.ts`, `look.ts` (materials, lava), `hud.ts`,
    `guide.ts` (where to go with the dynamite, where to stand for a horn, which barrel or step is next), `decor.ts` (lanterns,
    arches, tiles, bridge, rugs)
  - the round cavern: `bend.ts` (rolls the strip up), `tower.ts` (its stone, catwalks and windows), `hall.ts` (what stands
    round it), `chart.ts` (the map, also of the tall one)
  - the tall cavern: `works.ts` (the machine hall and the evening outside), `mine.ts` (rock, coal seams, timber, belts),
    `engine.ts` (the man engine and the steam hammers)
  - `src/tune.ts` — the tunes and their chords; `src/audio.ts` plays them on the beeper, `src/deep/sound.ts` with a band
  - `src/decor.ts` — the pictures behind the pixel caverns, and the borders

### Cultures

Every cavern takes after a place (`Culture` in `level.rs`), which decides its tune and its decoration:

| Cavern | Takes after | Tune | Decoration |
|--------|-------------|------|------------|
| Lantern Gallery | Norway | "Gruvemarsj" (mine march): a horn signal, a broad march, and a fiddle tune with a raised fourth over a drone | a fjord with northern lights and a stave church, Selbu stars |
| Belt Junction | Greece | "Sti stoa" (in the gallery): a sirtaki for bouzouki that starts slow and gets faster as the air runs out | a colonnade over a moonlit bay, olive twigs, amphorae, a meander |
| Furnace Deep | the Arab world | "Fanous" (the lantern): mode hijaz, rhythm maqsum, for oud, darbuka and strings in the modern band | brass lanterns, horseshoe arches, star tiles |
| Brass Foundry | the Balkans | "Truba" (the trumpet): a brass band dance in 9/8, mode hijaz, for two trumpets, small horns, tuba and a big drum | an old stone bridge, a wall of giant horns, woven rugs over the railings, strings of lamps |
| Malachite Shaft | Russia | "Malakhit" (malachite): a deep choir alone, then balalaikas in a dance in D minor, at double speed while the cord burns | green stone with copper arches and chandeliers, carved window frames, flowers painted on black wood, snow over a frozen lake |
| Hammer Hall | Germany | "Fahrkunst" (the man engine): a tune for machines with a pulse that never changes, in the manner of the 1970s; half-way the brass band of the miners joins in. The deeper you are, the duller it gets, until mostly the pulse is left | a brick machine hall with arched windows, green and gold wheels, steam; the skyline of the Ruhr; coal seams, timber and lamps |

A tune is text in `src/tune.ts`: eight-bar parts, one line per bar (`"D: D4 _ F#4 A4 _ F#4"`), and the order they are
played in. A bar of the wrong length or an unknown note stops the game from starting, so the smoke test finds it.

### Adding a cavern

Add a `LevelDef` to `crates/core/src/levels.rs` (legend in `level.rs`), then run `cargo test`.
`space: Space::Flat` gives a pixel cavern, `Space::Terraced { rise, step }` a 3D one, `Space::Round { rise, step }` a tower (its map
is twice as wide), `Space::Tall { rise, step }` one of 28 rows: the web client builds the scenery from the same map (`?quality=high` keeps the glow on slow
machines, for screenshots). Keep to seven lamps per 3D cavern (see Decisions).
`every_level_is_completable` searches every input sequence and fails if any crystal can't be reached
**or can't be left again** (from the crystal you must be able to get back to the start without dying,
so crystals can be collected in any order), or if the lift is unreachable. It lists every problem at
once. It ignores guardians and treats crumbling floors as permanent, so timing still needs a play test.
Other tests check that every gate can be reached from a lever in half the time it stays open, and that every
rubble wall can be blasted. To print the keys the automatic player pressed in caverns 3 to 6:
`cargo test -p air_pocket_core played -- --nocapture`.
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
- 2026-12-23 — **Shared leaderboard** (`services/api`), loaded at run time by `web/src/games.ts` and only on
  games.bjoroy.me. Runs that start in cavern 2 or 3 are practice and are not ranked.
- 2026-12-23 — **Installable app with offline play (PWA)**: `web/public/manifest.json` + icons, and `web/public/sw.js`, registered by `web/src/pwa.ts` in production builds only. Hashed `assets/` are cached first; everything else is network-first with a cache fallback, so a deploy shows up at once and one visit is enough to play offline. The cache is named after the worker's scope because all games share the games.bjoroy.me origin. `sw.js` and `pwa.ts` are identical copies in air-pocket, arcweld and paros: a candidate for `shared/`. Icons are drawn from the game's own miner and crystal sprites.
- 2026-12-28 — **One visit really is enough for offline play**: the first version lost files in two ways. The page sent its list of loaded files once, so anything still downloading then was never cached; and the worker deleted every cached asset missing from that list, which an offline reload sends before most files have been asked for, so it wiped its own cache. Now `pwa.ts` reports every download as it finishes (`PerformanceObserver`), and `sw.js` only drops assets the running build no longer mentions, found by following file names through the page's own scripts and styles. Rejected: a build-time list of every file to download up front, because it needs a build step in each game and would make paros fetch its whole town. `sw.js` and `pwa.ts` are still identical in air-pocket, arcweld and paros.
- 2026-12-29 — **Cavern 3 is where the game turns 3D** (caverns 4 and 5 are to go further). Depth is part of
  the core, but it follows from the map row (`Space::Terraced`), so there is no new direction to steer in and
  the reachability tests still work. Caverns 1 and 2 are untouched.
- 2026-12-29 — **The picture unfolds from the pixels**: the 3D view starts with a flat, straight-on camera
  lined up exactly with the pixel canvas, and in 3.4 s the depth, camera and light open up while you play.
  Skipped with `prefers-reduced-motion`. Without WebGL the cavern is played in the pixel view, which draws
  the new tiles too.
- 2026-12-29 — **three.js for the 3D caverns** (amends the Canvas 2D decision above, which holds for the flat
  ones): 170 kB gzipped, loaded in the background during the title screen. Models, textures and lava are made in
  code: no assets to download, and new caverns get their scenery from the map. On slow devices the glow
  goes first, then the resolution.
- 2026-12-29 — **`@fontsource/saira-condensed`** for the 3D score panel: narrow, technical, readable at small
  sizes. Bundled so that it works offline.
- 2026-12-29 — **Same tune, new band**: the modern sound plays "Shift Change" note for note with drums, bass,
  pads and echo around it, and takes over from the beeper as the cavern unfolds. The cues keep their shapes
  (the jump still follows its arc). Synthesised in WebAudio, like the beeper.
- 2026-12-29 — **New obstacles work by touch**, not with an action button, to keep the game at three controls.
  Gates stay open twice as long as the slowest route needs; difficulty is to be tuned after play-testing.
- 2026-12-29 — **Every surface colour is checked before the glow** (`guardColors` in `deep/look.ts`): one pixel
  without a valid colour is enough for the glow to turn the whole screen white for a frame. It came from bump
  maps on thin cables, so thin metal has none.
- 2026-12-29 — `[profile.test] opt-level = 2`: the automatic player searches many states, minutes in a
  debug build and under a second like this.
- 2026-12-29 — **Music level: normal, low, off** (N or MUSIC, remembered). Play-testing: the tune was too loud next
  to the effects, so normal is now half of what it was, and low is under half of that.
- 2026-12-29 — **Dynamite explains itself**: play-testing showed that the charge was picked up without knowing what
  it was for (on a phone the rubble is off screen at that point). Now a marker points at what to do next
  (`deep/guide.ts`: carry it to the rubble, or fetch it if you came to the rubble first, or run), the crate says TNT,
  a sign hangs over the rubble, the danger zone lights up, and the fuse shows as a bar. The spoken-out hint stays
  until the first rubble is gone; after that the marker is enough.
- 2026-12-29 — **A place for every cavern**: its own tune and decoration, from Norway by way of Greece to the Arab
  world (play-testing: the one tune was repetitive enough to be switched off). The tunes replace "Shift Change",
  are original, and take 80 to 115 s before they repeat instead of 14; a new try goes on with the next part
  instead of starting over. The hints are craft, buildings and dance music, not flags or religious signs.
  Decoration is darker than anything that matters for play.
- 2026-12-29 — **A second voice and a drum for the beeper**: dances need a beat to be heard.
  The tune still plays as plain square waves.
- 2026-12-29 — **March and sirtaki**: after play-testing, the Norwegian tune went from a halling to a march in the
  spirit of the old regimental marches, with the fiddle kept for the middle part, and the Greek one from a
  kalamatianos to a sirtaki. Both are original: the famous examples are still under copyright, so only the genre
  is borrowed. The sirtaki's quickening follows the air supply, so it doubles as a warning.

- 2026-12-29 — **Cavern 4, Brass Foundry**: goes one step further into 3D (the camera swings up to 34° to the side as
  you climb, not with `prefers-reduced-motion`) with the same controls: left on the screen stays left.
- 2026-12-29 — **The tune follows the cavern, not the other way round**: horns and crane are pure functions of the
  cavern's tick (`Breath::at`, `Crane::x_at`), and the tune is placed on the same clock (`Clocked` in `tune.ts`),
  so the beat you hear is the blow you get, also after a pause or a new try, and the rules need no audio.
- 2026-12-29 — **Horns are not a rhythm test**: it is enough to stand on one and wait, at most a bar, and they swell for
  half a second first. They are the only way to the top, so tests prove that every crystal can be fetched and brought
  back with them, and that the gate is made in half its time by horn and not at all without.
- 2026-12-29 — **Half steps**: ledges four rows above the next one down. You can walk off or drop from them safely, but
  not jump back up: that makes the horns worth using without making them a trap.
- 2026-12-29 — **Hints come from the first time you need them**: "Stand here" over the nearest horn until one has
  thrown you, then how to steer. Lessons are remembered by what they say, so each cavern can have its own.
- 2026-12-29 — **Guardians leave you time at everything you need**: play-testing Brass Foundry, the rockling in the lower
  right paced to and fro over a crystal, and the only place to wait was the horn, which throws you away. The automatic
  player managed, people could not. It now guards the way in, below a ledge you can watch it from, and the spikes there
  are gone. New test: every crystal, lever and horn in every cavern gets a quiet stretch with room to stand beside it.

- 2026-12-29 — **Cavern 5, Malachite Shaft**: the catwalks run into the screen by going round. The rules know only a
  strip whose ends meet (`Space::Round`), so left, right and jump work as everywhere else, and one search still proves
  that every crystal can be fetched.
- 2026-12-29 — **Rolled up on the graphics card**: the tower is built, lit and shadowed as a flat strip, and the last step
  of the vertex shader bends it (`bend.ts` adds that to the materials of three.js, and stops the game if a new
  version of three.js has nothing to add it to). So the same light and models serve every cavern, and the strip can
  be seen rolling up. Things are cut into sectors that move to the side they are nearest to.
- 2026-12-29 — **The barrels keep time with the tune**: like the horns, both follow the cavern's tick. The first barrel
  waits for the start of a bar, so the wait is never quite the same but the count-in always is.
- 2026-12-29 — **Frozen crystals: five, one per barrel**: the plan had four, which left a barrel with nothing to do.
- 2026-12-29 — **Seven lamps in every 3D cavern**: shaders depend on the number of lamps. An eighth made the browser build
  nearly all of them again at the entrance (1.9 s instead of 0.8 s without a graphics card), so the tower does without
  the second glow. Dead guardians go out of sight with their lamps on for the same reason.
- 2026-12-29 — **What the graphics card drew, it can lose**: phones take graphics memory back from pages out of sight. The
  malachite and the reflections are drawn on the card, so the cavern is built anew when it comes back.

- 2026-12-29 — **Cavern 6, Hammer Hall**: up and down instead of round. The rules know only that this map has more rows
  (`Space::Tall`), so the same search proves it can be done, and the pixel view and the native shell simply scroll.
- 2026-12-29 — **The man engine is a pair of ledges that move** (`Engine::steps` gives them for any tick), like the bucket of
  Brass Foundry but upwards: it carries whoever stands on it, catches whoever it rises under, and landing on it is never
  fatal. A test rides it with every input at every moment and nobody dies.
- 2026-12-29 — **A hint only when it is the right thing to do**: "Step across" appears once you have been carried and your
  step is about to go back, not as soon as you stand on one, and never where the other rod has no step.
- 2026-12-29 — **One lamp that goes along**: with three moths there is only one of the seven left for the scene, so it stays
  with the player, and the light of the mine's own lamps is painted onto the rock when it is built.
- 2026-12-29 — **The opening shot gives way**: whoever starts walking at once gets the camera at once. With
  `prefers-reduced-motion` there is no dive.

## Ideas / next steps

- Hammer Hall after play-testing: speed of the man engine, how dark the bottom is, how dull the music gets there.
- Gates on different timers; a cart to ride.

- Sound and decoration in the native shell (`macroquad::audio`).
- More tile types: keys that move, a light-beam that drains air.
- Touch: optional swipe-up-to-jump, vibration on death (`navigator.vibrate`).
- Pause (`Phase::Paused(Run)`), level timer stats, cavern select once cleared.
- Pixel-perfect guardian collision from sprite masks; sprites shared between web and native.
- More caverns, then a level editor writing the text-map format.
