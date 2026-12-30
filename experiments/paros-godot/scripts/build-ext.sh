#!/usr/bin/env bash
# Build the Rust rules as a Godot extension and put the library where godot/paros.gdextension looks.
#
#   scripts/build-ext.sh [linux-x86_64|linux-arm64|windows-arm64|windows-x86_64 ...]   (default: this machine)
#
# On its own machine cargo is enough. From Linux, Windows is cross-compiled with cargo-zigbuild
# (pip install ziglang cargo-zigbuild).
set -euo pipefail
cd "$(dirname "$0")/.."

here() {
  case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) echo linux-x86_64 ;;
    Linux-aarch64) echo linux-arm64 ;;
    *NT*-aarch64 | *NT*-ARM64* | *ARM64*) echo windows-arm64 ;;
    *NT*) echo windows-x86_64 ;;
    *) echo "unknown machine: $(uname -s)-$(uname -m)" >&2; exit 1 ;;
  esac
}

build() { # <folder> <rust target> <file> <cargo command>
  rustup target add "$2" >/dev/null
  cargo "$4" --release -p paros_godot_ext --target "$2"
  mkdir -p "godot/bin/$1"
  # Swapped in whole: a running game or editor keeps the library it has open.
  cp "target/$2/release/$3" "godot/bin/$1/$3.new"
  mv -f "godot/bin/$1/$3.new" "godot/bin/$1/$3"
  echo "godot/bin/$1/$3"
}

native="$(here)"
for what in "${@:-$native}"; do
  tool=build
  [[ "$what" == "$native" ]] || tool=zigbuild
  case "$what" in
    linux-x86_64) build "$what" x86_64-unknown-linux-gnu libparos_godot_ext.so "$tool" ;;
    linux-arm64) build "$what" aarch64-unknown-linux-gnu libparos_godot_ext.so "$tool" ;;
    windows-arm64) build "$what" "aarch64-pc-windows-$([[ $tool == build ]] && echo msvc || echo gnullvm)" paros_godot_ext.dll "$tool" ;;
    windows-x86_64) build "$what" "x86_64-pc-windows-$([[ $tool == build ]] && echo msvc || echo gnu)" paros_godot_ext.dll "$tool" ;;
    *) echo "unknown target $what" >&2; exit 1 ;;
  esac
done
