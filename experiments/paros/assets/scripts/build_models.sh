#!/usr/bin/env bash
# Rebuilds the streamed town (docs/streaming.md) and the shared models from world.json:
#   1. chunk_world.py split: base.json, c_<i>_<j>.json per tile and map.png in assets/export/stream;
#   2. Blender (headless) models each tile's houses from those tile files and bakes their ambient
#      occlusion, plus the low-detail far.glb and the window/door props;
#   3. glTF-Transform quantises and meshopt-compresses every chunk and far.glb into the stream dir;
#   4. Blender models the trees, the parked vehicles, the boats and the inside of the home; chunk_world.py manifest hashes the stream dir.
# Needs `blender` (4.2 LTS) on PATH, npx, and python3 with Pillow.
set -euo pipefail
cd "$(dirname "$0")/../.."
models=assets/export/models
stream=assets/export/stream
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

python3 assets/scripts/chunk_world.py split assets/export/world.json "$stream"
# the distant backdrop's heights (assets/scripts/crop_dem.py), streamed beside the world
cp assets/source/dem/backdrop.png assets/source/dem/backdrop.json "$stream/"
blender -b -P assets/scripts/blender_town.py -- "$stream" "$tmp"
mkdir -p "$models"
# `meshopt` only: `optimize` would also merge look-alike materials and prune the UVs, and the
# client tells walls, roofs and stone apart by material name.
npx -y @gltf-transform/cli@4 --version >/dev/null  # fetched once, before the parallel runs share it
printf '%s\0' "$tmp"/c_*.glb "$tmp/far.glb" |
  xargs -0 -P "$(nproc)" -I{} sh -c 'npx -y @gltf-transform/cli@4 meshopt "$1" "$2/$(basename "$1")" >/dev/null' _ {} "$stream"
cp "$tmp/props.glb" "$models/props.glb"
rm -f "$models/town.glb"  # replaced by the streamed chunks
blender -b -P assets/scripts/blender_trees.py -- "$models/trees.glb"
blender -b -P assets/scripts/blender_vehicles.py -- "$models/vehicles.glb"
blender -b -P assets/scripts/blender_boats.py -- "$tmp/boats.glb"
# Boats are flat-shaded boxes and lofts: quantised and meshopt-compressed like the town chunks.
npx -y @gltf-transform/cli@4 meshopt "$tmp/boats.glb" "$models/boats.glb" >/dev/null
# The inside of the home (docs/home.md): what is solid in it, for the rules, and what it looks like.
python3 assets/scripts/home_interior.py assets/export/world.json assets/export/home.json
blender -b -P assets/scripts/blender_home.py -- "$tmp/home.glb"
npx -y @gltf-transform/cli@4 meshopt "$tmp/home.glb" "$models/home.glb" >/dev/null
python3 assets/scripts/chunk_world.py manifest "$stream"
ls -l "$models"
du -ch "$stream"/c_*.glb | tail -1
ls -l "$stream/far.glb" "$stream/map.png" "$stream/base.json" "$stream/manifest.json"
