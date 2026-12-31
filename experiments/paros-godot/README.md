# paros-godot

> The ground around the home in Parikia, Paros, rebuilt to look real: a town generated from the map and
> finished in Blender, light baked from a photographed sky, drawn by Godot over the Rust rules of
> [paros](../paros/).

**Status:** prototype (first version) · **Targets:** Windows on Arm (native); Linux for development

**Tested so far:** the rules (unit tests); the whole first day, played by a script on Linux and on Windows on Arm; pictures of every
place from the Linux build, and of the title, the bedroom and the street from the Windows on Arm build (Direct3D 12). All of them were
drawn by a processor. Not yet: a real graphics chip, so whether a Snapdragon's own driver likes the game, and how fast it runs there, is
unknown. What it has to draw at medium quality: 1 to 6 million triangles (most of them for shadows) in 150 to 3,300 calls, 600 MB of
video memory.

## Goal

[paros](../paros/) plays the whole town in a browser. This one asks: **how real can the 120 m round the home look
as a native game, from the same rules and the same map?** The first version is the game's "high focus" area:
the home you wake up in, its street, the block round it, the harbour road, the quay and the mole. You can play the
whole first day in it (water, dinner, the terrace).

Done means: it runs well on a Windows on Arm laptop, the street reads as Parikia and not as a model of it, and
nothing in it ties the game to that one platform.

## Run

On Windows on Arm: unzip `paros-windows-arm64.zip`, start `Paros.exe` ([docs/player-readme.txt](docs/player-readme.txt) has the
keys). GitHub Actions builds it on every push to this folder (workflow *paros-godot (Windows on Arm)*, artifact
`paros-windows-arm64`).

From source you need Rust and [Godot 4.7](https://godotengine.org/download) (`godot` on the path):

```bash
scripts/build-ext.sh                        # the rules as a Godot extension, for this machine
godot --headless --path godot --import      # once: compresses the textures (several minutes)
godot --path godot                          # play; or open godot/ in the editor
```

```bash
scripts/build-ext.sh windows-arm64          # cross-compile from Linux (pip install ziglang cargo-zigbuild)
scripts/package.sh windows-arm64            # build/paros-windows-arm64.zip (needs Godot's export templates)
```

```bash
godot --path godot -s dev/parts.gd            # draws one thing after another and names it first: for a graphics driver that crashes
godot --headless --path godot -s dev/day.gd # plays the whole first day without a picture; fails if it cannot be finished
```

Arguments after `--`: `--play` skips the title, `--at=x,y[,below]` starts there (metres east and north on the game's grid,
under a height), `--view=<degrees>,<radians down>` aims the camera, `--windowed`, `--picture=<file> --after=<frames>` saves a
picture and quits.

## Structure

- `crates/core`: the pure rules, copied from paros (see Decisions) plus the edge of the stroll.
- `crates/godot`: the extension; one node, `ParosGame`, that takes input and gives back state, view and effects.
- `godot/`: the Godot project. `scripts/main.gd` is the shell; `town.gd` puts the built town together, `daylight.gd` is
  sun, sky and film, `person.gd` moves people, `hud.gd` writes on the screen. `dev/` holds tools, not exported.
- `assets/source/`: the map, the home, the recipes. `assets/scripts/`: everything that turns them into `godot/`.
- `docs/`: [assets.md](docs/assets.md) (what comes from where, licences), [people.md](docs/people.md), [building-the-town.md](docs/building-the-town.md).

Nothing in `godot/town`, `godot/textures`, `godot/models` or `godot/materials` is made by hand. How to make it again:
[docs/building-the-town.md](docs/building-the-town.md).

## Decisions

- 2026-12-29: **Godot 4.7 with the rules in Rust (gdext), not Bevy.** The question is about looks: Godot has the
  renderer, the shader language, the importer and the exporters for every platform we want later. The rules stay a pure crate
  behind one node, so the shell can be replaced. The `godot` crate is on the approved list in spirit (docs/libraries.md
  names gdext for Godot projects); `serde_json` carries the view and effects over the border, as in paros's web shell.
- 2026-12-29: **Copied the core and the map data from paros** instead of importing them (rule: experiments are independent).
  They will drift; whoever fixes a rule should look in both.
- 2026-12-29: **Windows on Arm first, but nothing Windows-only.** Direct3D 12 with Vulkan as the fallback. Cross-compiled from
  Linux with zig (`gnullvm`), and built natively (`msvc`) in CI.
- 2026-12-29: **The town is generated, then lit in Blender.** A Python generator places walls, shutters, balconies, cables, kerbs
  from the map; doing that by hand for 200 houses would never get finished, and the map will change. Blender's Cycles
  bakes what light does between white walls; the sun itself stays a live lamp, so shadows fall on people and leaves.
- 2026-12-29: **Light from a photographed sky** (Poly Haven, CC0), with the sun split out and turned to where it stands over Paros in
  a summer morning. The lamp, the baked light and the reflections all come from the same picture, so they agree.
- 2026-12-29: **The stroll ends 118 m from the home** (`Stroll` in the core, with tests). Beyond about 140 m the houses have no
  details, and a town that falls apart when you come near is worse than one that says "another day".
- 2026-12-29: **No photographs in the repository**, as in paros (`docs/photo-reference.md` there). The newest aerial pictures (June 2024) were looked at
  to place parking strips, planters, boats and the boulder bank; only the coordinates are here.
- 2026-12-29: **Everything heard is synthesised** (`make_sounds.py`): no recordings to license, and it can be tuned.

- 2026-12-30: **Lists of colours in a material are `Vector4`.** In the exported game (not in the editor) lists of `Vector3` arrive as
  zeros and every plastered wall is black. Look at pictures of an *exported* build before believing the editor.
- 2026-12-30: **Rooms are drawn as the eye sees them.** They are a hundred times darker than the street; `as_seen` and `eased` in
  `town.gdshaderinc` lift rooms and deep shade, exposure does the rest when you go in or out.
- 2026-12-30: **The built town, models and light maps are committed** (about 110 MB) so that the game builds without Blender. Baking
  takes an hour, so a rebuilt town should be committed once, when it is done, not at every try. If this grows, move them to Git LFS.
- 2026-12-30: **A Windows on Arm machine without a graphics driver cannot run any Godot 4.7 game.** The software renderer built into
  Windows crashes in the code it makes for a pixel shader (`d3d10warp!PixelJITProcessor::ExecuteJIT`), in an empty project with one cube
  too. CI therefore puts Microsoft's current one (the `Microsoft.Direct3D.WARP` package, for testing only) next to the game; it is not in
  the package we hand out.
- 2026-12-31: **People are nine tenths of life size** (`movement::BODY`, as in `paros`): at full size they were clumsy to steer indoors.
  The one number sets the body's width and headroom, how deep a swimmer floats, how tall everybody is drawn and how high the camera
  looks (`ParosGame.body_scale()`). Speeds, jumps and climbs stay as they were. The people's models are still made life size.

## Ideas / next steps

- Weakest up close: faces and hair at one metre, skirts while climbing, bougainvillea and pines, mooring lines that hang straight.

- Measure on a real Snapdragon laptop and tune the four picture qualities.
- Other platforms: Windows x86-64 and Linux need only an export preset and a library; macOS also needs signing; Android
  needs the Mobile renderer, touch controls (see paros's `touch.ts`) and ETC2 textures.
- Reflection probes in the street windows; night; wind that answers the weather; more of the town, tile by tile.
