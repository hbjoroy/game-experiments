---
name: assets-pipeline
description: Create, export and integrate game assets — Blender (headless Python scripting, glTF/.glb export), textures, audio, glTF optimisation — and Godot 4 projects with Rust via gdext. Use when adding models, sprites, sounds or levels, scripting Blender, or setting up a Godot-based experiment.
---

# Assets pipeline

## Layout per experiment

```
assets/source/   editable originals (.blend, .kra/.xcf, .aseprite, .wav, Tiled .tmx)
assets/export/   runtime formats the game loads (.glb, .png/.ktx2, .ogg/.mp3, .json/.ron levels)
assets/scripts/  reproducible generation/export scripts (blender, gltf-transform)
```

Exports must be reproducible from sources + scripts. Large binaries: consider Git LFS (`git lfs track "*.blend"`)
once an experiment has more than a few MB of assets — ask before enabling.

## Blender (headless)

Generate or export without the UI:

```bash
blender -b assets/source/ship.blend -P assets/scripts/export_glb.py -- assets/export/ship.glb
blender -b -P assets/scripts/make_tiles.py -- assets/export/tiles.glb   # procedural, no .blend needed
```

```python
# assets/scripts/export_glb.py
import sys, bpy
out = sys.argv[sys.argv.index("--") + 1]
bpy.ops.export_scene.gltf(filepath=out, export_format="GLB", export_apply=True,
                          export_yup=True, export_animations=True)
```

- Units: 1 Blender unit = 1 game unit (metre). Apply transforms before export. Origin at the model's pivot.
- Name objects/animations meaningfully — code looks them up by name.
- Blender may not be installed in cloud sessions; check `command -v blender` and say so if missing.
  Procedural geometry in three.js/macroquad is an acceptable placeholder.

## glTF optimisation (web)

```bash
npx @gltf-transform/cli optimize in.glb out.glb --compress meshopt --texture-compress webp
```

three.js then needs `MeshoptDecoder` set on `GLTFLoader`.

## Textures & audio

- Power-of-two textures, sRGB for colour, linear for data maps. Pixel art: nearest filtering.
- Audio: `.ogg` (+ `.mp3` fallback for Safari if needed). Effects from core map to sound ids in the shell.
- Data (levels, tuning): `.ron` or `.json`, deserialised into core types with serde; loaded by the shell and
  delivered to core as an `Event::Loaded(...)`, never read from disk inside core.

## Godot 4 + Rust (gdext)

Use when an experiment benefits from Godot's editor, scenes, animation and UI tools.

```
experiments/<name>/
  crates/core/            unchanged pure rules
  crates/godot/           cdylib: godot = "<latest>" (check `cargo search godot`), depends on <name>_core
  godot/                  the Godot project (project.godot, scenes, <name>.gdextension)
```

- `crates/godot`: `#[derive(GodotClass)] #[class(base=Node)] struct GameNode { state: State, base: Base<Node> }`;
  in `physics_process(delta)` turn input into `Event`s and replace `self.state` with the `update` result;
  expose read-only getters / signals for effects. GDScript stays thin (presentation only).
- `.gdextension` file points to `target/debug|release/lib<name>_godot.{so,dll,dylib}`.
- Export templates for Windows/Android/web from the Godot editor or `godot --headless --export-release`.
- Record the Godot version in the README; Godot isn't installed in cloud sessions by default.
