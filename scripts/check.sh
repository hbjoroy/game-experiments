#!/usr/bin/env bash
# Quality gate for one experiment (or the template).
#
#   scripts/check.sh experiments/<name> [--quick]
#
# Runs: cargo fmt --check, clippy (-D warnings) native + wasm32, cargo test,
# and for web/: wasm-pack (npm dev dependency), tsc, vite build, headless browser smoke test.
# --quick skips the web steps.
set -euo pipefail

dir="${1:?usage: scripts/check.sh <experiment-dir> [--quick]}"
quick="${2:-}"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$dir"

step() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33mWARN: %s\033[0m\n' "$*"; }

step "cargo fmt --check"
cargo fmt --all -- --check

step "cargo clippy (host)"
cargo clippy --workspace --all-targets -- -D warnings

step "cargo test"
cargo test --workspace

wasm_crates=()
for c in crates/*/; do
  pkg="$(sed -n 's/^name *= *"\(.*\)"/\1/p' "$c/Cargo.toml" | head -1)"
  [[ "$pkg" == *_core || "$pkg" == *_web ]] && wasm_crates+=(-p "$pkg")
done
if [[ ${#wasm_crates[@]} -gt 0 ]]; then
  step "cargo clippy (wasm32) ${wasm_crates[*]}"
  cargo clippy "${wasm_crates[@]}" --target wasm32-unknown-unknown -- -D warnings
fi

if [[ -d web && "$quick" != "--quick" ]]; then
  step "web: npm ci + build (wasm-pack, tsc, vite)"
  (cd web && { [[ -d node_modules ]] || npm ci --no-audit --no-fund; } && npm run build)
  if node -e "require('playwright')" 2>/dev/null; then
    step "web: browser smoke test (Playwright)"
    node "$root/scripts/web-smoke.mjs" web/dist "${TMPDIR:-/tmp}/$(basename "$PWD")-smoke.png"
  else
    warn "playwright not available: skipping browser smoke test"
  fi
fi

printf '\n\033[1;32mAll checks passed for %s\033[0m\n' "$dir"
