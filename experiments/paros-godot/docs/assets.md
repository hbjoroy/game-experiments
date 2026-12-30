# paros-godot: how assets are made and named

Everything visible is built by scripts: `assets/source/` (hand-written data) + CC0 scans → Blender
(headless) → `godot/`. Nothing is modelled by hand, so everything can be rebuilt and reviewed as text.

## Frame and units

- Metres. The rules and Blender use `x` east, `y` north, `z` up; glTF export (`export_yup=True`) turns that
  into Godot's `x` east, `y` up, `z` south. A heading is radians counter-clockwise from east = Godot `rotation.y`.
- A placeable model (car, boat, tree, chair) has its origin on the ground at its centre and its **front along +x**.

## Models: `godot/models/<group>/<name>.glb`

- **Geometry and material names only, no images and no material settings** (`export_materials="EXPORT"` with
  bare materials, no texture nodes). Godot looks every surface's material name `Foo` up as
  `res://materials/Foo.tres` when the town is assembled (`scripts/materials.gd`), so a look is changed in
  one place and two models never carry the same texture twice.
- `TEXCOORD_0` in **metres** for tiling materials (1 UV = 1 m; the material scales it), 0..1 for atlases.
- `COLOR_0` (linear, optional) carries data for shaders, documented in the shader that reads it.
- Keep surfaces per model few (each is a draw call); real-time budgets are given per group below.

## Textures: `godot/textures/<name>_{col,nor,orm}.webp`

- `col` sRGB colour (alpha for leaf cards), `nor` OpenGL normal map, `orm` red occlusion / green roughness /
  blue height or metal. Power of two, WebP quality 86-90, at most 2048.
- Scans come from Poly Haven (CC0) through `assets/source/cc0.json`, `fetch_cc0.py` (into the ignored
  `assets/cache/`) and `make_textures.py`. A model scan used as a source is listed there under `models`.
- Anything not CC0 or our own needs the owner's approval first. No photo of the real place, no aerial image and
  no crop of one goes into the repository: they are looked at, never copied.

## Materials: `godot/materials/<Name>.tres`

`ShaderMaterial` or `StandardMaterial3D`. Per-instance colours are `instance uniform`s set by the assembler.

## Budgets (a Snapdragon X laptop: integrated Adreno GPU, shared memory)

| Group | Triangles each (LOD 0) | Surfaces |
|---|---|---|
| tree | 8-25 k | 2 |
| car, van | 12-25 k | up to 7 |
| boat | 3-12 k | up to 6 |
| person | up to 40 k | up to 7 |
| prop | up to 4 k | 1-2 |

Godot generates the lower levels of detail on import.

## Licences

| What | From | Licence |
|---|---|---|
| Surfaces, bark, plants to bake leaves from, skies | [Poly Haven](https://polyhaven.com), listed in `assets/source/cc0.json` | CC0 |
| Bodies, skins, hair, clothes | MakeHuman assets, listed in `assets/source/people.json`; every file's own header is checked | CC0 |
| How people move | [CMU Graphics Lab Motion Capture Database](http://mocap.cs.cmu.edu), listed in `assets/source/motion.json` | free to use, credit asked for (on the title screen) |
| Streets, houses, heights | OpenStreetMap, Microsoft, Copernicus: `attribution` in `assets/source/world.json` | ODbL 1.0; Copernicus WorldDEM-30 notice |
| Commissioner, GFS Didot | `godot/fonts/OFL-*.txt` | SIL OFL 1.1 |
| Houses, street furniture, vehicles, boats, sounds, light | made here by `assets/scripts/` | as the repository |
