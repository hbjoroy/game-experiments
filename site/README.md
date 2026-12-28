# site — games.bjoroy.me

Publishes the browser games to **https://games.bjoroy.me**: a portal page at `/` and each game at
`/<name>/`. Sites are static files on nginx, except games that opt in to their own Rust server
(`"server": "rust"` in `games.json`; today: paros).

```
games.json            the catalogue: which games are published (name, title, blurb, controls, optional server)
build.sh <site>       stage a site into out/<site>/ (portal, or a game built from experiments/<name>)
Dockerfile            nginx-unprivileged image for one staged site (COPY only, multi-arch)
Dockerfile.server     image for a game with its own server: static musl binary on distroless (COPY only)
nginx/default.conf.template  shared nginx config; the portal's copy also gets the /<game>/ proxy routes
portal/build.mjs      renders the portal page from games.json
smoke.mjs             local check: portal → every staged game in Chromium, no errors/404s
plan.mjs              which sites a commit must rebuild
gitops.mjs            writes the image tag into deploy/<site>.yaml (creates it for a new site)
deploy/               one ArgoCD Application per site: what is live (written by CI)
helm/static-site/     the chart every site is deployed with (Deployment + Service, no ingress), server games too
```

## How it ships

```
push to main ─▶ Publish games workflow ─▶ oci.bjoroy.me/games/<site>:<sha7>  (amd64 + arm64)
            └─▶ commit: site/deploy/<site>.yaml gets the new tag (on main)
ArgoCD app "games" watches site/deploy/ ─▶ games-<site> Applications in namespace "games"
```

- **One image, one Application, one folder per site.** Each game deploys, rolls back and scales on
  its own. A change under `experiments/<game>/` rebuilds only that game, and a change under `site/`
  rebuilds everything.
- **Routing without an ingress:** the Cloudflare tunnel (cloudflared runs in the cluster) sends
  `games.bjoroy.me` to the portal Service. The portal's nginx proxies `/<game>/` to
  `games-<game>.games.svc.cluster.local`, with routes generated from `games.json`. Each game image
  serves its files under `/<game>/`, so paths pass through unchanged, and Vite's `base: "./"` keeps
  asset URLs relative. A new game needs no Cloudflare or cluster change: the portal is rebuilt
  with it.
- **Everything lives here.** Outside this repo there is only `apps/games.yaml` in
  hbjoroy/rocket-applications (ArgoCD's pointer to `site/deploy/`, set up once) and the Cloudflare
  route `games.bjoroy.me` → `http://games-portal.games.svc.cluster.local:80`. Secrets needed:
  `OCI_USERNAME` and `OCI_PASSWORD` (push to oci.bjoroy.me).

## Publish a game

Full checklist: `.claude/skills/publish-game/SKILL.md`. In short:

1. Make sure `npm ci && npm run build` works in `experiments/<name>/` and the web build uses
   `base: "./"` (the template does).
2. Add it to `games.json`.
3. Merge to `main`. That's the deploy: a few minutes later it's live at
   `https://games.bjoroy.me/<name>/`.

## Games with their own server

A game marked `"server": "rust"` in `games.json` ships its own server instead of nginx. The
experiment has a crate `<name>_server` (a binary, pure-Rust dependencies only) that serves the web
build under `/<name>/` and answers `GET /healthz` on port 8080, exactly like the nginx image, so the
portal's proxy route, the Service and the `static-site` chart stay as they are.

- `site/build.sh <name>` stages `html/<name>/` (the web build, as for nginx) and
  `bin/{amd64,arm64}/server`: static binaries cross-compiled for `x86_64-unknown-linux-musl` and
  `aarch64-unknown-linux-musl` with `rust-lld` (the targets are added with rustup if missing).
- `site/Dockerfile.server` (build arg `GAME=<name>`) copies the binary for `TARGETARCH` and the web
  build onto `gcr.io/distroless/static-debian13:nonroot` and sets `BASE_PATH=/<name>`,
  `WEB_DIR=/srv/html/<name>`. No compilation inside the image build, so arm64 needs no emulation.
- The workflow picks the Dockerfile and installs the musl targets for such games; nothing changes
  for the others.
- The chart's `nginx` container name and its two emptyDirs are harmless for a server image (it writes
  nothing). The default resources fit paros (13 MB resident, 28 MB peak at start-up against 16Mi
  requested / 64Mi limit); a game that needs more sets `resources` in its `site/deploy/<name>.yaml`
  `valuesObject`.

## The shared API

`services/api` is served at `/api/`: sign-in, gamer profiles and leaderboards for every game. It ships like a
server game (`site/build.sh api`, `Dockerfile.server`, the same chart) but is not in `games.json`. Its route is
built into `portal/build.mjs`, and its settings come from `gitops.mjs`. It needs the Secret `games-api` in namespace
`games`. Design, setup and how to add a leaderboard to a game: `services/api/README.md`.

## Try it locally

```bash
site/build.sh portal && site/build.sh air-pocket
node site/smoke.mjs                                  # portal + games in headless Chromium
docker build -f site/Dockerfile -t games-air-pocket site/out/air-pocket
docker run --rm -p 8080:8080 games-air-pocket       # http://localhost:8080/air-pocket/
site/build.sh paros                                  # a server game: web build + musl binaries
docker build -f site/Dockerfile.server --build-arg GAME=paros -t games-paros site/out/paros
docker run --rm -p 8080:8080 --read-only games-paros # http://localhost:8080/paros/
node site/smoke.mjs https://games.bjoroy.me          # the same check against the live site
```

## Server features

A game that needs a backend (world data, later multiplayer) gets its own server as above: one
process per game, games stay separate. Features shared across games belong in the shared API.
