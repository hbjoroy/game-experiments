#!/usr/bin/env bash
# Scaffold a new experiment from templates/rust-game.
#
#   scripts/new-experiment.sh <kebab-name> [--no-web] [--no-native] [--summary "text"]
#
# Copies the template to experiments/<name>, renames template_game/template-game,
# drops unwanted shells, and registers the experiment in experiments/README.md.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
template="$root/templates/rust-game"

usage() { sed -n '2,7p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 1; }

[[ $# -ge 1 ]] || usage
name="$1"; shift
web=1; native=1; summary="TBD"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-web) web=0 ;;
    --no-native) native=0 ;;
    --summary) summary="${2:?--summary needs text}"; shift ;;
    *) usage ;;
  esac
  shift
done

[[ "$name" =~ ^[a-z][a-z0-9]*(-[a-z0-9]+)*$ ]] || { echo "name must be kebab-case, e.g. orbit-golf" >&2; exit 1; }
snake="${name//-/_}"
dest="$root/experiments/$name"
[[ ! -e "$dest" ]] || { echo "$dest already exists" >&2; exit 1; }

mkdir -p "$dest"
tar -C "$template" --exclude=target --exclude=node_modules --exclude=dist --exclude='web/src/wasm' -cf - . | tar -C "$dest" -xf -

# Rename identifiers in every text file.
grep -rlI --null -e template_game -e template-game "$dest" | xargs -0 sed -i \
  -e "s/template_game/${snake}/g" -e "s/template-game/${name}/g"

if [[ $web -eq 0 ]]; then
  rm -rf "$dest/crates/web" "$dest/web"
  sed -i "/^\[profile.release.package.\"${snake}_web\"\]/,/^$/d" "$dest/Cargo.toml"
fi
[[ $native -eq 1 ]] || rm -rf "$dest/crates/native"

targets=()
[[ $web -eq 1 ]] && targets+=("web")
[[ $native -eq 1 ]] && targets+=("native")
[[ ${#targets[@]} -gt 0 ]] || targets=("core only")
target_list="$(printf '%s, ' "${targets[@]}")"; target_list="${target_list%, }"

sed -i "s/^- YYYY-MM-DD — Started from/- $(date +%F) — Started from/" "$dest/README.md"
sed -i "s/^\*\*Status:\*\* prototype · \*\*Targets:\*\*.*/**Status:** prototype · **Targets:** ${target_list}/" "$dest/README.md"
printf '| [%s](%s/) | %s | prototype | %s |\n' "$name" "$name" "$target_list" "$summary" >> "$root/experiments/README.md"

# Renaming can change import order; normalise formatting.
(cd "$dest" && cargo fmt --all)

# Fresh lockfile for this experiment (keeps the template's resolved versions where possible).
(cd "$dest" && cargo generate-lockfile --offline >/dev/null 2>&1 || cargo generate-lockfile >/dev/null)

echo "Created experiments/$name ($target_list)"
echo "Next: cd experiments/$name && cargo test --workspace"
