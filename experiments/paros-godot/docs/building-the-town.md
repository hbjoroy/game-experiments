# Building the town

Everything in `godot/town`, `godot/textures`, `godot/models`, `godot/materials`, `godot/sounds` and `godot/data` is made by
scripts from `assets/source/`. The results are committed, so nobody has to do this to play or to change the game.

You need Python 3 with `numpy`, `shapely` and `Pillow`, Blender 5.2 and Godot 4.7 on the path, `ffmpeg` for the sounds.

```bash
python3 -I assets/scripts/fetch_cc0.py                    # CC0 scans and skies into assets/cache/ (not committed)
python3 assets/scripts/make_textures.py                   # -> godot/textures/<name>_{col,nor,orm}.webp
python3 assets/scripts/make_noise.py                      # tiling noise and waves
python3 assets/scripts/make_sounds.py                     # -> godot/sounds/
python3 assets/scripts/make_materials.py                  # -> godot/materials/

python3 assets/scripts/build_town.py                      # 1. geometry, placements, ground maps
blender -b -P assets/scripts/blender_home.py              # 2. the rooms (after 1, which empties the folder)
godot --headless --path godot -s dev/build_town.gd        # 3. -> godot/town/*.res
blender -b -P assets/scripts/blender_light.py -- day town 4096 32   # 4. light maps: about an hour each on 4 cores
blender -b -P assets/scripts/blender_light.py -- day home 1024 160  #    the rooms have a map of their own
blender -b -P assets/scripts/blender_light.py -- evening town 4096 32
blender -b -P assets/scripts/blender_light.py -- evening home 1024 160
python3 assets/scripts/make_imports.py && godot --headless --path godot --import   # 5.
```

Changed a wall, a window or a kerb? Repeat 1 to 5: the light maps belong to the exact geometry they were baked from. Changed only a
material or a shader? Nothing to repeat.

The models have their own scripts: `blender_vegetation.py`, `blender_vehicles.py`, `blender_boats.py`, and for people `docs/people.md`.

## Frames

| Where | Axes |
|-------|------|
| rules, map, generator, Blender | x east, y north, z up; metres |
| Godot | x east, y up, z south |

A heading is radians counter-clockwise from east everywhere; it is Godot's `rotation.y`. Models face +x.

## What a wall is made of

`town/houses.py` takes a footprint and a height, works out which walls face a street, and plans each wall: a grid of
openings by the kind of house and a seed, with doors on streets, balconies on upper floors, shops where the map has one. Then it
draws it three times:

- `body`: walls with real holes, roof, parapet, steps; always drawn.
- `detail`: frames, panes, slatted shutters, railings, awnings, meters, cables; drawn within 88 m.
- `mid`: a flat stand-in for each of those; drawn beyond 88 m.

Houses farther than 140 m from the stroll's middle have no `detail`, those beyond 215 m are simpler still (`far`).

UV is metres on the surface; UV2 is the light atlas. Vertex colour on plaster is not a colour but four numbers: which wall colour,
metres above the street, metres below the top, wear. The shader makes splash dirt, rain streaks and flaking from them.

## The home

The start house is modelled separately from the details in `world.json` (`town/home.py`) and its rooms by `blender_home.py` from
`home-interior.json`, the same plan the rules walk on. The outside leaves holes where the inside has windows.

## Light

`blender_light.py` reads the same meshes and the photograph of a sky, takes the sun out of the picture, turns it to its place over
Paros, and bakes two maps: the sky's light with all its bounces, and the sun's light *after* its first bounce. Direct sun is left to Godot's
lamp. The maps hold the square root of the light, scaled, in 8 bits; Open Image Denoise (the copy inside Blender) cleans them. The
rooms have two small maps of their own.

Things that are not in the maps (people, cars, plants) take the light of the ground they stand on (`open_air_light` in
`shaders/town.gdshaderinc`).

## Looking at it

```bash
xvfb-run -a godot --path godot --rendering-driver vulkan --windowed --resolution 1280x720 -s dev/shots.gd -- /tmp/shots street quay
xvfb-run -a godot --path godot --rendering-driver vulkan --windowed --resolution 1280x720 --fixed-fps 30 -s dev/play.gd -- /tmp/shots bed walk
```

Both work without a graphics card (Mesa's lavapipe), at a minute or so a picture.
