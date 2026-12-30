#!/usr/bin/env bash
# Export the game for one platform into build/<platform>/ and zip it.
#
#   scripts/package.sh [windows-arm64|linux-x86_64]     (default: windows-arm64)
#
# Needs `godot` (4.7) on the path with its export templates, and the extension built
# (scripts/build-ext.sh <platform>).
set -euo pipefail
cd "$(dirname "$0")/.."
platform="${1:-windows-arm64}"
case "$platform" in
  windows-arm64) preset="Windows ARM64"; file=Paros.exe ;;
  linux-x86_64) preset="Linux x86_64"; file=Paros.x86_64 ;;
  *) echo "no export preset for $platform" >&2; exit 1 ;;
esac
out="build/$platform"
rm -rf "$out" && mkdir -p "$out"
[[ -d godot/.godot/imported ]] || godot --headless --path godot --import
godot --headless --path godot --export-release "$preset" "../$out/$file"
[[ -f "$out/$file" ]] || { echo "export failed" >&2; exit 1; }
cp docs/player-readme.txt "$out/README.txt"
python=python3; "$python" -c "" 2>/dev/null || python=python # Windows calls it python
(cd build && rm -f "paros-$platform.zip" && "$python" -c "import shutil; shutil.make_archive('paros-$platform', 'zip', '.', '$platform')")
ls -la "$out" "build/paros-$platform.zip"
