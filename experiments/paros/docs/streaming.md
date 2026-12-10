# World streaming

The full town lives server-side; a device holds only what is near the player. This file is the
contract between the asset pipeline, the game rules (`crates/core`), and the client. First stage:
the "server" is static files under `web/public/world/`; a Rust service will later serve the same
paths (and add interiors and live entities), so the client must not assume files are static.

## Grid

- Square tiles of `TILE = 128` metres in local coordinates (x east, y north, metres from ORIGIN).
- Tile of a point: `(floor(x / 128), floor(y / 128))`. Key string: `"<i>_<j>"` (may be negative: `-3_2`).
- A building or tree belongs to the tile of its **anchor**: for a building, the mean of its
  footprint vertices; for a tree, its position. A footprint may reach into neighbouring tiles, so
  anything that queries "what is near p" must look at the 3×3 tiles around p.

## Files (`assets/export/stream/`, copied to `web/public/world/` for the client)

| File | Contents |
|------|----------|
| `manifest.json` | `{ "tile": 128, "base": "<hash>", "map": "<hash>", "far": "<hash>", "tiles": { "<i>_<j>": { "data": "<hash>", "model": "<hash>" or null } } }` |
| `base.json` | `world.json` without `buildings` and `trees` (terrain, elevation, paths, piers, seawalls, places, people, spawn, bounds, origin, attribution) |
| `c_<i>_<j>.json` | `{ "buildings": [...], "trees": [...] }`: the same objects as in `world.json`, in the same relative order |
| `c_<i>_<j>.glb` | Detailed house bodies of that tile (meshopt-compressed; materials Plaster, PlasterBase, Roof, Stone, Reveal, Marble, Trim; vertex-colour AO; no UVs). Absent when the tile has no modelled building |
| `far.glb` | Low-detail town: one mesh node per tile named `far_<i>_<j>` (plain extruded footprints, materials Plaster and Roof, no AO, no bevel). Shown for tiles whose detailed chunk is not loaded |
| `map.png` | Building footprints for the minimap: transparent background, 1 px per metre, covering `bounds` (north up). House `#fbfaf6`, Church `#9fb7dc`, Castle `#b49a78`, 1 px outline `#9c9688` |

- Hashes are the first 10 hex characters of the SHA-256 of the file. The client requests
  `<file>?v=<hash>`, so every file but `manifest.json` can be cached forever.
- Only tiles with at least one building or tree are listed. A tile not in the manifest is empty.
- `world.json` stays the full dataset (tests and tools read it); the client no longer loads it.
- Layers planned later, same grid and manifest: `interior` (per building, fetched at its door) and
  `live` (players and moving things, pushed over a connection for the tiles a player is near).

## Game rules (`crates/core`, `crates/web`)

- `World::from_json(world.json text)` keeps working (buildings and trees are optional in the
  file); everything it contains counts as loaded. This is what tests use.
- `World::with_chunk(self, ChunkId, &str chunk json) -> Result<World, WorldError>` and
  `World::without_chunk(self, ChunkId) -> World` are pure; the shell calls them.
- `World::ready_at(&self, p: Vec2) -> bool`: whether the 3×3 tiles around `p` are loaded (always
  true for a world built whole from `world.json`).
- wasm `Game`: constructor takes the text of `base.json`; `load_chunk(i, j, json)`,
  `drop_chunk(i, j)`, `ready() -> bool`. While the player's surroundings are not ready, `advance`
  does not step the simulation (the player waits for the world rather than walking through walls).
- For a tile absent from the manifest the client calls `load_chunk(i, j, "{}")`.

## Client

- Loads `manifest.json`, `base.json`, `far.glb`, `map.png`, shared props and tree models up front.
- Keeps detailed chunks within `NEAR` metres of the player (start with 2 tiles in every direction),
  releases those beyond `NEAR + 1 tile` (hysteresis), least recently used first when over budget.
  Releasing disposes geometries and calls `drop_chunk`.
- A tile shows either its detailed chunk or its `far_<i>_<j>` mesh, never both.
