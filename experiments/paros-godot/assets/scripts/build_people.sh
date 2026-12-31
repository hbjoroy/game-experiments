#!/usr/bin/env bash
# Builds the people and their motion into godot/models/people/ (docs/people.md says what is needed).
#
#     MPFB_HOME=<BLENDER_USER_RESOURCES folder with MPFB and its packs> assets/scripts/build_people.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${MPFB_HOME:?set it to the Blender user folder that has MPFB installed, see docs/people.md}"
export BLENDER_USER_RESOURCES="$MPFB_HOME"
out=godot/models/people
data=$(find "$MPFB_HOME/extensions" -type d -path '*/mpfb/data' | head -1)
mkdir -p "$out"
blender -b -t 2 --python-exit-code 1 -P assets/scripts/blender_people.py -- assets/source/people.json "$out"
python3 assets/scripts/make_people_textures.py "$data" assets/source/people.json "$out"
python3 assets/scripts/fetch_cmu.py
blender -b -t 2 --python-exit-code 1 -P assets/scripts/blender_motion.py -- assets/source/motion.json assets/cache/cmu "$out/player-a.glb" "$out"
godot --headless --path godot --import
