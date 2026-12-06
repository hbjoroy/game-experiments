# site — games.bjoroy.me

Publishes the browser games to **https://games.bjoroy.me**: a portal page at `/` and each game at
`/<name>/`. Static files only for now, with no server.

```
games.json            the catalogue: which games are published (name, title, blurb, controls)
build.sh <site>       stage a site into out/<site>/ (portal, or a game built from experiments/<name>)
Dockerfile            nginx-unprivileged image for one staged site (COPY only, multi-arch)
nginx/default.conf.template  shared nginx config; the portal's copy also gets the /<game>/ proxy routes
portal/build.mjs      renders the portal page from games.json
smoke.mjs             local check: portal → every staged game in Chromium, no errors/404s
plan.mjs              which sites a commit must rebuild
gitops.mjs            writes image tags (and, for new sites, Applications) into rocket-applications
helm/static-site/     the chart every site is deployed with (Deployment + Service, no ingress)
```

## How it ships

```
push to main ─▶ Publish games workflow ─▶ oci.bjoroy.me/games/<site>:<sha7>  (amd64 + arm64)
            └─▶ deploy PR on hbjoroy/rocket-applications (games/values/<site>/values.yaml)
merge PR ─▶ ArgoCD app-of-apps "games" ─▶ games-<site> Applications in namespace "games"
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
- **Config lives in rocket-applications** (`apps/games.yaml`, `games/`), as for the other apps. The
  chart lives here and is read from `main`. See `games/README.md` there for the one-time setup
  (secrets, Cloudflare hostname).

## Publish a game

Full checklist: `.claude/skills/publish-game/SKILL.md`. In short:

1. Make sure `npm ci && npm run build` works in `experiments/<name>/` and the web build uses
   `base: "./"` (the template does).
2. Add it to `games.json`.
3. Merge to `main`. The first deploy PR also creates `games/apps/<name>.yaml` and its values file in
   rocket-applications. Merge that PR, and the game is live at `https://games.bjoroy.me/<name>/`.

## Try it locally

```bash
site/build.sh portal && site/build.sh air-pocket
node site/smoke.mjs                                  # portal + games in headless Chromium
docker build -f site/Dockerfile -t games-air-pocket site/out/air-pocket
docker run --rm -p 8080:8080 games-air-pocket       # http://localhost:8080/air-pocket/
node site/smoke.mjs https://games.bjoroy.me          # the same check against the live site
```

## Later: server features

Scoreboards and multiplayer: add one shared service (for example `services/games-api`, with its own
image and Application) routed at `games.bjoroy.me/api/`. The static sites stay unchanged, and games
talk to it with relative `/api/` URLs.
