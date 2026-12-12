# Arcweld

Pilot Unit 07 across five orbital scrapyards. Cut a wire through the dark tiles, then return to a lit tile to seal everything the pink plasma storm can no longer reach. Each deck has a different layout and a higher target, from 60% to 80%.

[Play at games.bjoroy.me](https://games.bjoroy.me/arcweld/) · Browser · Rust/WASM + TypeScript + three.js

## Controls and scoring

- Follow the lit rail with the left stick, D-pad, arrows, WASD, drag or thumb pad. Press A on a standard controller, Space on a keyboard or tap Weld once to arm the next cut. Press again to cancel before leaving the rail. Each completed cut locks the welder again. Release to stop. Reverse to reel in a wire. Crossing your own wire or letting plasma touch it costs one life.
- Press X or tap Pulse to slow plasma for three seconds. It recharges with time or by sealing gold cells.
- A mine starts hunting after 12 seconds from your first move or 4 seconds on an open wire, whichever comes first. Watch for the two-second warning. The mine follows the rails and then your wire. A successful seal clears it. Pulse only slows plasma.
- Earn 10 points per new tile, 500 per gold cell and 1,000 per trapped satellite. The large pink storm determines which side stays open. Small orange satellites can be caught. A new deck repairs one life, up to three.
- B, Escape or P pauses. On a controller use A to confirm, Y for help on the title screen or the second option in a dialog. Disconnecting the controller pauses the game. M toggles audio. F toggles fullscreen where supported. The game auto-pauses when the tab loses focus.

## Build and check

With the repository Rust toolchain, Node 22+ and npm, run from this directory.

```sh
npm ci
npm run dev
cargo test --workspace
npm run build
```

Run `scripts/check.sh experiments/arcweld` from the repository root for the full gate. A browser check can use Space to start, X for Pulse, Space to arm, then hold Up from spawn through the first deck. At the opposite rim the meter should read 51%, the pulse should have recharged and the score should be 5,140. Pause and end the run, reload and check the best score. In portrait the same cut goes from left to right.

## Design and limits

The Rust core owns input buffering, movement, hazards, fixed-step time, territory, scoring and transitions. The web crate owns the frame accumulator. The renderer reads snapshots and requests the byte grid only at launch and after a seal. Sound and art are generated locally. No account or service is needed. The only saved values are the best score and sound preference, namespaced to this game. Play continues if browser storage is disabled.

Target 60 simulation ticks per second with at most five catch-up ticks per frame. The 37 × 25 deck bounds the wire and flood fill to 925 cells. The renderer caps the drawing buffer at 2.3 million pixels and reduces it on sustained slow frames. Target under 1 MiB of uncompressed static files. Check the release output and test keyboard, touch, focus loss and a complete cut before changing the controls or the rendering budget.

## Decisions

- 2026-12-12 — Pause when the browser magnifies a running game. Allow pan and pinch over the controls while zoomed. Check that a two-finger pinch restores the full deck and that Resume continues the same run.
- 2026-12-12 — Lift the active rails above sealed plates and increase the fixed camera tilt by a few degrees. Bake contact shadows into the grid on each seal so the extra depth needs no shadow render pass.
- 2026-12-12 — Give the mine a short, visible countdown and a lower speed than the robot. Find a route on connected rails and follow the ordered wire once the mine reaches its anchor. Pause freezes both clocks.
- 2026-12-12 — Derive playable rails from the open area after each seal. Include diagonal neighbours to make corners steerable. Send the same rail mask to the renderer. Poll standard gamepads once per frame and trigger buttons on their rising edge.
- 2026-12-12 — Keep rules independent of the renderer. Use an iterative four-neighbour flood fill from the primary storm after each completed cut. Enclosed satellites give a bonus and do not block the seal. The tests play through every layout with normal inputs.
- 2026-12-12 — Use one procedural robot for the dock and the deck. Batch rigid pieces by material and instance the tiles, wire and sparks. Rotate the camera and inputs together in portrait. Revisit if the deck dimensions change.
- 2026-12-12 — Use Web Audio for the synth loop and cues. Fontsource packages supply local Latin subsets of Chakra Petch and Space Grotesk. Their OFL notices ship in `web/public/fonts.txt`. Avoid a runtime font CDN.
- 2026-12-12 — Publish as a static game at `games.bjoroy.me/arcweld/` through the catalogue and existing workflow. Roll back via the site deployment tag or remove the catalogue entry and deployment manifest as documented in the site guide.
