---
name: publish-game
description: Publish a web experiment on https://games.bjoroy.me (portal + /<name>/), or update/unpublish one — site/games.json catalogue, nginx image on oci.bjoroy.me, Helm chart, ArgoCD app-of-apps in hbjoroy/rocket-applications. Use when the user wants a game online, shared, hosted or deployed, asks why a game isn't live, or changes the hosting setup.
---

# Publish a game on games.bjoroy.me

Each published game is served at `https://games.bjoroy.me/<name>/`, and a portal at `/` lists them.
All static: one nginx image, one ArgoCD Application and one values folder per site. Read
`site/README.md` for the moving parts.

```
site/games.json ──▶ Publish games workflow (on main) ──▶ oci.bjoroy.me/games/<site>:<sha7>
                                                    └──▶ deploy PR on hbjoroy/rocket-applications
merge deploy PR ──▶ ArgoCD "games" app-of-apps ──▶ games-<site> (Deployment + Service, ns games)
Cloudflare tunnel: games.bjoroy.me ──▶ games-portal Service ──(nginx proxy /<game>/)──▶ games-<game> Service
```

## Checklist: publishing a new game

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
4. **Check locally**:
   ```bash
   site/build.sh portal && site/build.sh <name>     # stages site/out/<site>/
   node site/smoke.mjs                              # portal → every game, fails on errors/404s
   ```
   Look at the screenshots in `site/out/smoke/`. Optionally `docker build -f site/Dockerfile site/out/<name>`.
5. **Note it** in the experiment README (Decisions: "published on games.bjoroy.me").
6. **Merge to `main`** (PR from the session branch). CI builds only what changed. A change under
   `site/` rebuilds every site. The first deploy PR for a new game also creates
   `games/apps/<name>.yaml` and `games/values/<name>/values.yaml` in rocket-applications.
7. **Merge the deploy PR** in rocket-applications, and ArgoCD rolls it out.

## Updating / rolling back / removing

- **Update**: merge game changes to `main`; a deploy PR appears with the new tag.
- **Roll back**: in rocket-applications, revert the deploy PR or set `image.tag` back in
  `games/values/<name>/values.yaml`.
- **Unpublish**: remove the entry from `games.json` (rebuilds the portal), and delete
  `games/apps/<name>.yaml` + `games/values/<name>/` in rocket-applications. The app-of-apps prunes it.
- **Manual deploy without the PAT**: `node site/gitops.mjs <rocket-applications checkout> <sha7> <site>...`
  writes the same changes the workflow would; commit them on a branch there.

## Secrets the workflow needs (game-experiments → Settings → Secrets and variables → Actions)

| Secret | What | If missing |
|--------|------|-----------|
| `OCI_USERNAME`, `OCI_PASSWORD` | push login for `oci.bjoroy.me` | images are built but not pushed (warning) |
| `ROCKET_APPS_PAT` | fine-grained GitHub token: repo `hbjoroy/rocket-applications`, Contents + Pull requests read/write | no deploy PR (warning); bump the tag by hand |

The workflow's built-in `GITHUB_TOKEN` can only write to game-experiments itself, so opening a PR in
rocket-applications needs this separate token.

## Rules of thumb

- No ingress. The only public entry is the tunnel route to `games-portal`; the portal's nginx routes
  `/<game>/` (generated from `games.json` by `site/portal/build.mjs`). A game that is listed but not
  deployed yet answers 502 at its path. Use `^~` locations for proxied paths, so the portal's own
  regex locations can't catch them.
- After a deploy: `node site/smoke.mjs https://games.bjoroy.me` checks the live site end to end.

- Keep games static: no server calls. Server features (scoreboards, multiplayer) belong in one shared
  service later, routed at `games.bjoroy.me/api/` as its own Application. Don't add per-game backends.
- The chart (`site/helm/static-site`) is read from `main` by every game's Application, so a chart
  change rolls out to all games when merged. Keep it backwards compatible with existing values files.
- Don't edit `games/apps/*.yaml` by hand unless needed. `site/gitops.mjs` only touches the `tag:` line
  of existing values files, so other hand edits in values files survive.
