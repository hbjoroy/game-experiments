#!/usr/bin/env bash
# Quality gate for one experiment (or the template).
#
#   scripts/check.sh experiments/<name> [--quick]
#
# Runs: cargo fmt --check, clippy (-D warnings) native + wasm32, cargo test,
# and for web/: wasm-pack build, tsc, vite build. --quick skips release/web builds.
set -euo pipefail

dir="${1:?usage: scripts/check.sh <experiment-dir> [--quick]}"
quick="${2:-}"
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
  if command -v wasm-pack >/dev/null; then
    step "web: npm ci + build (wasm-pack, tsc, vite)"
    (cd web && { [[ -d node_modules ]] || npm ci --no-audit --no-fund; } && npm run build)
  else
    warn "wasm-pack not installed: skipping web build (install: cargo install wasm-pack --locked)"
  fi
fi

printf '\n\033[1;32mAll checks passed for %s\033[0m\n' "$dir"
