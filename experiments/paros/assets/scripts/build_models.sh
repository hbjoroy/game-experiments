#!/usr/bin/env bash
# Rebuilds assets/export/models/{town,props}.glb from world.json: Blender (headless) models the
# houses and bakes their ambient occlusion and models the trees, then glTF-Transform quantises and meshopt-compresses
# the town (17 MB -> ~4.5 MB). Needs `blender` (4.2 LTS) on PATH and npx.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=assets/export/models
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
blender -b -P assets/scripts/blender_town.py -- assets/export/world.json "$tmp"
mkdir -p "$out"
# `meshopt` only: `optimize` would also merge look-alike materials and prune the UVs, and the
# client tells walls, roofs and stone apart by material name.
npx -y @gltf-transform/cli@4 meshopt "$tmp/town.glb" "$out/town.glb"
cp "$tmp/props.glb" "$out/props.glb"
blender -b -P assets/scripts/blender_trees.py -- "$out/trees.glb"
ls -l "$out"
