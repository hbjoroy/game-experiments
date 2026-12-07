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
gitops.mjs            writes the image tag into deploy/<site>.yaml (creates it for a new site)
deploy/               one ArgoCD Application per site: what is live (written by CI)
helm/static-site/     the chart every site is deployed with (Deployment + Service, no ingress)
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
