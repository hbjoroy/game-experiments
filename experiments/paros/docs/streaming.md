# World streaming

The full town lives server-side; a device holds only what is near the player. This file is the
contract between the asset pipeline, the game rules (`crates/core`), and the client. The files
are built into `web/public/world/` and served by the game's Rust server (`crates/server`, see
"Server" below) at the same paths a static host would use; interiors and live entities will come
from the same server later, so the client must not assume files are static.

## Grid

- Square tiles of `TILE = 128` metres in local coordinates (x east, y north, metres from ORIGIN).
- Tile of a point: `(floor(x / 128), floor(y / 128))`. Key string: `"<i>_<j>"` (may be negative: `-3_2`).
- A building, tree, parked vehicle or surveyed barrier belongs to the tile of its **anchor**: for a
  building, the mean of its footprint vertices; for a tree or a vehicle, its position; for a
  barrier (wall, hedge, kerb), the mean of its points. A footprint may reach into neighbouring tiles, so
  anything that queries "what is near p" must look at the 3×3 tiles around p.

## Files (`assets/export/stream/`, copied to `web/public/world/` for the client)

| File | Contents |
|------|----------|
| `manifest.json` | `{ "tile": 128, "base": "<hash>", "map": "<hash>", "far": "<hash>", "tiles": { "<i>_<j>": { "data": "<hash>", "model": "<hash>" or null } }, "backdrop": { "image": "<hash>", "origin": [x, y], "cell": 64, "cols", "rows", "landmarks": [...] } }` (`backdrop` since 2026-12-20, absent from older builds) |
| `base.json` | `world.json` without `buildings`, `trees`, `vehicles`, `barriers`, `boats`, `shopfronts` and `terraces` (terrain, elevation, paths, piers, seawalls, places, people, spawn, landmarks, bounds, origin, attribution) |
| `c_<i>_<j>.json` | `{ "buildings": [...], "trees": [...], "vehicles": [...], "barriers": [...], "boats": [...], "shopfronts": [...], "terraces": [...] }`: the same objects as in `world.json`, in the same relative order. Every key but `buildings` and `trees` is left out when the tile has none; a reader treats any missing key as an empty list |
| `c_<i>_<j>.glb` | Detailed house bodies of that tile (meshopt-compressed; materials Plaster, PlasterBase, Roof, Stone, Reveal, Marble, Trim, and on hand-described houses Tile, Screed, Render, Wood, Paint, Fabric, Terracotta, Glass, Leaf, and Rail, Shade, DoorWood (white railings and balcony slabs without AO, the arched recess, its door; also on railed roofs); vertex-colour AO; no UVs). Absent when the tile has no modelled building |
| `far.glb` | Low-detail town: one mesh node per tile named `far_<i>_<j>` (plain extruded footprints, materials Plaster and Roof, no AO, no bevel). Shown for tiles whose detailed chunk is not loaded |
| `backdrop.png` | The distant backdrop's heights (2026-12-20, `crop_dem.py`): Copernicus GLO-30 sampled every `cell` metres on the local grid from `origin` (south-west corner), Terrarium RGB (height + 32768 = R·256 + G + B/256, whole metres), the image's top row the southern edge. About 23 kB. Fetched after the first frame; nothing waits for it. `backdrop.json` beside it is its source description; the client reads the same fields from the manifest |
| `map.png` | Building footprints for the minimap: transparent background, 1 px per metre, covering `bounds` (north up). House `#fbfaf6`, Church `#9fb7dc`, Castle `#b49a78`, 1 px outline `#9c9688` |

- Hashes are the first 10 hex characters of the SHA-256 of the file. The client requests
  `<file>?v=<hash>`, so every file but `manifest.json` can be cached forever.
- Only tiles with at least one building, tree, vehicle, barrier, boat, shopfront or terrace are listed. A tile not in the manifest is empty.
- A vehicle is `{ "id": "<survey>/<spot>", "kind": "Car" | "Van" | "Scooter", "pos": [x, y], "heading": radians }`:
  `pos` is the centre of its footprint on the ground, `heading` the direction of its front
  (counter-clockwise from east, like the player's). Its body is a box of the per-kind size in
  `VehicleKind::size` (`crates/core/src/world.rs`), which `osm_to_world.py` (`VEHICLE_SIZE`) and
  `blender_vehicles.py` (`SIZE`) repeat; the three must agree.
- A barrier is `{ "id": "<survey>/<item>[-<n>]" | "yards/<k>-<n>", "kind": "Wall" | "Hedge" | "Kerb",
  "height": metres, "points": [[x, y], ...] }`: a surveyed centre line (spawn-area.json `walls`, trusted
  items only; a stretch that ran into a building is cut there and numbered) or one of the low walls the
  converter draws round private yards (`yards/...`, 1.3–1.8 m, with gate gaps). No barrier stands on a
  road, street, lane or steps: the converter clips each where its body would reach a path's surface
  (suffix `-s<n>` on the stretches left). Core cuts each segment into pieces of at most `BARRIER_PIECE`
  (2 m since 2026-12-12; 6 m before), each an oriented rectangle `BarrierKind::thickness` wide (Wall
  0.45, Hedge 1.0, Kerb 0.25 m) whose top is the ground at its centre plus `height`. The client
  (`render/barriers.ts`) draws each barrier as one continuous body sampled every metre or less, its top
  following the ground; it differs from core's pieces by at most the slope over a metre. A barrier is at
  most half its length from its anchor, far less than a tile, so the 3×3 rule above still finds it.
- A boat (2026-12-12) is `{ "id": "<row>/<k>" | "<boat>", "kind": "Varka" | "Caique" | "Rib" | "Yacht" |
  "Cruiser", "berth": "Afloat" | "Ashore", "pos": [x, y], "heading": radians, "length": metres }`, in the tile
  of `pos` (midships). Its outline and deck height scale with `length` from `BoatKind::hull` (core), which
  `osm_to_world.py` (`BOAT_HULL`), `blender_boats.py` (`HULL`) and `web/src/render/boats.ts` (`HULL`) repeat.
  It is solid: its deck is `SEA_LEVEL` + deck height afloat, or the ground + `CRADLE` (0.45 m) + draft + deck
  height ashore. A boat is at most 22 m long, far less than a tile, so the 3×3 rule finds it.
- A shopfront is `{ "id", "kind", "name" | null, "source": "OpenStreetMap" | "Overture" | null, "pos", "z",
  "facing", "width", "height", "terrace", "colour", "awning": "Plain" | "Stripes" | "Cream" | "None" }` in the
  tile of `pos` (the middle of the front on its wall); a covered terrace is `{ "id", "style": "Reeds" | "Vine",
  "polygon", "z", "height" }` in the tile of the mean of its outline. Both are drawn only (the rules do not see
  them), per tile in at most three merged meshes (`render/shopfronts.ts`), the signs on one canvas atlas per tile.
- `seawalls` and `piers` in `base.json` (2026-12-20) decide land and water at the shore, finer than the 2 m
  raster: a seawall is a polyline with the land on its left and the water on its right (like the OSM
  coastline); the surveyed quays of `assets/source/harbours.json` come first, then the OSM coastline and walls
  away from them. Within `SHORE_SNAP` (3 m) of a seawall its side decides (at a corner the two segments' right
  normals summed; at an open end no decision), so the quay face is a straight line wherever the raster draws
  steps. A pier (`{ "kind": "Area", "polygon" }` or `{ "kind": "Line", "points" }`) is its outline: inside it
  is pier deck, and a raster pier cell outside every outline takes its nearest non-pier neighbour. Core
  (`shore.rs`, `World::ground_at`), the converter (`ground_at`, boat mooring) and the client (`shoreline.ts`,
  the ground mesh snaps its water-side vertices onto the line; `shore.ts` puts the wall's water face on it)
  share these rules.
- A building with a shopfront lists them (2026-12-20): `"shopfronts": [{ "a": [x, y], "b": [x, y], "clear": 3.6 }]`,
  each front's ends on its wall widened 0.4 m, and how high above the street its sign and awning reach. The
  client's generic shutters and doors stay off that stretch below `clear` on every such building.
- A building may carry `"roof_edge": "Railing"` (2026-12-20, survey `storeys` operations): Blender puts a
  white bar railing round its roof.
- `landmarks` in `base.json` (2026-12-12): `[{ "kind": "Araucaria", "pos", "size", "turn" }]`, trees seen from
  everywhere. The client draws them from the base, in every tile near or far; each is also in its tile's
  `trees`, where the rules find its trunk (the client skips it there).
- A building may carry `parts` (`[{ "kind": "Parapet" | "Rooftop", "top", "footprint" }]`: solids on its roof,
  the home's parapet walls, rooftop rooms and chimneys) and `detail` (what Blender needs to model a hand-described
  house: terrace finishes, rooms, openings, balcony, furniture; the client reads only `detail.door`).
- **Why barriers are streamed like vehicles** (2026-12-11): they are solid, so the rules need them
  wherever the player can be, and the 3×3 chunk lookup is already how the rules find solids. Putting
  them in `base.json` would make every query scan them all (or need a second index) and grow the
  base file with every survey; in the tiles they load and unload with the houses they stand by.
- `world.json` stays the full dataset (tests and tools read it); the client no longer loads it.
- Layers planned later, same grid and manifest: `interior` (per building, fetched at its door) and
  `live` (players and moving things, pushed over a connection for the tiles a player is near).

## Game rules (`crates/core`, `crates/web`)

- `World::from_json(world.json text)` keeps working (buildings, trees, vehicles and barriers are
  optional in the file); everything it contains counts as loaded. This is what tests use.
- Parked vehicles are solid: the rules see buildings and vehicles alike as a `Solid` (a footprint
  polygon and an absolute top), so a vehicle is walked into, vaulted or climbed and stood on like
  a low wall. A vehicle's top is the ground height at its centre plus its kind's body height.
- Walls and hedges are solid the same way (`Contact::Solid`: one `Solid` per piece); kerbs are
  `Contact::StepOver` and never stop the player.
- `World::with_chunk(self, ChunkId, &str chunk json) -> Result<World, WorldError>` and
  `World::without_chunk(self, ChunkId) -> World` are pure; the shell calls them.
- `World::ready_at(&self, p: Vec2) -> bool`: whether the 3×3 tiles around `p` are loaded (always
  true for a world built whole from `world.json`).
- wasm `Game`: constructor takes the text of `base.json`; `load_chunk(i, j, json)`,
  `drop_chunk(i, j)`, `ready() -> bool`. While the player's surroundings are not ready, `advance`
  does not step the simulation (the player waits for the world rather than walking through walls).
- For a tile absent from the manifest the client calls `load_chunk(i, j, "{}")`.

## Client

- Loads `manifest.json`, `base.json`, `far.glb`, `map.png`, shared props, tree, vehicle and boat models up front;
  `backdrop.png` after the first frame (one mesh, one draw call, `render/backdrop.ts`).
- Vehicles are instanced per tile from `models/vehicles.glb` (objects Hatchback, Saloon, Van,
  Scooter; front along +x, origin at the ground centre, so a model turns by the core heading about
  three's y axis unchanged; materials Body, Glass, Tyre, Trim, Light, TailLight, Rim). The body
  colour is hashed from the vehicle id.
- Boats are instanced per tile from `models/boats.glb` (objects Varka, Caique, Rib, Yacht, Cruiser and
  Cradle; bow along +x, origin midships on the waterline; scaled by length over the hull length; the Band,
  and on caiques the Hull and Cabin, tinted per boat from its id). Shopfronts and covered terraces are built
  per tile (see above) and disposed with it; the sign material and its atlas belong to the tile.
- Barriers are built per tile as one merged mesh per material (whitewashed wall and coping,
  vertex-coloured hedge foliage, kerb) and disposed with the tile.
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
