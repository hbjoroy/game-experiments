#!/usr/bin/env bash
# Stage one site for its image in site/out/<site>/.
#   site/build.sh portal        landing page generated from site/games.json
#   site/build.sh api           the shared API in services/api (staged like a "server": "rust" game)
#   site/build.sh <game>        a game listed in site/games.json (built from experiments/<game>/)
#
# Static sites (the portal, and games without "server" in games.json) are staged for nginx:
#   site/out/<site>/{default.conf.template,html/}      then: docker build -f site/Dockerfile site/out/<site>
# Games with "server": "rust" ship their own Rust server (crate <game>_server in the experiment):
#   site/out/<game>/{html/<game>/,bin/amd64/server,bin/arm64/server}
#   then: docker build -f site/Dockerfile.server --build-arg GAME=<game> site/out/<game>
# The server binaries are static musl builds, cross-compiled here with rust-lld (pure-Rust
# dependencies, or C that clang can cross-compile), so the image build only copies files and needs no emulation for arm64.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
site="${1:?usage: site/build.sh <portal|game-name>}"
out="$root/site/out/$site"

rm -rf "$out"
mkdir -p "$out/html"
template="$root/site/nginx/default.conf.template"

# Docker TARGETARCH → Rust target triple.
server_targets=(amd64:x86_64-unknown-linux-musl arm64:aarch64-unknown-linux-musl)

stage_rust_server() {
  local game="$1" package="${site//-/_}_server" pair arch triple
  # Some crates (ring) compile C; clang does that for every target.
  export CC_x86_64_unknown_linux_musl=clang CC_aarch64_unknown_linux_musl=clang
  if command -v rustup >/dev/null; then
    (cd "$game" && rustup target add "${server_targets[@]#*:}")
  fi
  for pair in "${server_targets[@]}"; do
    arch="${pair%%:*}"
    triple="${pair#*:}"
    (cd "$game" &&
      CARGO_TARGET_X86_64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld \
      CARGO_TARGET_AARCH64_UNKNOWN_LINUX_MUSL_LINKER=rust-lld \
      CARGO_PROFILE_RELEASE_STRIP=true \
        cargo build --release --locked -p "$package" --target "$triple")
    install -D -m 0755 "$game/target/$triple/release/$package" "$out/bin/$arch/server"
  done
}

if [[ "$site" == "portal" ]]; then
  node "$root/site/portal/build.mjs" "$root/site/games.json" "$out/html" "$template" "$out/default.conf.template"
elif [[ "$site" == "api" ]]; then
  api="$root/services/api"
  (cd "$api/client" && npm ci && npm run build)
  cp -R "$api/client/dist" "$out/html/api"
  stage_rust_server "$api"
else
  # Prints the game's "server" kind ("static" when absent); fails if the game is not listed.
  server="$(node -e 'const g = require(process.argv[1]).games.find((g) => g.name === process.argv[2]); if (g === undefined) { console.error(`${process.argv[2]} is not listed in site/games.json`); process.exit(1); } console.log(g.server ?? "static");' \
    "$root/site/games.json" "$site")"
  game="$root/experiments/$site"
  (cd "$game" && npm ci && npm run build)
  cp -R "$game/web/dist" "$out/html/$site"
  case "$server" in
    static) grep -v '@GAME_ROUTES@' "$template" > "$out/default.conf.template" ;;
    rust) stage_rust_server "$game" ;;
    *) echo "$site: unknown \"server\": \"$server\" in site/games.json (expected \"rust\" or none)" >&2; exit 1 ;;
  esac
fi

echo "staged $out"
