#!/usr/bin/env bash
# Stage one site for its nginx image: site/out/<site>/{default.conf,html/}.
#   site/build.sh portal        landing page generated from site/games.json
#   site/build.sh <game>        a game listed in site/games.json (built from experiments/<game>/)
# Then: docker build -f site/Dockerfile site/out/<site>
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
site="${1:?usage: site/build.sh <portal|game-name>}"
out="$root/site/out/$site"

rm -rf "$out"
mkdir -p "$out/html"
cp "$root/site/nginx/default.conf" "$out/default.conf"

if [[ "$site" == "portal" ]]; then
  node "$root/site/portal/build.mjs" "$root/site/games.json" "$out/html"
else
  node -e 'const c = require(process.argv[1]); if (!c.games.some((g) => g.name === process.argv[2])) { console.error(`${process.argv[2]} is not listed in site/games.json`); process.exit(1); }' \
    "$root/site/games.json" "$site"
  game="$root/experiments/$site"
  (cd "$game" && npm ci && npm run build)
  cp -R "$game/web/dist" "$out/html/$site"
fi

echo "staged $out"
