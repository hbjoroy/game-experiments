# site/deploy — what runs on games.bjoroy.me

One ArgoCD Application per site (`portal.yaml`, `<game>.yaml`). ArgoCD's `games` app
(`apps/games.yaml` in hbjoroy/rocket-applications) watches this folder on `main`, so a commit
here is a deploy.

- The **Publish games** workflow writes these files after pushing new images, so you don't
  edit them for normal releases.
- **Roll back** by reverting a `deploy: …` commit, or by setting `tag:` back by hand.
- **Remove a game** by deleting its file here and its entry in `site/games.json`. ArgoCD prunes it.
