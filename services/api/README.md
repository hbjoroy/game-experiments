# api — the shared games service

One small backend for every game on https://games.bjoroy.me, served at `/api/`. Today it does
sign-in with a bjoroy.me ID, gamer profiles and leaderboards. It is where the next shared feature goes.

Games work without it. If it is down, or a game runs anywhere else, the game plays as before and
shows no leaderboard.

## What a player sees

1. Anybody can play, signed in or not. The front page shows the top of the board and opens the full one.
2. A guest who scores gets a "Sign in to post" button. The run is kept while they sign in and is posted when they return.
3. The first time, they choose a gamer tag. It is filled in from their Authentik user name. If it is taken, a free one is suggested.
4. They stay signed in, in every game, for 90 days after their last visit.
5. They can change the tag, sign out or delete the profile with all its scores.

## How it works

```
browser ── one HttpOnly cookie ──▶ portal nginx ── /api/ ──▶ games-api ──▶ Postgres (database "games")
                                                                └──────▶ Authentik (OpenID Connect)
```

- **Sign-in** is the authorization code flow with PKCE, state and nonce, run by this server. The
  browser never holds a token, only an opaque session cookie. The database holds that cookie's SHA-256.
- **Refresh tokens** are stored encrypted. Once a day an active session trades its token for a new
  one. If Authentik says the account is gone, the session ends. If Authentik is down, nothing happens.
- **Signing out** makes the next sign-in ask who it is, because the computer may be shared.
- **Runs**: the server signs a ticket when play starts, and the score comes back with it. A ticket
  counts once, for one game, for a day.
- **Privacy**: stored are the Authentik subject (a hash), a suggested tag made from the user name,
  the tag and the runs. The email scope is not requested. If the user name is an email address, only the part
  before the `@` is used. Nothing is public before the player has confirmed a tag.

### Cheating

The game runs in the browser, so the browser reports the score. The server refuses scores no run
could reach in the time since the ticket (`Limits` in `crates/core/src/game.rs`), and takes at most 240 runs
an hour from a player. That stops casual edits, not a determined cheat. The game cores are
deterministic, so a real check is possible: send the inputs and replay them here.

## Layout

```
crates/core      pure rules: the games, tags, tickets, limits, periods
crates/server    axum server; one module per feature (auth, players, boards), all SQL in store.rs
client           the browser client: one file, served as /api/client.js, loaded by games at run time
deploy           the Authentik blueprint
```

## Extending it

- **Another game**: add an entry to `GAMES` in `crates/core/src/game.rs` (name, title, score format, limits).
  Copy `web/src/games.ts` from arcweld into the game, then call `connectGames`, place `board()` on the
  front page and `result()` on the end screen, and call `started()` and `finished(score)`.
  Colours and fonts follow the game through `--games-*` CSS variables.
- **Another kind of score**: add a variant to `Format`. The compiler and `tsc` show what is left to do. A higher number must be better.
- **Another feature** (achievements, friends, cloud saves): a migration, functions in `store.rs`, a handler module
  and a route in `app.rs`. Take `Player` as an argument to require sign-in, `Option<Player>` to allow guests.
- Every run is stored, so new boards and profile statistics can use history from day one.

## First-time setup

Do this **before** merging to `main`. Until the Secret exists the API pod waits, and games show no board.

1. **Authentik**: admin → Customization → Blueprints → Create → Internal. Paste `deploy/authentik-blueprint.yaml`,
   save, and apply. Then open Applications → Providers → Games and copy the client secret. The blueprint uses
   Authentik's default implicit-consent flow, invalidation flow and self-signed certificate.
2. **Database**: open psql on the shared Postgres, then create the role and database with a password of your own
   (letters and digits, so it fits in a URL).

   ```bash
   kubectl -n database exec -it postgres-postgresql-0 -- psql -U postgres
   ```

   ```sql
   create role games login password 'PASSWORD' connection limit 10;
   create database games owner games;
   ```

3. **Secret**: with the same password and the client secret from step 1.

   ```bash
   kubectl -n games create secret generic games-api \
     --from-literal=DATABASE_URL='postgres://games:PASSWORD@postgres-postgresql.database.svc.cluster.local:5432/games' \
     --from-literal=SECRET_KEY="$(openssl rand -hex 32)" \
     --from-literal=OIDC_CLIENT_SECRET='CLIENT_SECRET'
   ```

The tables are created at start-up. The scores are the only data that cannot be rebuilt, so include
the `games` database in the Postgres backups. Changing `SECRET_KEY` signs everybody out within a day.

## Run it locally

All settings are listed in `crates/server/src/config.rs`.

```bash
scripts/check.sh services/api                     # from the repository root
DATABASE_URL=postgres://postgres:postgres@localhost/postgres scripts/check.sh services/api   # with the Postgres tests
site/build.sh api                                 # what the image contains
```

The session cookie needs HTTPS or `localhost`. For the whole flow, serve the games' `web/dist` folders at `/<game>/` and
proxy `/api/` to the server on one origin, and set `PUBLIC_URL` to that origin.

## Decisions

- 2026-12-23 — **One shared service, not one per game.** A tag and a sign-in belong to the player, not to a game.
  It ships like a game with its own server: same image, chart and pipeline, but it is not in `games.json`.
- 2026-12-23 — **Tokens stay on the server** (backend for frontend). A script in a game can never read them, and
  the browser needs no refresh logic.
- 2026-12-23 — **The client is loaded at run time** from `/api/client.js`. Games have no build dependency on it, and all
  get a new version at once. It is custom elements with their own styles, so a game's CSS can't break it.
- 2026-12-23 — **The daily check runs in the background**, so a slow Authentik never delays a player. A closed account can
  therefore load one more page.
- 2026-12-23 — **`max_age` besides `prompt=login`** after signing out. Authentik 2026.8 honours the prompt alone only
  every other time.
- 2026-12-23 — **Postgres**, because the cluster already runs one. `sqlx` with plain SQL and embedded migrations, no ORM.
- 2026-12-23 — **Libraries**: `axum`, `tower-http` and `tokio` (as in paros), `sqlx`, `openidconnect` (checks ID tokens
  properly), `chacha20poly1305` and `hmac`/`sha2` from RustCrypto for tokens and tickets, `uuid`, `chrono`, `tracing`.
  `openidconnect` brings `rustls` with `ring`, which has C code. `site/build.sh` cross-compiles it with clang.
