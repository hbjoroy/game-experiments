# World streaming

The full town lives server-side; a device holds only what is near the player. This file is the
contract between the asset pipeline, the game rules (`crates/core`), and the client. The files
are built into `web/public/world/` and served by the game's Rust server (`crates/server`, see
"Server" below) at the same paths a static host would use; interiors and live entities will come
from the same server later, so the client must not assume files are static.

## Grid

- Square tiles of `TILE = 128` metres in local coordinates (x east, y north, metres from ORIGIN).
- Tile of a point: `(floor(x / 128), floor(y / 128))`. Key string: `"<i>_<j>"` (may be negative: `-3_2`).
- A building, tree or parked vehicle belongs to the tile of its **anchor**: for a building, the
  mean of its footprint vertices; for a tree or a vehicle, its position. A footprint may reach into neighbouring tiles, so
  anything that queries "what is near p" must look at the 3×3 tiles around p.

## Files (`assets/export/stream/`, copied to `web/public/world/` for the client)

| File | Contents |
|------|----------|
| `manifest.json` | `{ "tile": 128, "base": "<hash>", "map": "<hash>", "far": "<hash>", "tiles": { "<i>_<j>": { "data": "<hash>", "model": "<hash>" or null } } }` |
| `base.json` | `world.json` without `buildings`, `trees` and `vehicles` (terrain, elevation, paths, piers, seawalls, places, people, spawn, bounds, origin, attribution) |
| `c_<i>_<j>.json` | `{ "buildings": [...], "trees": [...], "vehicles": [...] }`: the same objects as in `world.json`, in the same relative order. `vehicles` is left out when the tile has none; a reader treats any missing key as an empty list |
| `c_<i>_<j>.glb` | Detailed house bodies of that tile (meshopt-compressed; materials Plaster, PlasterBase, Roof, Stone, Reveal, Marble, Trim; vertex-colour AO; no UVs). Absent when the tile has no modelled building |
| `far.glb` | Low-detail town: one mesh node per tile named `far_<i>_<j>` (plain extruded footprints, materials Plaster and Roof, no AO, no bevel). Shown for tiles whose detailed chunk is not loaded |
| `map.png` | Building footprints for the minimap: transparent background, 1 px per metre, covering `bounds` (north up). House `#fbfaf6`, Church `#9fb7dc`, Castle `#b49a78`, 1 px outline `#9c9688` |

- Hashes are the first 10 hex characters of the SHA-256 of the file. The client requests
  `<file>?v=<hash>`, so every file but `manifest.json` can be cached forever.
- Only tiles with at least one building, tree or vehicle are listed. A tile not in the manifest is empty.
- A vehicle is `{ "id": "<survey>/<spot>", "kind": "Car" | "Van" | "Scooter", "pos": [x, y], "heading": radians }`:
  `pos` is the centre of its footprint on the ground, `heading` the direction of its front
  (counter-clockwise from east, like the player's). Its body is a box of the per-kind size in
  `VehicleKind::size` (`crates/core/src/world.rs`), which `osm_to_world.py` (`VEHICLE_SIZE`) and
  `blender_vehicles.py` (`SIZE`) repeat; the three must agree.
- `world.json` stays the full dataset (tests and tools read it); the client no longer loads it.
- Layers planned later, same grid and manifest: `interior` (per building, fetched at its door) and
  `live` (players and moving things, pushed over a connection for the tiles a player is near).

## Game rules (`crates/core`, `crates/web`)

- `World::from_json(world.json text)` keeps working (buildings, trees and vehicles are optional in
  the file); everything it contains counts as loaded. This is what tests use.
- Parked vehicles are solid: the rules see buildings and vehicles alike as a `Solid` (a footprint
  polygon and an absolute top), so a vehicle is walked into, vaulted or climbed and stood on like
  a low wall. A vehicle's top is the ground height at its centre plus its kind's body height.
- `World::with_chunk(self, ChunkId, &str chunk json) -> Result<World, WorldError>` and
  `World::without_chunk(self, ChunkId) -> World` are pure; the shell calls them.
- `World::ready_at(&self, p: Vec2) -> bool`: whether the 3×3 tiles around `p` are loaded (always
  true for a world built whole from `world.json`).
- wasm `Game`: constructor takes the text of `base.json`; `load_chunk(i, j, json)`,
  `drop_chunk(i, j)`, `ready() -> bool`. While the player's surroundings are not ready, `advance`
  does not step the simulation (the player waits for the world rather than walking through walls).
- For a tile absent from the manifest the client calls `load_chunk(i, j, "{}")`.

## Client

- Loads `manifest.json`, `base.json`, `far.glb`, `map.png`, shared props, tree and vehicle models up front.
- Vehicles are instanced per tile from `models/vehicles.glb` (objects Hatchback, Saloon, Van,
  Scooter; front along +x, origin at the ground centre, so a model turns by the core heading about
  three's y axis unchanged). The body colour is hashed from the vehicle id.
- Keeps detailed chunks within `NEAR` metres of the player (start with 2 tiles in every direction),
  releases those beyond `NEAR + 1 tile` (hysteresis), least recently used first when over budget.
  Releasing disposes geometries and calls `drop_chunk`.
- A tile shows either its detailed chunk or its `far_<i>_<j>` mesh, never both.

## Server

`crates/server` (`paros_server`, axum + tokio + tower-http) serves the client and these files at the
same paths the static image used, so the client needs no change: `<base>/` (default `/paros/`) is
the Vite build, `<base>/world/<file>` the stream.

- The stream directory is read **once at start** into an immutable in-memory store shared by every
  connection (`Arc`, bodies as `bytes::Bytes`): one copy of the world however many players. Each
  file's hash is computed there (the same 10-hex SHA-256 prefix as the manifest), and JSON files
  are compressed once to brotli and gzip.
- `manifest.json`: `no-cache`. Any other file: `public, max-age=31536000, immutable` when requested
  as `?v=<its hash>`, otherwise `no-cache`. Always a strong `ETag` (per encoding: `"<hash>"`,
  `"<hash>-br"`, `"<hash>-gz"`); `If-None-Match` with any of them answers 304. Content types
  `application/json`, `model/gltf-binary`, `image/png`; unknown names 404 (names are looked up in
  the store, never joined to a path).
- `index.html` and other client files: `no-cache`; `assets/` (content-hashed by Vite) immutable.
  `GET /healthz` answers `ok` for the Kubernetes probes.
- What a request gets is decided by pure functions (`world.rs`, `statics.rs`) with unit tests; the
  axum handlers only translate.

Decided for later (not built yet):

- **One process per game**; games do not share a server.
- **Multi-user**: a WebSocket per player at `<base>/live`. Per player the server keeps only a
  position and an area of interest, the same 3×3 / 5×5 tile sets the client streams by. Entity
  updates are grouped per tile and broadcast to the players interested in that tile. The server
  runs the same `paros_core` rules as referee, fed with the players' inputs.
- **Interiors**: another layer of the same store, keyed by building id, fetched at the door.
