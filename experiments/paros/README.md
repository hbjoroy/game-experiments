# paros

> A third-person stroll through Parikia, Paros: the real town from OpenStreetMap, free-running
> over whitewashed rooftops, and the people who slowly get to know you.

**Status:** prototype (first vertical slice) · **Targets:** web (wasm + three.js)

## Goal

You are a part-time resident who arrives in Parikia for the summer. The long arc is getting to know the
town and its people. Later layers (stories, seasons, more of the island) will be added on top.

The question for this first slice: **can we build a believable Parikia from real map data and move through
it the way open-world games do (jog, sprint, climb, leap from roof to roof), on a clean functional core?**
Done means: the real street layout and buildings, a playable character with parkour movement, a few locals
to talk to, and places to discover. All of that is in this slice.

## Run

```bash
cargo test --workspace                 # rules (movement, conversations, discovery, real-map sanity), server
npm install && npm run dev             # browser (forwards to web/)
```

The game's own server (`crates/server`, what https://games.bjoroy.me/paros/ runs): it serves the built client
and the streamed world from memory at `http://localhost:8080/paros/`.

```bash
npm run build                          # web/dist/, with the stream under web/dist/world/
cargo run --release -p paros_server    # PORT=8080 BASE_PATH=/paros WEB_DIR=web/dist WORLD_DIR=<WEB_DIR>/world
node crates/server/smoke.mjs           # headless Chromium against it: canvas, tiles streamed, no errors or 404s
curl -sI 'http://localhost:8080/paros/world/manifest.json'   # cache-control: no-cache, etag, ...
```

`RUST_LOG=debug` for more than one line per request. Shipping it as an image: `site/build.sh paros` (static
musl binaries for amd64 and arm64) and `site/Dockerfile.server`; see `site/README.md`.

Controls: **WASD** move (camera-relative) · **mouse** look (click to capture) · **wheel** zoom ·
**Shift** free-run (run up walls, vault, leap off roof edges) · **Space** jump / kick off a wall ·
**X** let go of a wall · **E** talk / continue · **C** walk ↔ jog · **J** journal. Gamepad: left stick,
right stick, A jump, X talk, B let go, RT sprint.

Touch (phone or tablet, landscape): **left thumb** anywhere on the left half is a joystick (a little =
stroll, full = jog, past the ring = free-run, the ring glows) · **right thumb** drag to look, pinch to
zoom · **Jump** · **Free-run** toggle (stays on until you let go of the stick) · **Talk/Next** and **Let go**
appear when they apply · **Journal** under the map. Phones get `?lite` rendering unless `?full` is given.

Development URL parameters: `?play` skips the title, and `?at=kastro` (any place id from
`assets/source/story.json`) or `?at=-80,10` (metres east, north of the origin) starts you somewhere else.
`?stats` publishes what the device holds as `window.__stream` (detailed tiles, GPU geometries and
textures, triangles held and drawn and draw calls per frame; always on under `vite dev`), and `?near=7` makes the
detailed town reach 7 tiles instead of 2 (about the whole town), for comparing memory. `?view=-45,0.1,2` aims the
camera (yaw in degrees counter-clockwise from east, pitch in radians down, zoom in wheel steps out) and
`?backdrop=0` leaves out the distant hills.

The client streams the town (`docs/streaming.md`): `npm run dev` and `npm run build` first copy
`assets/export/stream/` to `web/public/world/` (ignored by git), which is served at `world/` beside the page.

Regenerate the world after changing the map extract or the story:

```bash
python3 assets/scripts/osm_to_world.py --preview /tmp/parikia.png   # needs shapely (pip install -r assets/scripts/requirements.txt); --preview needs Pillow
```

Street textures (CC0 photo scans, see "Street reference" below) are committed in `assets/export/textures/`.
To rebuild them (downloads the source scans into an ignored cache; needs Pillow):

```bash
python3 assets/scripts/make_textures.py
```

The streamed town (`assets/export/stream/`: one data file and one house model per 128 m tile, a low-detail
far model, the minimap image and a manifest; see `docs/streaming.md`) and the shared models
(`assets/export/models/props.glb`, `trees.glb`, `vehicles.glb`) are committed. Rebuild them after regenerating `world.json`
(needs Blender 4.2 LTS on PATH, Pillow and npx; about 3 min):

```bash
./assets/scripts/build_models.sh
```

Add `?lite` to the URL to turn off post-processing (corner shading and colour grade) on slow devices.

The elevation crop is committed in `assets/source/dem/` (`copernicus-glo30.png` + `.json`, Copernicus GLO-30). To
cut it again (or wider after changing the bbox; downloads the 1-degree tile into an ignored cache, needs
`tifffile` and `imagecodecs`):

```bash
python3 assets/scripts/crop_dem.py
```

The extra building footprints (`assets/source/ms-buildings.geojsonl.gz`) are the features of Microsoft's Global
ML Building Footprints inside the bbox, cut from the Greece file for quadkey 122100233 (listed in
`https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv`).

## Structure

- `assets/source/parikia.osm.gz` — raw OpenStreetMap extract of central Parikia (bbox in the script)
- `assets/source/ms-buildings.geojsonl.gz` — Microsoft ML building footprints in the bbox (ODbL)
- `assets/source/dem/` — Copernicus GLO-30 elevation cropped to the bbox (Terrarium-encoded PNG + georeference JSON)
- `assets/scripts/crop_dem.py` — Copernicus GLO-30 tile → `assets/source/dem/copernicus-glo30.png/.json` (the map) and
  `backdrop.png/.json` (the land out to about 6 km, every 64 m, with its landmarks)
- `assets/source/harbours.json` — surveyed quay lines, pier outlines, land/water areas and boat rows of the harbours
- `assets/source/story.json` — hand-written places, people and their lines, in real lat/lon
- `assets/source/neighbourhood.json` — the people around the home and the spots the first day uses, hand-placed in local metres (`docs/gameplay.md`)
- `assets/source/spawn-area.json` — surveyed detail around the start (parking, lanes, lots, trees, corrections; `docs/spawn-area.md`)
- `assets/source/start-and-seafront.json` — imagery survey of 250 m round the start and the seafront rows: building
  operations (add / remove / replace / storeys), yard kinds, tree canopies (`docs/spawn-area.md` §10)
- `assets/scripts/make_textures.py` — CC0 scans → `assets/export/textures/` (lane flags with lime joints, asphalt, concrete, rock, lot dirt)
- `assets/scripts/chunk_world.py` — world.json → `assets/export/stream/` (base file, per-tile data, minimap, manifest)
- `assets/scripts/blender_town.py` — tile data → per-tile house bodies with bevelled corners, parapet lips,
  chimneys and baked ambient occlusion (hidden walls between joined houses left out), the low-detail far
  model, plus one window and one door model (`props.glb`); `build_models.sh` runs it all and compresses the result
- `assets/scripts/blender_trees.py` — pines, olives, date palms, tamarisks and big broadleaf shade trees, three variants each (`trees.glb`)
- `assets/scripts/blender_vehicles.py` — parked hatchback, saloon, van and scooter (`vehicles.glb`)
- `assets/scripts/osm_to_world.py` — OSM + story → `assets/export/world.json` (local metres, x east / y north)
- `crates/core` — pure rules, no I/O:
  - `shore.rs` — quay lines and pier outlines (`seawalls`, `piers`): land or water finer than the raster at the shore
  - `world.rs` — loads `world.json`: terrain raster (sea / pier / land by cover: paved, scrub, grass, sand, wood, rock, dirt, courtyard, garden), elevation grid (`land_height`), buildings, trees, parked vehicles and walls/hedges/kerbs (surveyed ones and yard walls) with spatial indexes; buildings, vehicles, walls and hedges are all `Solid`s to the rules
  - `geom.rs` — point-in-polygon and circle push-out against building footprints
  - `movement.rs` — the body: `Grounded{gait} | Airborne | Climbing | Mantling | Swimming`
  - `social.rs` — conversations, familiarity (`Stranger → Acquainted → Friend`), discovering places
  - `day.rs` — the first day as a home owner: the water errand, dinner out, the terrace score (`docs/gameplay.md`); `script.rs` — its words
  - `rules.rs` — `update(&World, State, Event) -> (State, Vec<Effect>)`; `view.rs` — HUD prompt
- `crates/server` — `paros_server`, the game's HTTP server (axum): `store.rs` (the stream in memory, hashed and
  precompressed once), `world.rs` (pure: which answer a world request gets: cache policy, ETag/304, encoding,
  content type), `statics.rs` (client files under the base path), `app.rs` (router, thin handlers), `config.rs`
  (environment); `tests/http.rs` drives the router end to end; `smoke.mjs` checks a running server in Chromium
- `crates/web` — wasm-bindgen `Game` (owns `World` + `State`, fixed 60 Hz step, render interpolation)
- `web/src` — three.js client: `world.ts` (fetches the manifest, base and tiles from `world/`), `streaming.ts`
  (which tiles are detailed: fetch, build, release, memory budget), `render/town.ts` (the base scene built once,
  and each tile's houses, openings, domes, windmills and trees as it arrives),
  `render/models.ts` (loads the .glb files), `render/post.ts` (GTAO and colour grade), `render/foliage.ts`
  (leaf-card textures), `render/vehicles.ts` (parked vehicles per tile), `render/barriers.ts` (walls, hedges and kerbs per tile), `render/ground.ts` (land
  surface with cover blending), `render/vegetation.ts` (bushes, stones, pines, olives, palms, tamarisks), `render/businesses.ts`
  (storefronts of real businesses), `render/streets.ts` (paving, kerbs, markings,
  stairs), `render/shore.ts` (seafront boulders, quay walls), `render/shoreline.ts` (the quay-line rule shared with core),
  `render/backdrop.ts` (the distant hills, one mesh), `render/shopfronts.ts` (shopfronts, signs, awnings, pergolas), `render/seafront.ts` (promenade bollards and lamps), `render/scans.ts` (photo-scan textures), `render/environment.ts`
  (sky, sun, sea), `render/character.ts` (the stand-in people and the animator), `render/people.ts` (the modelled people, `docs/characters.md`), `render/kiosk.ts` (the water machine), `render/textures.ts` (procedural
  textures), `camera.ts`, `input.ts`, `hud.ts`, `main.ts`

## Decisions

- 2026-12-06 — Started from `templates/rust-game`, **web only** (`--no-native`). The goal is "as photo-real as
  feasible" 3D. three.js (PBR, image-based lighting, a reflective water shader, a huge ecosystem of glTF
  tooling) gets much further than macroquad, and the core stays portable if a bevy/Godot shell is wanted later.
- 2026-12-06 — **Real map from OpenStreetMap** (ODbL, attribution shown in-game and here). An offline Python
  converter, not runtime fetching: the build is reproducible, the game works offline, and core never does I/O.
  The raw extract is committed (gzipped, 170 kB) so `world.json` can always be regenerated.
- 2026-12-06 — **Land comes from buildings and paths, not only the coastline.** The OSM coastline around Parikia
  is a coarse import that cuts through the old town. Land = inside the coastline, *or* near a building or a path,
  then a morphological close, with enclosed "lakes" filled in. Stored as a 2 m run-length raster (sea/land/pier)
  that both the rules and the renderer use.
- 2026-12-06 — **Building heights are invented, deterministically.** OSM has levels for only about 20 of the 406
  buildings. Houses get 1 or 2 storeys (3.1 m each + a parapet), picked by hashing the OSM way id, so heights
  never shift between runs. Churches and the windmill get fixed heights.
- 2026-12-06 — **Movement modelled on open-world parkour games.** Jog by default. Sprint is "high profile": run
  into a wall to climb it, pull up over the top, leap automatically off roof edges, grab ledges in the air. Low
  walls (≤ 1.5 m) are vaulted at a jog. Parikia's flat, packed roofs suit this well. Collision is 2D (circle
  vs footprint polygons) plus heights: no physics engine is needed for prisms.
- 2026-12-06 — **`World` is separate from `State`.** The map is immutable and big, so `update` takes `&World`
  and the state stays small, cheap to clone and deterministic (proptests check walls and determinism).
- 2026-12-06 — **Procedural people and textures for now.** No licensed photo-real character assets are available
  offline here. People are jointed bodies with PBR skin (a sheen stands in for subsurface scattering) and
  hand-tuned gait cycles. Plaster, flagstones and sea normals are generated on canvases. Everything sits behind
  small interfaces (`Character`, `Pose`) so real assets can drop in. See "Towards photo-real" below.
- 2026-12-06 — **Morning light.** The sun sits low in the east-south-east, so walking from home into the old town
  (westwards) shows sunlit facades. The scene's sky-based ambient light is kept low, so the sun casts readable shadows.
- 2026-12-06 — The player's home is the "Villa Bjorøy" point that is on the OpenStreetMap map near the north
  beach road. Change `home` in `story.json` to move it.
- 2026-12-06 — **Real topography from Terrain Tiles** (superseded 2026-12-11 by Copernicus GLO-30, below) (Mapzen/AWS open data, Terrarium PNGs; SRTM and EU-DEM
  © Copernicus underneath, about 30 m real resolution). The converter samples it bilinearly onto a 4 m grid, smooths
  it lightly and stores it in `world.json` as base64 u16 centimetres. Core and renderer interpolate it identically
  (`World::land_height`, `render/terrain.ts`). Sea level is z = 0. The DEM is too coarse to find the shoreline, so
  the terrain raster still decides land vs sea and land is clamped to ≥ 0.9 m (quay height). Heights range 0.9 to
  ~40 m inside the bbox, rising south-east behind the town. Walking follows the ground (snap tolerance grows with
  speed × slope), so climbing stays a wall-only thing.
- 2026-12-06 — **Buildings are seated on the slope**, not on a flat plinth: walls start 0.5 m below the lowest
  footprint corner, and the roof is at max(mean ground + height, highest corner + 2.4 m), so the uphill wall
  never shrinks to nothing. `Building.height` became `top` (absolute roof z).
- 2026-12-06 — **Land cover from OpenStreetMap, inferred where untagged.** OSM tags only a few areas here (a park,
  grassland, the pine grove by Ekatontapiliani, the beach, squares and car parks), so: tagged areas win (smallest
  last); untagged land within 7 m of a building or next to a path is paved town ground; everything else is
  phrygana scrub. Paths through parks and groves stay worn ground. The terrain raster's land value now carries the
  cover (1 paved, 3 scrub, 4 grass, 5 sand, 6 wood; 0 sea and 2 pier unchanged) and core models it as
  `Ground::Land(Cover)`. Beaches count as land even where the coarse coastline says sea.
- 2026-12-06 — **Ground is one mesh with per-vertex cover weights** (blurred over neighbouring cells for soft
  edges) and a patched `MeshStandardMaterial` that blends five procedural textures, each sampled at two scales to
  hide tiling. Bushes and stones are hashed per cell (deterministic) and, like the trees, instanced in 128 m tiles so the camera culls them.
  Only trees cast shadows; the ~15 000 bushes don't.
- 2026-12-06 — **Trees are solid.** The converter plants pines (in the grove) and olives (parks, grassland, the odd
  one on the hills) by hashing cell indices, keeping 2 m clear of buildings, people and home, and writes them to
  `world.json` as `trees`. Core reads them into their own spatial index and pushes the player off each trunk
  circle, up to a trunk height per kind (pine 4.5 m, olive 1.8 m: you can jump or leap from a roof over an olive's
  trunk, into its crown). The renderer draws exactly that list, with trunk geometry sized to the collision radius.
  Bushes and stones stay renderer-only scenery you walk through.
- 2026-12-06 — **Streets follow photos of the real town.** Openly licensed Wikimedia Commons photos of Parikia
  (see "Street reference") were studied for what each kind of street is paved with; the Hellenic Cadastre
  orthophoto was viewed for layout. Neither is committed or redistributed: they are references only (the
  orthophoto is watermarked). Each path now carries `surface` (OSM `surface`, else a default per kind: lanes,
  steps and squares → Flagstone, side streets → Concrete, through roads → Asphalt), `sidewalk` (OSM tags, main
  roads default to both sides, dropped on the side facing the sea) and `markings` (secondary/tertiary roads).
- 2026-12-06 — **Photo-scanned CC0 textures instead of procedural ones for streets** (Poly Haven:
  `stone_tiles_02`, `asphalt_04`, `brushed_concrete_03`). Parikia's whitewashed joints don't exist as a scan, so
  `make_textures.py` finds the joints in the stone scan's height map (valleys after a high-pass, small pits
  dropped), widens them and paints them with lime, tinting the slabs to the blue-grey seen in the photos.
  Sources are downloaded into an ignored cache; only the processed 1k JPEGs (~2 MB) are committed. Town ground
  (squares, yards) uses the same flags, so lanes and squares match.
- 2026-12-06 — **Street geometry:** strips have UVs running along the street (flags and lines follow it),
  lined roads get faded edge and dashed centre lines in the shader, main roads get flag pavements behind a
  limewashed kerb (raised only 10 cm: core still stands you on the terrain), steps are real treads with
  whitewashed nosings, and the open shore gets a bank of boulders like Akti Poseidonos (not near quays or
  beaches). The town mask is now closed by 14 m, so squares enclosed by buildings are paved, not scrub.
- 2026-12-06 — The locals (Despina, Stelios, Eleni, Manolis, Sofia) are fictional and not tied to real businesses.
- 2026-12-06 — **Published on https://games.bjoroy.me/paros/** (listed in `site/games.json`): merging to `main`
  rebuilds and deploys it. Keep asset URLs relative (Vite imports, `base: "./"`), since it is served under `/paros/`.
- 2026-12-07 — **Seafront trees:** palms and tamarisks are new `TreeKind`s in core (solid like the others:
  a palm trunk blocks you up to 6 m, a tamarisk's up to 1.5 m). The converter plants a palm every 9 m on the
  sea side of each road that runs along the water, beyond the kerb, as in photos of Akti Poseidonos and the
  port square; a tamarisk instead where beach sand is within 6 m, and tamarisks along the back of the beaches.
- 2026-12-07 — **Real businesses** (sources below) are places in core, so you discover them and they go in the
  journal; the renderer reads an extra `business` field (kind, sign colour, storefront) that core ignores.
  The converter puts each storefront on the building wall nearest its public position. Props (tables,
  barrels, rental cars, racks) are visual only. Where only the street is public (Micro Cafe, Polos Shop) the
  shop stands along that street's OSM way. OSM has no buildings round Zoodochou Pigis square yet, so the
  converter adds one plain two-storey house on its edge for Cava Tassos (superseded the same day, below).

- 2026-12-07 — **Harbour front from photos** (supplied by the project owner, not committed; taken north of the
  ferry quay by the little church of Agios Nikolaos). Palms stand on the *town* side of the seafront road, not
  the sea side. The sea side is a promenade: kerb, tactile strip and a band of sawn marble slabs (`seafront` in
  the converter gives each path a `promenade` side), white marble bollards every 3.2 m and black cast-iron
  lamps every 16 m (`render/seafront.ts`, visual only). Flags run out to a low stone quay wall with a marble
  cap: the converter paves scrub/grass between promenade and sea and emits `seawalls`, the coastline
  stretches beside a promenade within 220 m of a pier. Boulders stay on the rest of the shore.
- 2026-12-07 — **Business positions corrected** from the same person's map marks: Cava Tassos's shop is on the
  harbour road (Christou Konstantopoulou) beside Zoumis, not on Zoodochou Pigis square (that is its office),
  so the generated building is gone; Polos Shop is on Market Street by Dodoni; Mikro Cafe is on the little
  square with the fountain at the top of V. Gravari, facing it (`faces` in story.json picks the wall), with its
  real look: teal chairs, black tables, a brown glazed door in a turquoise frame, no awning (`furniture`).

- 2026-12-07 — **Blender for the houses, post-processing in the browser** (step 1 of making it look less
  synthetic; a Godot desktop trial is the possible step 2). `assets/scripts/blender_town.py` runs Blender 4.2
  headless on world.json: house bodies get 7 cm bevelled corners shaded smooth, a plinth band, a parapet lip
  round flat roofs, chimneys, and ambient occlusion baked by Cycles into vertex colours (against the terrain,
  so wall feet darken; stored as linear floats and softened, since vertices only sit at corners and edges).
  Windows and doors are one Blender model each with frame, sill, reveal and shutter leaves, instanced at the
  same slots as before; only shutters take the house colour. Bodies are grouped per 128 m tile; the client
  keeps its own textured materials and picks them by the glTF material names. Size: 17 MB raw →
  4.5 MB with glTF-Transform `meshopt` (quantised, meshopt-compressed; three's `MeshoptDecoder`). Not
  `optimize`: it merged the look-alike materials and dropped the UVs. Blender and glTF-Transform run only at
  build time; no new runtime dependency (`GLTFLoader`, `MeshoptDecoder` and the passes ship with three).
  The browser adds GTAO (screen-space ambient occlusion), a display-space grade (slight saturation, soft
  S-curve, warm light and neutral shade, vignette) and a warmer hemisphere fill, because shaded whitewash in
  the Cyclades is lit by light bounced off sunlit walls and reads cream-grey, not blue. About +40% frame
  cost in software rendering; `?lite` turns it off.

- 2026-12-07 — **Trees from Blender.** `assets/scripts/blender_trees.py` models three variants each of Aleppo
  pine (crooked trunk forking into upswept limbs under a flat, layered umbrella), olive (short twisted trunk,
  gnarled limbs, open rounded crown), date palm (ringed curving trunk, 26 arching V-folded fronds in golden-angle
  order, a few dead ones hanging) and tamarisk (leaning stems, weeping sprays almost to the sand). Foliage is
  leaf cards: quads cut out by textures the client draws on a canvas (`render/foliage.ts`: needle tufts, lance
  leaves silver beneath, feathery sprays, palm leaflets), alpha-tested, so shadows on the ground are dappled.
  Card normals point away from the crown centre, so a crown is lit as one soft volume; a vertex colour darkens
  its inside and underside (computed in the script, no bake). Trees keep their world.json position, size and
  turn; the variant comes from a hash of the tree's index. 576 KB, ~5k faces for all 12 models.

- 2026-12-07 — **Feedback from someone who knows the town: buildings, the coast, roads, colours.**
  - *More buildings.* OSM maps ~450 buildings in the area; aerial imagery shows well over twice that. Added
    Microsoft's Global ML Building Footprints (ODbL, like OSM; credited in the HUD): a footprint is used where
    OSM has no building, no mapped path runs through it and it stands on land (that drops boats and the
    ferry). 759 added. No open source gives heights here: the Hellenic Cadastre publishes orthophotos for
    viewing only, its 5 m DEM is licensed, Copernicus building heights cover only big cities and GHSL is a
    100 m average; so storeys stay the one-or-two heuristic. Overture's buildings are OSM plus these same
    footprints. Aerial imagery (Esri World Imagery) was used only to check the result, never shipped.
  - *Map extended south-west* (bbox 25.1395–25.1570 E, 37.0785–37.0895 N, fresh OSM extract, two more DEM
    tiles) to take in the headland with the little harbour and the rocky coast beyond it.
  - *Land and sea.* The coastline is now drawn as a wall on the raster and each segment votes which side is
    sea (OSM keeps land on the left); the old closing of one clipped run round the map corners broke once the
    line left and re-entered the bigger map. Quay walls are then a barrier, and sea cut off behind them is
    paved: that removes the "canal" between the seafront road and the quay edge.
  - *Rock armour.* OSM's breakwater areas that hug a road and carry no path (the west seafront, the bank
    outside the eastern marina's road) are a new cover, `Cover::Rock` (cell 7): big armour stones piled
    lower towards the water and a rock texture (Poly Haven `rock_face_03`, CC0, greyed), not a pier deck.
    The seafront road above them is the road that is closed to traffic at night.
  - *Cliffs.* The 30 m DEM blurs the rocky coast south of the town into a slope. Where no road runs along
    the shore and there is no beach, rock armour or pier, land within 20 m of the sea is held at the highest ground just inland,
    so it drops at the water's edge; the ground shader paints rock on anything steeper than ~50° (projected
    from three sides), and the boulders sit at the cliff foot instead of floating at the top.
  - *Roads level across.* Each elevation node near a road, street or lane takes the height of the nearest
    point on its centreline, fading out 2.5 m past the edge (overlaps averaged); roads keep their slope
    along their length, and steps keep theirs.
  - *Colours.* Shutters and doors are mostly Cycladic blue (12 in 18), oxblood red (3), and now and then
    green, turquoise or grey; domes are blue, white on about one small church in eight and one big one in three.
  - The town model is 4.5 MB again with 2.7× the houses: house UVs are computed in the client from position
    and facing instead of shipped, the bevel has one segment, and walls have fewer AO rings.
- 2026-12-09 — **Touch controls** (`web/src/touch.ts`), the usual mobile layout: a floating joystick on the
  left half (it appears under the thumb, so no aiming at a fixed spot), drag-to-look and pinch-zoom on the
  right half, action buttons at the right edge. Shift has no thumb to spare, so free-run is reached two
  ways, as in mobile action games: push the stick past its ring while moving (the ring glows), or tap the
  Free-run toggle, which stays on until the stick is released. Talk/Next and Let go only show when the
  game state allows them, keeping the screen clear. Input only: the core is unchanged and gets the same
  `Move { pace }` as from a keyboard. Phones default to the lite renderer and a 1.5× pixel ratio; the
  first tap asks for fullscreen and a landscape lock (Android), and portrait shows a "turn sideways" hint
  (iPhone Safari allows neither).
- 2026-12-10 — **Filling the gaps between houses** (aerial photos of the town supplied by the project owner
  as reference, not committed; compared with the footprints over aerial imagery).
  - *Why there were gaps.* Microsoft's model outlines whole blocks, across lanes and partly over houses OSM
    already has; the importer took or left each outline whole, so about a third were thrown away. Now the
    mapped lanes and the OSM buildings are cut out of each outline and every piece wide enough to be a house
    (2.6 m) is kept. Pieces with open ground and no road between them and the water are dropped: they
    turned out to be café terraces across the seafront road and a car park on the marina quay.
  - *Blocks become houses.* The photos show no big flat blocks, only huddles of houses stepping up and down
    a storey. Plain footprints over 170 m² (either source) are cut into units 7–12 m wide, two rows when
    deeper than 17 m, each with its own height; named buildings, churches and anything with a mapped height
    stay whole. 1206 → 2236 buildings.
  - *Heights.* Two storeys is now the rule (photos), one for small footprints, a few large ones three.
  - *Solar water heaters* on four roofs in ten (panel tilted south, tank, frame), as on the real roofs.
  - *shapely* is a new dependency of the converter only (`assets/scripts/requirements.txt`): polygon
    difference, buffering and intersection are not worth hand-rolling. Nothing changes at run time.
  - The town model is 8.0 MB (was 4.5): walls between joined units are still built. Dropping the hidden
    ones is the obvious saving if load time on phones becomes a problem.
- 2026-12-10 — **The client streams the town** (`docs/streaming.md`). The 8.0 MB town model and the 0.9 MB
  world.json no longer load up front: the client fetches the manifest, base.json, the low-detail town
  (far.glb, 0.5 MB) and the minimap layer (map.png), then the 128 m tiles near the player, and frees tiles
  as the player walks away.
  - *Near window.* 2 tiles in every direction (5×5, 640 m) are detailed; tiles are released beyond 3
    (hysteresis, so walking along a tile edge does not refetch). A budget of 36 detailed tiles (loaded or in
    flight; least recently wanted goes first) bounds memory. 3 tiles are fetched at once, nearest first, and
    an arriving tile starts the next fetch at once rather than on the next frame (slow devices).
  - *What is per tile.* House bodies (that tile's .glb), instanced windows and doors, church domes,
    windmills and trees; materials, textures and the window, door, dome and tree geometries are created
    once and shared, so releasing a tile frees only its own geometries and instance buffers and never
    compiles a shader. Trees pick their variant and tint from their position, so they look the same
    whenever their tile reloads.
  - *Far town.* A tile shows either its detailed scene or its far mesh, with the detailed houses' whitewash
    and roof materials (no AO: plain footprints). It casts and receives shadows: far tiles are outside the
    player-centred shadow camera whenever they are shown, so this costs next to nothing.
  - *Start-up.* The title waits for the 3×3 tiles under the fly-by; the 3×3 at the arrival point (spawn
    or `?at=`) streams in behind the title card. While exploring, the core waits (`ready()`) for missing
    tiles around the player and the HUD shows a small "loading…".
- 2026-12-11 — **The game gets its own Rust server** (`crates/server`, `docs/streaming.md` "Server"), the first
  step towards a larger server-side world, interiors and multi-user play. It replaces the nginx image for paros
  only; the portal and other games keep nginx.
  - *axum + tokio + tower-http* (not on `docs/libraries.md`): the mainstream Rust HTTP stack, maintained together
    by the tokio project, pure Rust (no OpenSSL; TLS ends at Cloudflare), and the same stack will carry the
    planned WebSocket at `/paros/live`. tower-http provides the static file service (with path-traversal
    protection) and the request log. Also new: `bytes`, `sha2` (content hashes), `flate2` and `brotli`
    (precompression), `tracing`, and `anyhow` in the binary.
  - *One in-memory store, shared*: the stream (~9 MB, 162 files) is read once at start into an immutable store
    behind an `Arc`, with bodies as `Bytes`, so every connection shares one copy and a response is a
    reference-count bump. Hashes and brotli/gzip variants of the JSON are computed there once (about 1.3 s of
    CPU), never per request. Measured: 13 MB resident after start, 28 MB peak while compressing.
  - *Caching follows the contract*: `manifest.json` revalidates; a file requested by its own `?v=<hash>` is
    immutable for a year, any other version or none is `no-cache`, so a stale URL is never pinned. ETags per
    encoding, 304 on `If-None-Match`.
  - *Functional core*: what a request gets (`world::reply`, `statics::cache_for`) is pure and unit-tested;
    handlers only translate HTTP. Multi-user is decided but not built (see the crate docs).
  - *Static musl images*: `site/build.sh` cross-compiles `x86_64-` and `aarch64-unknown-linux-musl` with
    `rust-lld` (works because every dependency is pure Rust), and `site/Dockerfile.server` only copies the
    binary for the target architecture onto `distroless/static` (non-root, no shell). arm64 needs no emulated
    compilation, as with the nginx images. The image is 10 MB compressed per architecture. It is a drop-in for
    the `static-site` chart (port 8080, `/healthz`, read-only root, any non-root uid, nothing written), so the
    chart is reused unchanged.
- 2026-12-11 — **The start area follows a survey** (`docs/spawn-area.md`, `assets/source/spawn-area.json`): what
  the 100 m around the spawn really looks like, read from aerial imagery, open-licence photos and OSM.
  - *Surveyed detail as a converter input.* `osm_to_world.py` reads every file in `SURVEYS` (one JSON per
    surveyed area, game-local metres) after OSM. Only `high` and `medium` confidence items are used; `low` ones
    stay suggestions. Everything it applies or refuses is printed, nothing is nudged silently. Another area is
    one more file in the list.
  - *Parked vehicles* (the biggest visible change: the harbour road is lined with cars). 101 trusted spots →
    92 vehicles; 9 left out and reported: 5 cars along the lane west of the big building and the yellow van
    overlap the OSM footprints there (591349296, 310422572), 2 overlap palms the game plants on the land-side
    kerb, 1 overlaps its neighbour (2 of the surveyed spots are closer than a car is wide or long). All 4
    scooter spots are low confidence, so none are placed yet. Vehicles are streamed with their tile like trees
    (`"vehicles"` in the tile JSON, left out when empty). In core a vehicle is a `Solid` like a building: an
    oriented-rectangle footprint and a top (ground at its centre + body height), so the existing movement rules
    block, vault (cars, scooters), climb (vans) and stand on it, with no new collision code. Kinds are an enum,
    `VehicleKind { Car, Van, Scooter }`; sizes live in `VehicleKind::size` and are repeated in
    `osm_to_world.py` (`VEHICLE_SIZE`) and `blender_vehicles.py` (`SIZE`, which refuses to export a model whose
    bounds differ). Models (`assets/export/models/vehicles.glb`, made by `blender_vehicles.py`, our own work):
    a hatchback and a compact saloon for `Car`, a panel van, a scooter; 680/680/692/400 triangles, 125 kB
    (remodelled 2026-12-11, below).
    Front along +x, origin at the ground centre, so the client turns them by the core heading about three's y.
    Body colour hashed from the id: mostly white, silver and grey, some black, dark blue and red.
  - *Data corrections.* Three lanes OSM is missing (M1 high, M2 and M3 medium) are paths like OSM's: they cut
    the ML footprints, pave and level the ground. Buildings on a negative OSM `layer` are below street level and
    are left out (a general rule; it removes 2 map-wide, both at the start, and their outlines still keep ML
    footprints away; replaced 2026-12-12, below: they are real one-storey houses). Αλκίμαχου is 3.5 m wide (a per-path width correction from the survey). The unpaved lots
    (NE informal car park, the small walled plot, the SW gravel car park) are a new cover `Dirt` (terrain value
    8) through converter, core `Cover`, ground shader and minimap. Its texture is the CC0 Poly Haven scan
    `brown_mud_dry` through `make_textures.py`, bleached a third of the way to pale dust as in the imagery.
  - *Trees.* A new `TreeKind::Broadleaf` (a big shade tree; the species is not known, so the name stays
    neutral): stout trunk forking at 2.6 m (its trunk height in core), a wide dense crown, three variants in
    `blender_trees.py` (new kinds get the next seeds, so the existing trees are unchanged). Planted from the
    survey at its measured canopy: the 13 m tree beside Little Green Rocket, the courtyard tree east of the
    harbour road and the small tree at the quay. The low-confidence tree row along M1 is not planted.
  - *Sources* (from the research): OpenStreetMap extract and live API (ODbL), Esri World Imagery and Wayback and
    Bing Maps aerials (reference only: measured by eye, no pixels in the repository), Wikimedia Commons photos
    under CC BY / CC BY-SA (looked at, none copied). Positions are our own reading of those images.
  - *Left open* (see the survey): shifting the harbour road 3–5 m NW (its land-side cars now stand partly on our
    carriageway), the yard walls, hedges and kerbs, removing the unconfirmed palms, MS footprint 9000000001792
    (low confidence), flattening rather than removing the two `layer=-1` structures (they are gone, not shown as
    1.2 m dark slabs), footway M4 and the M1 tree row (low), scooters (low), the quay planters (low), and the
    inner streets' paler concrete. Lane M3 crosses the corners of two OSM footprints (310422575, 1474966080):
    OSM paths do not cut OSM buildings, so neither do surveyed ones.
- 2026-12-11 — **Ground near the sea: diagnosis.** A map-wide check of every shore cell (land height 4/10/20/40/80
  m inland, shores classed quay, promenade, pier, beach, rock, road, plain) against the aerial imagery found the
  harbour 3–5 m too high: 355 of 1,032 non-cliff shore cells were above 2.5 m 10 m inland, the north harbour edge
  stood at 5.1 m, the start at 8.9 m, and the piers were drawn at 0.9 m while the rules stood the player on them at
  up to 4.6 m. Three causes: (a) Terrain Tiles at z15 (SRTM 2000 / EU-DEM) smear the 30 m cells into the sea and
  sit 2–4 m high in town; (b) both are surface models, so roofs and the pine grove's canopy lift the "ground"; (c)
  our own `hold_cliffs` treated every shore without a promenade road as a cliff and held the north harbour, the
  west seafront and the marina up to 7.5 m at the town's height. The `LAND_MIN` 0.9 m floor hid none of it.
- 2026-12-11 — **Elevation from Copernicus GLO-30, made into ground.** Reference heights found: OSM has no `ele`
  tags here; Mapcarta/GeoNames give Parikia 7 m (one coarse point); allovergreece.com says the town is at most
  10 m; austria-forum.org calls the Kastro rock "only 15 m" (datum unclear); the owner puts the quay at about
  1–1.5 m and the start at about 2–3 m. Datasets compared at 30 m: Terrain Tiles (smeared, +2–4 m), Copernicus
  GLO-30 (2011–15 TanDEM-X; sharp at the shore, sea about 0) and DeltaDTM v1.1 (Pronk et al. 2024, CC BY 4.0, a
  coastal *terrain* model from Copernicus with buildings and trees removed; within 0.1 m of Copernicus in town,
  but it clips at 30 m and flattens the Kastro to 5.5 m against Copernicus's 13 m), so it served only as a check.
  ICESat-2 (OpenAltimetry) had no tracks here. Copernicus is used: tile N37E025 from the AWS open-data bucket,
  cropped by `assets/scripts/crop_dem.py` into `assets/source/dem/copernicus-glo30.png/.json` (Terrarium
  encoding, round trip 2 mm). Licence: the Copernicus WorldDEM-30 licence allows use, copying, adaptation and
  redistribution with the notice "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus
  Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved",
  now in `attribution` (shown in the HUD). Method in `osm_to_world.py`: subtract roofs (0.75 × building volume per
  4 m node, blurred 15 m: the fitted rooftop bias, r ≈ 0.35, k 0.63–0.91) and canopy (4 m × wood cover), blur 10
  m, floor at `QUAY_LEVEL` 1.2 m (0.3 m by sand, 0.2 m by armour stone); behind the harbour quay walls lower the
  broad level (40 m trend) to a plain rising 2 % for 110 m then steepening; near every soft shore cap the ground at
  1.2 + 0.03 d + 0.0009 d² (d metres from the water); beaches slope 6 % into the water; piers are flat at 1.2 m.
  A shore is a cliff only with no promenade road within 25 m, no low-lying lane within 12 m, no quay wall, sand,
  rock or pier within 8 m and bare ground at least 4 m high within 20 m; cliffs keep their height to the water's
  edge. `QUAY_LEVEL` is shared by core (`world::QUAY_LEVEL`) and the client (`PIER_TOP`). Results (old → new): north
  harbour edge 5.1 → 1.2 m, start 8.9 → 3.7 m, windmill 5.1 → 1.2, port 3.7 → 1.2, Ekatontapiliani 9.3 → 4.6,
  Kastro 8.9 → 7.3 m but now 3 m above its surroundings (0.6 before); start-to-sea transect 3.7, 3.4, 3.1, 2.9,
  2.6, 2.2, 1.7, 1.3, 1.2 m (was 8.9 … 1.9); shore cells above 2.5 m at 10 m inland 355 → 154, all on the SW
  headland and cliffs; pier cells off deck height 1,598 → 0; slope p99 14.6° → 9.5°, cells over 20° 991 → 87.
  The SW cliffs keep their faces (9–12 m at the top). Limits: 30 m data, so the in-town relief is the model's,
  smoothed; rooftop removal is statistical (a gentle undulation remains, median slope 3.3°); the little-harbour
  headland's east side is an 8 m embankment over about 30 m; no survey-grade spot height was found to check the
  absolute level (Greek Cadastre 5 m DEM is not openly licensed). New test `parikia_meets_the_sea_at_quay_height`;
  two old real-data bounds changed for the new shore (beaches go down to the water, the hills check climbs from the
  windmill to the SE hills) rather than loosened.
- 2026-12-11 — **The harbour road where the imagery has it.** The carriageway of Χρήστου Κωνσταντοπούλου (way
  30773333) was measured kerb to kerb (parked-car rows, asphalt band) along the whole road on Bing z19 (2024-06-13)
  and checked against the survey's car rows. Offset of the real centre from the OSM line (+ = NW, seaward): 0 at
  the junction (60, 83), −2.0 m at (94, 106), −3.7 m at (156, 129), −3.0 m at (204, 145), −0.5 m at (252, 163),
  +1.3 m at (298, 185), +2.5 m at (343, 208), +5.2 m at (367, 224), +4.2 m at (387, 241), +2.5 m at (406, 258),
  +0.3 m at (425, 275), 0 from (456, 308) on; reading error about 1 m. So OSM is 3–5 m inland of the asphalt only
  between about (345, 210) and (400, 255) — the start — and 2–4 m seaward of it west of (250, 160). Applied as a
  survey correction (`corrections`, field `centreline`, `[x, y, offset]` anchors; the converter eases between
  anchors with a smoothstep and moves the vertex every 4 m along the line's normal), never by editing the OSM
  extract. Side streets keep their junctions: a vertex shared with the moved road moves with it (14 junctions
  checked, all joined). The survey's SF-E5 and SF-W2 car clusters were registered 3.9 m NW of their cars in the
  imagery (they stood on the carriageway and the quay kerb) and are moved 3.9 m SE, with a note. Seafront palms are
  no longer planted in surveyed parking bays (no palm row is visible there from above), which brings back
  SF-E3-07; SF-E4-05 stays out because the survey put it 1.7 m from its neighbour. After: no surveyed car reaches
  the carriageway by more than 0.5 m (three angled cars' rear corners at the west end of SF-E5).
- 2026-12-11 — **Concrete lanes were brown.** `make_textures.py` passed the Brushed Concrete 03 scan through
  unchanged, and that scan is dark warm brown (mean RGB 107, 93, 77); tinted by the renderer it made the concrete
  lanes read as earth. It is now greyed and set to a pale cement grey (mean 196, 195, 190, brush marks kept at
  35 %). Earth tracks, which borrowed the concrete scan, use the lots' dirt scan instead, so they stay earthy.
  Asphalt and flagstone are untouched (their files are byte-identical).
- 2026-12-11 — **New car models.** `blender_vehicles.py` lofts each body from a `Profile` of smooth curves
  (Catmull-Rom through key points) sampled every 12–13 cm into 16-point rings: rounded roof and bonnet, sills that
  rise over round wheel arches, window line, glass by window ranges with black B/C pillars, swept lamps, number
  plates, mirrors on arms, door handles, five-spoke alloy wheels in a dark well. Hatchback 2,340, saloon 2,340, van
  2,400 triangles (scooter unchanged, 648). Bounds still equal `VehicleKind::size` (the script checks), material
  names unchanged plus `Rim` (alloy; the client maps it).
- 2026-12-11 — **Surveyed walls, hedges and kerbs.** Core gains `BarrierKind { Wall, Hedge, Kerb }` and
  `Contact { Solid, StepOver }`: a barrier is cut into pieces of at most 6 m (`BARRIER_PIECE`), each an oriented
  rectangle `thickness` wide (0.45 / 1.0 / 0.25 m) whose top is the ground at its centre plus its height; walls and
  hedges are `Solid`s like vehicles (walked into, vaulted, climbed), kerbs are stepped over. They are streamed in
  the tile JSON like vehicles (`docs/streaming.md` says why). Built from the trusted items: kerb w-lotNE-kerb,
  hedges h-lotNE-east (3 m), h-M2-west (2 m), g-spawn-NE (3.5 m), g-spawn-SW (4 m). Two hedges ran through a
  building the map has (h-lotNE-east 9.9 of 38 m, h-M2-west 11.9 of 68 m) and stop at it in two stretches each:
  7 stretches. Cars nosed in against a hedge may push 25 cm into its foliage (the converter checks vehicles against
  the hedge's core), which keeps the 9 LOT-NE-E cars. Left out (low confidence): wall w-yard-1792 and all six quay
  planters p-quay-1..6. Visuals (`render/barriers.ts`): whitewashed wall under a coping, clipped hedge with a
  paler narrower top, limewashed kerb. Scooters: no better evidence than the survey's (all four spots low, too
  small to see at 0.24 m/px), so none are placed.
- 2026-12-12 — **No hedges in the street.** The owner saw hedges in the middle of Αλκίμαχου by the home. The
  surveyed g-spawn-NE and g-spawn-SW (0.3 and 0.2 m from its centre line) were the houses' shadows, not foliage
  (imagery colour and the 66° sun's 0.43 shadow ratio both say so): removed. Lane M2 was drawn skewed under
  h-M2-west; it is now centred between the hedge and the lot kerb. The converter clips every wall, hedge and kerb
  where its body would reach the surface of any road, street, lane or steps (`off_the_streets`, round path ends),
  and core tests that no barrier piece reaches a path and that the lanes round the start are as connected with
  barriers as without. Hedges look like hedges: `BARRIER_PIECE` is 2 m (was 6 m, which stepped the top on slopes)
  and the client draws each barrier as one body sampled every metre, its top following the ground; a hedge is an
  irregular rounded mass of darker natural green (vertex shades), not a box.
- 2026-12-12 — **Imagery over the `layer < 0` rule.** The rule of 2026-12-11 dropped OSM buildings on a negative
  layer as "sunken structures" and kept ML footprints off them. The only two in the map are the Trata restaurant
  building (1474966083) and the stub next to the home (1474966084): the owner says the Trata building was missing,
  and the imagery shows one-storey roofs (shadows 1.3–1.8 m). The rule is gone. Surveys can now add, remove,
  replace and set the storeys of buildings (`buildings` in a survey file, applied to the cut-up houses by point or
  id); `start-and-seafront.json` sets both to one storey and removes one ML footprint under tree canopy at
  (434.8, 4.9). Every ML footprint the `waterside` rule drops near the start and the seafront was checked: car parks,
  boats and parasols, no house. Doubtful cases are listed for the owner in `docs/spawn-area.md` §10.
- 2026-12-12 — **Private yards and gardens.** Open ground between houses had become town ground paved with the lane
  flags (ML footprints plus the 7 m town reach, 34dc31b); there never was a yard cover. Core gains `Cover::Courtyard`
  (9) and `Cover::Garden` (10). The converter shares each block's leftover ground out to its houses (Voronoi split,
  at least 1.6 m wide and 3 m deep, mostly town ground), paints it Courtyard, Garden or Dirt (from imagery labels
  near the start and along the seafront, a 45 % hash elsewhere), walls it with 1.3–1.8 m whitewashed walls with
  gate gaps where it meets a street, lane or steps (never on one, never on a road), and plants imagery canopies in
  the survey area and a few small olives in generic gardens. Nothing goes in front of the home's facade (its door
  opens onto the street; a core test checks). The client draws courtyards as pale limewashed paving and gardens as
  dark grass with shrubs, about one in five a bougainvillea in flower. Yard walls stream with the other barriers.

- 2026-12-12 — **Gardens up to the walls.** Gardens showed the lane flags along every house wall (`g1_after_yard`):
  the cells under a house are paved, and the ground mesh takes each vertex from the four cells round it and
  blurs, so the paving bled a cell into the yard. The converter now gives the cells under a house the cover of
  the yard beside it, two cells deep (`yards_under_houses`; they are never seen), and the client no longer blurs
  the yard weights but sharpens them about one half, so a yard meets a lane in a clean edge. Courtyards get their
  own paving, square 60 cm pale limestone slabs in grey joints (procedural, in `ground.ts`), instead of the lane
  flags washed pale.
- 2026-12-12 — **The Norfolk Island pine** (`TreeKind::Araucaria`). The landmark by the Little Green Rocket, at
  (357, 193.5), was a generic broadleaf. Now a surveyed Araucaria 21 m tall (the owner's photos give 18–22 m: its
  top stands about as far above the home's roof as the roof is above the street), trunk 0.35 m radius, bare to
  4 m, a crown 9.5 m across at the bottom tapering to a point: 15 tiers of five near-horizontal branches with
  upswept tips carrying flat dark sprays (`blender_trees.py araucaria`, one variant, about 2,700 triangles). It
  collides like any tree. No tree stands within 3 m of it (generated ones 5 m), checked by a core test; the old
  canopy point c108 there was the pine itself (now low). It is a **landmark**: `world.json` lists it under
  `landmarks`, which go to `base.json`, and the client draws it from there in every tile, so it shows from the
  harbour road and from the roofs even where its tile is only in the low-detail view. The two smaller Araucarias
  in the 2015 photos could not be placed with medium confidence (no second spire in the old imagery; one may
  stand by the post office arcade, ~(308–317, 171–178)): left open.
- 2026-12-12 — **Quays at 0.8 m.** Two independent sets of the owner's photos put the quay coping 0.5–0.7 m above
  calm water and the seafront squares 0.5–1 m (waves overtop the seawall in storms); the old 1.2 m was the
  owner's first estimate of 1–1.5 m. `QUAY_LEVEL` is 0.8 in the converter and core and `PIER_TOP` 0.8 in the
  client. Nothing else keys off it: there is no separate flooding threshold, the shore rules (`ground_floor`,
  `shore_cap`, `harbour_plain`) start from QUAY_LEVEL, beaches and armour stone keep their own feet (0.3 and
  0.2 m), and the core tests of harbour edges and pier decks pass at the new height.
- 2026-12-12 — **The fishing harbour's mole was there, as a rock bank.** OSM breakwater 504438261 hugs the harbour
  road and has no path on it, so the revetment rule made it all armour stone sloping to the water, with a
  scrub strip and heights of 0.2–0.7 m. `assets/source/harbours.json` now surveys its deck: 8 m wide on the
  basin side of the rock bank's inner edge, (262, 227)→(323, 274), painted as pier and laid at quay level
  (`survey_moles`; a core test checks it). With the boulder bank outside the mole is 14–16 m wide. A 5 m finger
  pier is inferred in the marina from a row of boats moored to it (OSM has none there; medium).
- 2026-12-12 — **Boats.** A new entity streamed per tile (`boats` in the tile files), solid in core: `BoatKind`
  Varka, Caique, Rib, Yacht, Cruiser, each with a hull (length, beam, deck height, draft, transom) that gives
  the outline (pointed bow, widest just aft of midships) and the freeboard you stand on; `Berth::Afloat` at sea
  level or `Ashore` on a 0.45 m cradle. The converter moors every trusted row of `harbours.json` (from the
  imagery survey: the mole's inner side, the land quay, the west quay and the mole head in the fishing harbour,
  stern-to off Αλκίμαχου, both sides of the marina jetty, the finger pier, the east quay and the road quay) and
  the single boats (at anchor, hauled out): each boat's stern at its row, its kind and length hashed from its
  id (side-by-side boats shortened to fit their share of the row), heading jittered ±3°, then moved out along
  its heading (single boats any way) in 0.5 m steps until its hull, 0.1 m larger, touches no land or pier cell
  and no other hull (0.2 m), at most 8 m; one that does not fit is left out and reported. 94 placed, 15 left
  out (the west quay's and the marina finger's east side mostly, and two single boats in the bay whose spots
  are on the pier). Core tests check every afloat boat over open water, no two hulls overlapping, the deck at
  its freeboard, the counts per harbour and the hauled-out caique on dry land. Blender (`blender_boats.py`):
  lofted hulls (white topsides, a sheer band the client tints per boat, antifouling below the waterline),
  wheelhouse, mast and nets on caiques, tubes and console on RIBs, fin keel, mast and furled main on yachts,
  saloon and flybridge on cruisers; 420–750 triangles each, 190 for the cradle; the client instances them
  per model and material (caiques sometimes blue with ochre wheelhouses, as in the photos).
- 2026-12-12 — **Seafront shops.** `assets/source/seafront-businesses.json` (55 businesses along the seafront
  from the research survey: names from OSM, ODbL, and Overture Maps, CDLA Permissive 2.0, attributed in
  `attribution`; names seen only in Google or Wanderlog listings are not used) becomes `shopfronts` streamed
  per tile: kind (Taverna, Cafe, Bar, Rental, Travel, Shop, Supermarket, Hotel, Bakery, Pharmacy, PostOffice,
  Kiosk, Bank, IceCream), name, the wall of its building nearest the surveyed facade (shops on one wall share
  it), colour from a Cycladic palette (Trata blue with blue-and-white stripes, Aeoli cream, from the photos),
  and a terrace depth the converter measured out from the wall until a road, the sea, a pier or a house (food
  and drink only, at least 1.6 m: furniture never stands on a road). The client (`render/shopfronts.ts`) draws a
  glazed front, a door and a sign board (the name on a canvas atlas per tile, a generic Greek sign for the one
  unnamed kiosk), an awning or, for a taverna with room, a white pergola under reed matting, square white
  tables with yellow wooden chairs, and balcony railings on hotels; all of a tile in three meshes (painted with
  vertex colours, glass, signs). Visual only: you walk through the furniture. Lite mode (phones) leaves out the
  furniture and railings. Covered terraces come too: the Little Green Rocket's white beams with reed matting,
  reed side screens, red cube planters and white square tables, and the green canopy over the Trata block's yard
  (the open ground of the block, low confidence, applied at the owner's request).
- 2026-12-12 — **The home, Αλκίμαχου 5, described by hand.** A survey `details` entry (`start-and-seafront.json`)
  in a local frame along the street, from the owner and the owner's photos (`docs/photo-reference.md`, which
  overrides the earlier defaults: pale cream 40 cm tiles, not terracotta; no solar heater or water tank; the
  structure along the back edge). Two storeys; the roof terrace 6.5 m above the street (the building's top);
  a solid parapet 1.0 m high and 0.2 m thick round it, smooth white by the tiles and rough beige render by the
  screed; tiles on the two thirds away from the sea and the strip in front of the structure, bare screed with a
  bitumen upturn on the third towards the sea (NW), the line in line with the structure's NW wall; the rooftop
  studio and stair head, 6 × 3.2 × 2.7 m, along the NE edge, roughly centred, with a lower 2 m block at its SE
  end, a door at its NW end, a window with cobalt shutters and a marble sill, two lamps, two antennas, a tall
  chimney, an A/C unit; a square chimney in the NW parapet; the oval teak table with four reclining chairs, a
  square cream parasol and terracotta pots on the tiles. The street front (from the owner's photo looking NW down the street):
  plain white render; on the ground floor the arched door recess with a dark wooden door, small windows with blue
  louvred shutters and, at the SE end, a low dark lean-to carport roof over a recess; on the upper floor three
  cantilevered balconies (about 2.7 × 1 m, white bar railings, a small flat canopy over each door, a cream
  fabric awning over the SE one) and a fourth recessed into the facade at the SE end; a downpipe at the SE
  corner. The NW side is a narrow passage with a sheer drop: no stair there.
  Core gains roof parts (`RoofPart`: parapet walls and rooftop rooms are solids), so the parapet keeps a walker
  on the terrace and the studio is climbed from it. The roof is reached by the free-run climb from the street:
  a climber who reaches the parapet's top now stands on it (`mantle_onto` also tries a point just past the
  edge), then steps down onto the terrace; no external stair (none seen). The block behind (1474966090) is one
  storey, as the photos show the neighbours to the NE about a storey lower. The Norfolk pine is in view from
  the terrace, west-north-west.
- 2026-12-12 — **Photo reference index.** `docs/photo-reference.md`: what the owner's photos of Paros (2014–2019)
  show, as text only (no pictures, no people, photos named by date and time): the home, Parikia by area, and
  the places elsewhere on the island, for checking each new chunk of the map.
- 2026-12-20 — **Quays and piers are lines, not raster steps.** The jagged quay edge at the fishing harbour came
  from two things: the OSM coastline and the land raster were 6–11 m off the real quay in places (OSM 6–8 m inland
  at the fishing harbour and the square, 8 m seaward at the port quay; the raster 11 m into the water there), and
  the 2 m raster draws every diagonal edge as a staircase. The quay faces, piers and moles are now measured on Bing
  z19 imagery (reference only, not committed) into `assets/source/harbours.json` (`quays`, `piers`, `land`,
  `water`; `docs/spawn-area.md` §10), and `seawalls`/`piers` in `world.json` decide land and water finer than the
  raster: within `SHORE_SNAP` (3 m) of a quay line its side decides; a pier is its outline. One rule in three
  places, kept equal by tests: core (`shore.rs`, `World::ground_at`: walking off the edge splashes at the line),
  the converter (`ground_at`, used to moor boats) and the client (`shoreline.ts`: the ground mesh's water-side
  vertices snap onto the line, so the land ends in one straight edge; `shore.ts` puts the quay wall's water face on
  it). The converter burns the lines into the raster too (water 14 m out, paving 5 m in) and keeps the OSM
  coastline only away from them. OSM's ferry pier (3.4 m) and excursion mole (6–8 m) were east of the imagery and
  are replaced; the marina's jetty and breakwater, which OSM lacks, are surveyed; the earlier inferred finger pier
  (10–14 m too far west) and the fishing harbour's mole deck (about 5 m off) are corrected. All 15 boats left out
  on 2026-12-12 are moored (109 of the 110 listed; `hauled-2` is low confidence), two moved more than 3 m to clear
  the quay at the mole's root (FH-mole-E/1 7.0 m, FH-mole-E/2 4.0 m). Boulders keep 6 m off every quay wall
  (measured along the wall, not just at its corners).
- 2026-12-20 — **Shopfronts own their stretch of wall.** A building with a shopfront lists it (`shopfronts`:
  the front's ends, widened 0.4 m, and `clear`, 3.6 m above the street); the client's generic shutters and doors
  stay off it below that height on every such building (the shutter drawn in Aeoli's neighbour's glazing is gone),
  and a hotel's first balcony sits above its sign board, not across it. Signs are bigger and read from the road:
  bold sans-serif (every system font has the Greek glyphs) filling the board's height, drawn into a part of the
  atlas row as wide as the board's aspect (letters no longer squashed), a little self-lit; a taverna under a
  pergola has its sign on the pergola's front beam, where the road sees it (on the wall the pergola roof hid
  it). Stripes are 0.6 m wide (an odd count, coloured at both ends) and repeat on a valance along the awning's
  front; the Trata's pergola is a striped canvas, pitched from under the sign to a lower front beam, with a deep
  striped valance: legible at 25 m (screenshot `g3_trata_road`).
- 2026-12-20 — **A distant backdrop from real elevation.** The land round the map out to about 6 km (the ridge to
  the S/SE, the hills to the E and behind the town, Krios across the bay, Antiparos and the islets to the W) from
  the same Copernicus GLO-30 tile as the map, every 64 m (`crop_dem.py` → `backdrop.png`, 23 kB, Terrarium; its
  place in the manifest). One mesh, one draw call (`render/backdrop.ts`): colour by height and slope (terraced
  green low down, scrub, grey-brown tops, ochre on steep low shore), fixed hill shading from the sun and the haze
  of distance baked into vertex colours, so no lights, shadows or scene fog (whose far end, 2.4 km, would have
  hidden it); not solid; cells under the map's own ground and the sea left out. The monastery of Agioi Anargyroi
  (OpenStreetMap way 449402219, 1.4 km SE of the seafront; high confidence) is a few white blocks on its slope.
  Lite mode takes every other row and column (about 11k triangles; 22k in full). Fetched after the first frame.
  Ambient occlusion (GTAO) is clipped to the map's box: at kilometres the depth buffer is too coarse and it turned
  the hills black. The camera's far plane went from 6 to 10 km. `?backdrop=0` leaves it out (measuring).
- 2026-12-20 — **The home's street front, after the owner's photo H297.** The street front's items (arch, windows,
  balconies, carport, downpipe) are projected onto the street wall: the hand-measured frame put them 0.2–0.4 m
  inside it, which is why the arch did not show. The arched recess is drawn as its shaded inside, a lit jamb, the
  dark red-brown door at the back and a marble step; balcony slabs are white and 0.22 m deep-edged with white bar
  railings, white louvred doors and flat hoods, all in a new `Rail` material without baked AO (thin bars baked
  nearly black, which read as grey cages); the cream awning over the owner's SE balcony has a front flap. The stub
  next door has a white bar railing round its roof (`roof_edge: "Railing"` on its survey operation). The parasol
  has wooden ribs and a valance, so seen level from the terrace it no longer reads as a thin floating band. The
  footprint and rooftop structure were re-checked on Bing z19 and agree within about a metre (not moved). Open: the
  balcony layout (H297 suggests one large balcony over the arch; the survey keeps the owner's three plus one).
- 2026-12-20 — **Checked: the Norfolk pine shows in the far view** (from the marina breakwater, 250 m, with
  `?near=1`: `g3_pine_far_crop`), and phones (Pixel 7 landscape, lite mode) load the new content with touch
  working; the backdrop costs 2 draw calls (main and reflection) and about 25k triangles a frame there.
  `?view=<yaw°>,<pitch>,<zoom>` (development) aims the camera for repeatable screenshots.
- 2026-12-20 — **The home's street front, corrected by the owner** (after seeing the game, then on site;
  replaces the 2026-12-12 reading of the photo and the H297 entry above where they differ). Three balconies
  evenly spaced over the whole street wall (centres u -9.66, -5.89, -2.11 in the survey frame, 2.7 m wide,
  margins and gaps 1.08 m), each with its own louvred door; the third (SE, the owner's) keeps the cream awning
  and has a broken beige roller blind (persienne) hanging askew over its door: the "beige band" in the owner's
  pictures (which balcony: assumed). Ground floor, left to right from the street: a wide window with an arched
  top under the first balcony, a smaller plain window, the entrance under the middle balcony and one more
  window under the third ("another window to the right": position assumed). The entrance is square, not
  arched, and a real opening: Blender splits the street wall's ring at its edges and leaves that stretch of
  wall out up to its top (a lintel closes the rest), then models the 1 m passage (plastered sides and ceiling,
  a marble floor), three marble steps inside it and the door at its back, 0.51 m up (the core's footprint is
  unchanged, so one cannot walk in yet). No garage door: the garage is next door. The surveyed `carport` (a
  dark panel on the wall and a flat roof on posts standing out into the street) is gone; the outside space
  is the footprint's notch at the SE end (the floor plan's 6.30 × 2.50 m notch), now under a light timber
  pergola: the surveyed rectangle less the house, posts only where it does not rest on a wall, rafters across,
  nothing beyond the building line. The master bedroom's balcony, drawn before as a dark loggia in the street
  wall, is on the notch's side wall over the outside space (`on: "Side"`), where the plan has it. The client
  puts no generic shutters on the walls the detail lists as `plain` (the street wall and the walls round the
  notch). The roof parasol stays as it was (the owner confirmed it). Open for the owner: what is in the
  outside space at ground level (`docs/spawn-area.md` §10).
  `?player=0` (development) hides the player for screenshots of what stands behind them (`g4_*`).
- 2026-12-20 — **The home, second owner correction, with the architect's drawings** (the owner's architect
  drawings (2026-12-20): first-floor plan, roof plan, ground-floor outline; only dimensions are kept, see
  `docs/spawn-area.md` §10, which also records the first-floor room layout for the interior to come). The
  outline is replaced from the drawings (`b-home-outline`: street wall 12.45 m, the notch 2.44 × 6.30 m, the
  master bedroom wing 3.87 m deep reaching 2.44 m past the main SE wall). The arched window is an open arch
  into a recessed mini-veranda 1 m deep (terrace door and shutters at its back, a clothes line in the laundry
  space behind the wall): a second real opening (`veranda`), cut like the entrance. The entrance is 1.5 m deep:
  two steps, then a 0.5 m landing at the hall floor. Two windows right of the door, the first bigger. First
  floor: the living-room window close to balcony 2's door, a small kitchen window by balcony 3's door. The
  master bedroom's balcony is on the wing's street-facing wall, its door into the bedroom; the WC's small high
  window is on the notch's side wall, partly over it. A low sloping lean-to (sheet roof, `Sheet` material)
  replaces the pergola over the outside space. Windows and balconies with `on: "Side"` go to the nearest wall
  over 1 m; balconies take a `door` offset. Roof: a smaller studio, the stair head beside it, the boiler room at
  its SE end, and a 1.3 m walkway to the terrace over the master bedroom (core test). The furniture is
  rebuilt to real sizes: an oval teak table with six chairs turned to it, an octagonal parasol on a weighted
  base, two loungers apart facing NW, pots of different sizes with plants. Open for the owner: the outside
  space at ground level, the veranda's heights, the windows' exact sizes (`docs/spawn-area.md` §10). The
  interior (starting in bed in the master bedroom) is next.

- 2026-12-20 — **Modelled people instead of the stand-in figure** (`docs/characters.md`). The gameplay being
  designed (`docs/gameplay.md`) is about recognising people, which capsule-and-sphere figures cannot carry. People
  are now built from recipes (`assets/source/people.json`: body, age, skin, hair, clothes) by MakeHuman's Blender
  add-on MPFB, headless, like the town's other models. Chosen over hand-modelling each person (far more work per
  character) and over ready-made low-poly packs (stylised, and no control over age and build): one recipe is a
  few lines, a build takes 3 s, and everything used is CC0. MPFB (GPL-3.0) is a build-time tool that is not on
  `docs/libraries.md`: nothing of it ships. All models share one skeleton and have **no animation clips**: the
  stand-in's animator (poses to joint angles) drives the bones directly through a per-bone rest-pose correction
  (`render/people.ts`), so every existing pose works and no mocap had to be found or retargeted. A model is about
  500 kB; it loads when the player first comes within 120 m, and the stand-in shows until then.
- 2026-12-20 — **The player chooses who they are**: four ready-made characters as portraits on the title card
  (`chooser.ts`, kept in `localStorage`; `?as=player-b` overrides). `web/people.html` is a development gallery of
  every model in every pose; it is not part of the game build.
- 2026-12-20 — **The first day is rules in Rust, not a data format** (`day.rs`, `script.rs`; `docs/gameplay.md`).
  One day inside the circle round the home: no drinking water in the morning (six-pack at the mini-market, or your
  own bottles at the water machine once somebody tells you), dinner out in the evening (the waiter's
  recommendation, or what the cook shows you at the counter), and the terrace at night, where the day gets one to
  five stars with a reason for each. `Day { stage, purse, notebook }` lives in `Explore`; the stage is an enum
  that only moves forward (`Thirsty → Evening → Night`), choices are a typed `Choice` offered per
  `Venue` (a spot or a person), and what you learn is a `Fact` in the notebook. Why not a quest/dialogue data
  format yet: with one day written there is nothing to generalise from, and typed rules get exhaustiveness checks
  and a property test for free. The words are already apart from the rules (`script.rs`), which is the part that
  would move to data after about three such days (rule of three). Everything the HUD shows about the day comes
  from core through `View` (objective, options with prices, notebook, terrace card), so the client holds no
  rules; the current line of a conversation comes the same way (`view.speech`), because what people say now
  depends on the day.
- 2026-12-20 — **The neighbours come from `neighbourhood.json`, not through `story.json`.** Four invented people
  (Kyria Katerina the neighbour, Giorgos of the mini-market, Vangelis the waiter, Kyra Rena the cook) and the
  water machine are hand-placed in local metres and added with `World::with_neighbourhood` (wasm:
  `Game.add_neighbourhood`), after the town's people so nobody's id changes. Why separate: they are gameplay, not
  map, and this way adding or moving one does not regenerate the world or its tiles. A core test checks that each
  stands on open ground near home, clear of walls and parked cars and out of talk range of the others.
  The rule for real places (`docs/gameplay.md`): businesses keep their names, the people are game characters, and
  nothing unflattering is pinned on a named business, so the frozen swordfish is served at "the new taverna",
  not at Trata. The mini-market has no shopfront yet and the taverna is the real fronts under the vine canopy;
  both want modelling when the neighbourhood's interiors are built.
- 2026-12-20 — **The light follows the day.** `environment.ts` gets `light("Morning" | "Evening")`: when the
  water is home (`Effect::EveningFell`) the sun drops to the west-north-west and turns gold. A switch, not a
  clock: time of day is still not an input to core beyond the day's stage.

## Businesses

Real Parikia businesses the game shows, with where their position comes from (checked 2026-12-07; shops move
and close, so re-check before relying on any of it). Names are shown as on their signs; the descriptions and
sign colours are the game's own, not the businesses' branding.

| Business | Kind | Position from | Accuracy |
|---|---|---|---|
| Little Green Rocket | restaurant | OSM node 5064390126 (Nominatim) | map node |
| Cava Tassos | wine & spirits | marked on the map by someone who knows the town: harbour road beside Zoumis (the directories' Zoodochou Pigis square address is the office) | reported |
| Acropolis Car Rental | car rental | OSM node 9720608717 ("Akropolis") | map node |
| Nemobar | bar | OSM node 4309097169 | map node |
| Hops & Colors | craft-beer bar | OSM node 8871388265 | map node |
| Mikro Cafe | café | marked on the map and photographed by someone who knows the town: the fountain square at the top of V. Gravari (HappyCow: moved from Market Street) | reported |
| Polos Shop | shop | marked on the map by someone who knows the town: Market Street by Dodoni (Polos Group's own site: "the heart of Parikia Market street") | reported |
| Polos Tours | travel agency | OSM node 6044579027 | map node |
| Vanilla | ice cream | OSM node 6813097685 | map node |

The seafront's shopfronts (2026-12-12) come from `assets/source/seafront-businesses.json`: 55 businesses with
their kind and name, from OpenStreetMap (ODbL 1.0) and Overture Maps Foundation places (CDLA Permissive 2.0,
which allows use with attribution; given in `world.json`'s `attribution`). A name found only in Google or
Wanderlog listings is not used: the sign then shows the kind in Greek.

To add one, append it to `businesses` in `assets/source/story.json` (lat/lon of its door, optional `faces` lat/lon
to pick the wall facing a square, optional `furniture` colours) and re-run the converter.

## Street reference

Openly licensed photos used as visual reference (not redistributed), all on Wikimedia Commons:
`Alley_in_Parikia,_Paros.075858.jpg`, `Alley_near_Kastro,_Paroikia,_Paros,_075820.jpg`,
`Alley_behind_the_Kastro,_Paroikia,_Paros,_080387.jpg`, `Alleyway_in_Parikia_with_staircase,_130537.jpg`,
`External_staircases,_Parikia,_Paros,_113621.jpg`, `Remnants_of_the_ancient_world_in_a_walkway,_Paroikia,_Paro22.jpg`
(lanes, flags, steps), `20221101_439/441/443/437/489_Paros.jpg` (port road, Agios Nikolaos square, seafront
Akti Poseidonos), `20230506_Paros315.jpg` (paved terrace). What they show, and what the game now does:

- Old-town lanes 2–4 m wide: irregular grey-blue slate/marble flags, 40–80 cm, with 5–10 cm lime joints → `lane` texture.
- External stairs and steps: whitewashed treads and nosings → stair geometry with lime nosings.
- Port road and squares: asphalt beside flag pavements; Agios Nikolaos square is flags with white joints.
- Seafront: pale asphalt road, parking strip, palms and a bank of white boulders above the water → `shore.ts`,
  seafront palms and beach tamarisks. North of the ferry quay (owner's photos): palms on the town side, a marble
  promenade with bollards and lamps on the sea side, and a stone quay wall → `seafront.ts`, `seawalls`.
- Side streets: patched concrete → `concrete` texture.

Textures: CC0 from [Poly Haven](https://polyhaven.com) — Stone Tiles 02 (Charlotte Baglioni), Asphalt 04
(Jenelle van Heerden, Sergej Majboroda), Brushed Concrete 03 (Amal Kumar), Brown Mud Dry (Rob Tuytel; the unpaved lots). CC0 needs no attribution; it is
given anyway.

## Towards photo-real

1. **People**: done as far as MakeHuman/MPFB bodies on a shared skeleton, animated by code (`docs/characters.md`).
   Still open: motion-captured clips in place of the hand-tuned gait, facial expressions, skin subsurface
   (`MeshPhysicalMaterial` transmission/thickness or a custom SSS pass) and better hair.
2. **Buildings**: a Blender (or Houdini) step that turns footprints into detailed Cycladic houses: rounded
   parapets, stair-cases, door frames, balconies, bougainvillea. Bake to `.glb` per town block with KTX2
   textures. Use photographed plaster and stone materials, not procedural ones.
3. **Rendering**: post-processing (SSAO/GTAO, bloom, colour grading), cascaded shadows, baked or probe GI, and
   time-of-day.
4. **Terrain**: plants are simple blobs. Swap in scanned or SpeedTree-style glTF bushes and pines behind
   `render/vegetation.ts`, add dry-stone terrace walls (OSM `barrier=wall` where mapped) and a finer DEM (Greek
   Cadastre 5 m) for the small Kastro rise the 30 m data smooths away.

## Ideas / next steps

- Phrygana bushes as leaf-card cushions like the trees (thousands of instances: watch the frame cost), and
  bougainvillea on house walls.
- Bake textures offline (or in a worker): they take about 2 s on the main thread at startup.
- More parked vehicles: scooters, quads and buggies (the survey's scooter spots are low confidence), and
  surveys of other streets (another file in `SURVEYS`); the kiosk with red umbrellas by Agios Nikolaos; grey
  (not lime) joints for the promenade flags; the whitewashed base
  strip on house walls; drainage channels down the middle of some lanes.
- Pavements and kerbs in core (stand on them, step up) once the rules know about paths.
- Bougainvillea, cats; boats rocking a little (the core deck would need to follow).
- Businesses: opening hours from OSM (`opening_hours`) once time is an input; people working in them; more
  shops from OSM `shop=*`/`amenity=*` nodes (there are ~290 in the extract) with the same storefront code.
- **Gameplay next** (`docs/gameplay.md`): a second and third day (the fuse that blows and Nikos the electrician;
  the water cut and the angry neighbour), then the skills and the traits; the mini-market's shopfront and the
  taverna's counter as places you can see; sitting at a table; save the day (`Explore` serialises already).
- Day/night cycle and time as an input to core: shops open and close, people move between places on schedules.
- People who remember what you talked about; small favours and errands as the first "quests".
- Save/load (serialise `Explore`; `World` is regenerated from `world.json`).
- Fast travel to discovered places (`Event::Teleport` already exists as a development aid).
- Audio: footsteps per surface (`Ground::Land(Cover)` is ready for it), sea, cicadas, church bells; effects already come out of core (`Jumped`, `Landed`, `Splashed` …).
- **Roadmap for the map (2026-12-12).** Do not enlarge the map until the owner is satisfied with the current
  area. Then, first, complete the seafront to the beach where today's render stops (the Livadia side, east and
  north-east of the fishing harbour); then go towards the Kastro chunk by chunk, each checked against the aerial
  imagery and the owner's photos (`docs/photo-reference.md`, the photo-derived reference index, descriptions
  only) before the next. Only after that the rest of Parikia, then Naoussa and Lefkes.
- Open: the two smaller Norfolk Island pines of the 2015 photos (one perhaps by the post office arcade); the
  home's exact terrace and structure sizes; what is in the outside space at the home's SE end, under the pergola;
  the backdrop's scattered white houses (Krios, the lower slopes) and more landmarks (Christou tou Dasous, Panagia
  Thapsana, Longovarda: `docs/photo-reference.md`); a finer backdrop near the map edge (64 m cells show as facets
  on the hill behind the town); the other quays and moles of the bay as the map grows (survey them the same way:
  `harbours.json` `quays`/`piers`); the Trata's real awning size and stripe width (from a photo, not guessed).
