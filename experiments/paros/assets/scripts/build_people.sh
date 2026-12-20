#!/usr/bin/env bash
# Rebuilds the modelled people (assets/source/people.json) into assets/export/models/people/:
#   1. Blender (headless) with the MPFB add-on builds one rigged <id>.glb per recipe
#      (blender_people.py);
#   2. glTF-Transform quantises and meshopt-compresses each one.
# Pass ids to rebuild only those. Needs `blender` (4.2 LTS) on PATH with MPFB and its asset packs
# installed (docs/characters.md), and npx.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=assets/export/models/people
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

blender -b -P assets/scripts/blender_people.py -- assets/source/people.json "$tmp" "$@" | grep '^people:'
mkdir -p "$out"
for glb in "$tmp"/*.glb; do
  npx -y @gltf-transform/cli@4 meshopt "$glb" "$out/$(basename "$glb")" >/dev/null
done
ls -l "$out"
