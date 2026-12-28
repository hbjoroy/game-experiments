---
name: publish-game
description: Publish a web experiment on https://games.bjoroy.me (portal + /<name>/), or update, roll back or unpublish one. Covers the site/games.json catalogue, nginx images (or a game's own Rust server image) on oci.bjoroy.me, the static-site Helm chart, and site/deploy/ (watched by ArgoCD). Use when the user wants a game online, shared, hosted or deployed, asks why a game isn't live, or changes the hosting setup.
---

# Publish a game on games.bjoroy.me

Each published game is served at `https://games.bjoroy.me/<name>/`, and a portal at `/` lists them.
Static files on nginx by default; a game can opt in to its own Rust server (below).
**Merging to `main` is the deploy**: nothing else to click.

```
merge to main ──▶ Publish games workflow ──▶ oci.bjoroy.me/games/<site>:<sha7>   (only changed sites)
                                         └──▶ commits the new tag to site/deploy/<site>.yaml on main
ArgoCD app "games" (rocket-applications apps/games.yaml) watches site/deploy/ ──▶ rolls out (ns games)
Cloudflare tunnel: games.bjoroy.me ──▶ games-portal Service ──(nginx proxy /<game>/)──▶ games-<game>
```

The only thing outside this repo is `apps/games.yaml` in hbjoroy/rocket-applications (set up once,
never touched again) and the single Cloudflare route above.

## Publishing a new game

1. **Web build works from the experiment root**: `cd experiments/<name> && npm ci && npm run build`
   produces `web/dist/`. The template's root `package.json` wrapper does this.
2. **Sub-path safe**: `web/vite.config.ts` has `base: "./"`. Code and HTML use relative URLs only
   (`./foo.png` or `new URL("./x", import.meta.url)`, never `/foo.png`). `localStorage` keys are
   prefixed with the game name, because every game shares the `games.bjoroy.me` origin.
3. **Add a catalogue entry** to `site/games.json`. `name` must equal the folder name under
   `experiments/`, and it becomes the URL path and image name (kebab-case).
   ```json
   { "name": "<name>", "title": "Nice Title", "blurb": "One or two sentences.", "controls": "←/→ move · Space jump" }
   ```
4. **Installable (PWA)**: copy `web/public/sw.js` and `web/src/pwa.ts` unchanged from `experiments/air-pocket`,
   call `registerOffline()` in `main.ts`, and add `web/public/manifest.json` (relative `id`, `start_url`, `scope`:
   `"./"`) with `icon-192.png`, `icon-512.png`, `icon-maskable.png` (art inside the middle 80%) and `icon-180.png`
   for iPhone, linked from `index.html` (`<link rel="manifest">`, `<link rel="apple-touch-icon">`).
5. **Check locally**:
   ```bash
   site/build.sh portal && site/build.sh <name>     # stages site/out/<site>/
   node site/smoke.mjs                              # portal → every game, fails on errors/404s
   ```
   Look at the screenshots in `site/out/smoke/`.
6. **Note it** in the experiment README (Decisions: "published on games.bjoroy.me").
7. **Merge to `main`.** A few minutes later it's live. Check with
   `node site/smoke.mjs https://games.bjoroy.me`.

## A game with its own server

For a game that needs a backend (paros: the streamed world from memory, later multiplayer):

1. A binary crate `crates/server` named `<name>_server` in the experiment's workspace, with
   pure-Rust dependencies only (axum/tokio/tower-http; no OpenSSL), so it links as a static musl
   binary with `rust-lld`. It must behave like the nginx image: port 8080 (`PORT`), everything
   under `/<name>/` (`BASE_PATH`), `/<name>` → `/<name>/`, `GET /healthz` → 200, client files from
   `WEB_DIR`, no writes to disk, runs as any non-root uid. See `experiments/paros/crates/server`.
2. Add `"server": "rust"` to its `games.json` entry.
3. `site/build.sh <name>` then stages `html/<name>/` plus `bin/{amd64,arm64}/server`, and the
   image comes from `site/Dockerfile.server` (`--build-arg GAME=<name>`, distroless static). The
   workflow does this by itself; the `static-site` chart and the portal route are unchanged.
4. Check the image locally: `docker build -f site/Dockerfile.server --build-arg GAME=<name> -t g site/out/<name>`
   and `docker run --rm -p 8080:8080 --read-only g`.

## Updating, rolling back, removing

- **Update**: merge game changes to `main`. Only the changed game is rebuilt and redeployed.
- **Roll back**: revert the `deploy: …` commit on `main` (or set `tag:` in `site/deploy/<site>.yaml`
  to an earlier one). Image tags are short commit SHAs and all stay in the registry.
- **Unpublish**: remove the entry from `games.json` (rebuilds the portal) and delete
  `site/deploy/<name>.yaml`. ArgoCD prunes the game.

## Secrets (game-experiments → Settings → Secrets and variables → Actions → Repository secrets)

`OCI_USERNAME`, `OCI_PASSWORD`: push login for `oci.bjoroy.me`. Without them, images are built but
not pushed and nothing deploys (the run shows a warning). That's all: tags are committed with the
workflow's own `GITHUB_TOKEN`.

## Rules of thumb

- Don't hand-edit `site/deploy/*.yaml` for releases; the workflow writes them (`site/gitops.mjs`
  only changes the `tag:` line of an existing file, so other hand edits survive).
- No ingress. The portal's nginx routes `/<game>/`, with routes generated from `games.json` by
  `site/portal/build.mjs`. A game listed but not deployed yet answers 502 at its path. Proxied paths
  use `^~` locations, so the portal's regex locations can't catch them.
- The chart (`site/helm/static-site`) is read from `main` by every site, so a chart change rolls
  out to all games on merge. Keep it compatible with the existing `site/deploy/*.yaml` values.
- Games are static unless they need a backend; then they get their own server as above (one process
  per game, games stay separate). Features shared by all games (sign-in, gamer tags, leaderboards) live in
  `services/api`, served at `games.bjoroy.me/api/`.
- To give a game a leaderboard, follow "Extending it" in `services/api/README.md`.
