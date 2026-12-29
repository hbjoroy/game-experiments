# Arcweld

Pilot Unit 07 across five orbital scrapyards. Cut a wire through the dark tiles, then return to a lit tile to seal everything the pink plasma storm can no longer reach. Each deck has a different layout and a higher target, from 60% to 80%.

[Play at games.bjoroy.me](https://games.bjoroy.me/arcweld/) · Browser · Rust/WASM + TypeScript + three.js

## Controls and scoring

- Follow the lit rail with the left stick, D-pad, arrows, WASD, drag or thumb pad. Press A on a standard controller, Space on a keyboard or tap Weld once to arm the next cut. Press again to cancel before leaving the rail. Each completed cut locks the welder again. Release to stop. Reverse to reel in a wire. Crossing your own wire or letting plasma touch it costs one life.
- On a touch screen put your thumb down anywhere to steer. The pad comes to it and follows it, so there is no edge to slip over. Ease back to the middle or let go to stop. Weld and Pulse react to a second finger while you steer. Android phones also vibrate on turns, welds and hits.
- A turn asked for up to three cells before a corner waits for it while the robot rolls on along the rail.
- Plasma arms break a wire wherever they touch it. They curl up, then fan out every few seconds. Each deck makes them longer, from 1.25 to 2.25 cells, and later decks add more. Sealed plates cut them short.
- Press X or tap Pulse to slow plasma for three seconds. It recharges with time or by sealing gold cells.
- A mine starts hunting after 12 seconds from your first move or 4 seconds on an open wire, whichever comes first. Watch for the two-second warning. The mine follows the rails and then your wire. A successful seal clears it. Pulse only slows plasma.
- Earn 10 points per new tile, 500 per gold cell and 1,000 per trapped satellite. The large pink storm determines which side stays open. Small orange satellites can be caught. A new deck repairs one life, up to three.
- B, Escape or P pauses. On a controller use A to confirm, Y for help on the title screen or the second option in a dialog. RB switches the camera and View toggles full screen where the browser allows it from a controller. Welds, hits, Pulse and the mine rumble in browsers that support it. Disconnecting the controller pauses the game. M toggles audio. C switches the camera between Action and Steady, as does the button in the pause menu. F toggles full screen where supported, as does the button in the pause menu. Android phones go full screen when a run starts, unless you turned it off. On iPhone use Share, then Add to Home Screen, and open the game from its icon. The game auto-pauses when the tab loses focus.

## Build and check

With the repository Rust toolchain, Node 22+ and npm, run from this directory.

```sh
npm ci
npm run dev
cargo test --workspace
npm run build
```

Add `?quality=high` to the address to keep bloom and full resolution on slow machines, for example for screenshots.

Run `scripts/check.sh experiments/arcweld` from the repository root for the full gate. A browser check can use Space to start, X for Pulse, Space to arm, then hold Up from spawn through the first deck. At the opposite rim the meter should read 51%, the pulse should have recharged and the score should be 5,140. Pause and end the run, reload and check the best score. In portrait the same cut goes from left to right.

## Design and limits

The Rust core owns input buffering, movement, hazards, fixed-step time, territory, scoring and transitions. The web crate owns the frame accumulator. The renderer reads snapshots and requests the byte grid only at launch and after a seal. Sound and art are generated locally. No account or service is needed. The only saved values are the best score and sound preference, namespaced to this game. Play continues if browser storage is disabled.

Target 60 simulation ticks per second with at most five catch-up ticks per frame. The 37 × 25 deck bounds the wire and flood fill to 925 cells. The renderer caps the drawing buffer at 2.3 million pixels. On sustained slow frames it drops bloom first and then resolution. Target under 1 MiB of uncompressed static files. Check the release output and test keyboard, touch, focus loss and a complete cut before changing the controls or the rendering budget.

## Decisions

- 2026-12-28 — **One visit really is enough for offline play**: the first version lost files in two ways. The page sent its list of loaded files once, so anything still downloading then was never cached; and the worker deleted every cached asset missing from that list, which an offline reload sends before most files have been asked for, so it wiped its own cache. Now `pwa.ts` reports every download as it finishes (`PerformanceObserver`), and `sw.js` only drops assets the running build no longer mentions, found by following file names through the page's own scripts and styles. Rejected: a build-time list of every file to download up front, because it needs a build step in each game and would make paros fetch its whole town. `sw.js` and `pwa.ts` are still identical in air-pocket, arcweld and paros.
- 2026-12-23 — Rank whole runs on the shared leaderboard (`services/api`). `web/src/games.ts` loads its client at run time, only on games.bjoroy.me, so there is no new dependency and the game plays the same without it. The local best score stays as the fallback.
- 2026-12-23 — **Installable app with offline play (PWA)**: `web/public/manifest.json` + icons, and `web/public/sw.js`, registered by `web/src/pwa.ts` in production builds only. Hashed `assets/` are cached first; everything else is network-first with a cache fallback, so a deploy shows up at once and one visit is enough to play offline. The cache is named after the worker's scope because all games share the games.bjoroy.me origin. `sw.js` and `pwa.ts` are identical copies in air-pocket, arcweld and paros: a candidate for `shared/`. The manifest and icons were already there; this adds the offline worker.
- 2026-12-23 — Name each haptic cue once in `web/src/haptics.ts` and send it to the controller if it has a motor, or else to the phone. Browsers may refuse full screen from a controller button. Then ask for a press and keep the button, because that refusal is not final.
- 2026-12-23 — Ask for full screen on the tap that starts a run, on Android only. A saved choice to leave wins. iPhone browsers have no full screen for pages, so a web app manifest and icons cover that case. There is no service worker, so the installed game still needs a connection.
- 2026-12-23 — Let the touch pad trail the thumb on a 26 px leash instead of warning about its edge. Vibration was the other option, but iPhone browsers cannot vibrate, so it is only an extra. The maths is pure and lives in `web/src/stick.ts`.
- 2026-12-23 — Act on `pointerdown` for Weld and Pulse. Browsers send no `click` for a second finger, so both buttons were dead while steering. Keep a held thumb or key alive through a hit.
- 2026-12-23 — Move the plasma arms into the core. The renderer draws the exact tips that the rules test. Difficulty then shows on screen and a near miss is a real one.
- 2026-12-23 — Frame shots with a camera director (`web/src/director.ts`). Long cuts zoom in with every threat still in frame. Pulse drops the camera behind the robot because the plasma crawls then. Between the opening and closing shots the camera leans at most 20°, so up stays up. Reduced motion or Steady keeps the fixed view.
- 2026-12-23 — Use the bloom pass that ships with three.js, so there is no new dependency. One set of uniforms (`web/src/energy.ts`) drives the warping floor, the light on the plates and the shockwaves. Plates flip on the GPU from a delay per instance.
- 2026-12-12 — Pause when the browser magnifies a running game. Allow pan and pinch over the controls while zoomed. Check that a two-finger pinch restores the full deck and that Resume continues the same run.
- 2026-12-12 — Lift the active rails above sealed plates and increase the fixed camera tilt by a few degrees. Bake contact shadows into the grid on each seal so the extra depth needs no shadow render pass.
- 2026-12-12 — Give the mine a short, visible countdown and a lower speed than the robot. Find a route on connected rails and follow the ordered wire once the mine reaches its anchor. Pause freezes both clocks.
- 2026-12-12 — Derive playable rails from the open area after each seal. Include diagonal neighbours to make corners steerable. Send the same rail mask to the renderer. Poll standard gamepads once per frame and trigger buttons on their rising edge.
- 2026-12-12 — Keep rules independent of the renderer. Use an iterative four-neighbour flood fill from the primary storm after each completed cut. Enclosed satellites give a bonus and do not block the seal. The tests play through every layout with normal inputs.
- 2026-12-12 — Use one procedural robot for the dock and the deck. Batch rigid pieces by material and instance the tiles, wire and sparks. Rotate the camera and inputs together in portrait. Revisit if the deck dimensions change.
- 2026-12-12 — Use Web Audio for the synth loop and cues. Fontsource packages supply local Latin subsets of Chakra Petch and Space Grotesk. Their OFL notices ship in `web/public/fonts.txt`. Avoid a runtime font CDN.
- 2026-12-12 — Publish as a static game at `games.bjoroy.me/arcweld/` through the catalogue and existing workflow. Roll back via the site deployment tag or remove the catalogue entry and deployment manifest as documented in the site guide.
