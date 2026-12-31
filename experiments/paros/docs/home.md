# paros: the inside of the home

The game begins in bed. The main character's home is a first-floor apartment you can walk through: out of
the bedroom, along the corridor, past the kitchen and the living room to the entrance hall, down the
house's stairs to the street door, or up them to the roof terrace. It is the only house in town with an inside.

The rooms are simplified and rounded to what the game needs; they are a home for the character, not a
record of a building.

## The pieces

| Piece | What it does |
|---|---|
| `assets/source/home-interior.json` | The plan, edited by hand: rooms, walls, openings, stairs, rails, furniture, the bed |
| `assets/scripts/home_interior.py` | Plan → `assets/export/home.json`: the upright boxes the rules need, the rooms, the bed, the street door. Also the holes in the outer walls, for the converter |
| `assets/scripts/blender_home.py` | Plan → `assets/export/models/home.glb`: what it all looks like, with the daylight baked in |
| `crates/core/src/home.rs`, `home_tests.rs` | `Home`, `Room`, `Setting`; tests that walk from the bed to every room, the street, the balcony and the roof |
| `web/src/render/home.ts` | Materials for the model; lays the duvet flat when you get up; puts the water on the worktop |
| `web/src/render/water.ts` | The crate of bottles and the six-pack, in the kitchen and in the hand |
| `web/home.html`, `web/src/homeGallery.ts` | Development page: the rooms alone, without the town |

All positions in the plan are in the house's own frame, in metres: x along the street wall from its
south-east corner, y from that wall into the house, z up from the apartment's floor.

## Rules

- The home's boxes replace the building's one solid body (`World::body`), so there is air inside. From
  outside the house is as solid, and as climbable, as before.
- A solid now has a bottom as well as a top: you walk under a ceiling, a landing or the arch, and jumping
  stops at them.
- Stairs are walked as a smooth ramp of thin slabs; the treads are only drawn.
- Indoors a run becomes a walk and a sprint a jog, and walls are not climbed.
- People are nine tenths of life size (`movement::BODY`), the rooms are not: that leaves space to walk between the furniture.
- The kitchen is a place to use (`Spot::Kitchen`): anywhere in the room will do. The crate of empty bottles waits
  on the worktop, the errand's water is put there, and in the evening you can stay in from there. The street
  door (`Spot::Door`) only ends the day.
- `Motion::Lying` is the first moment of the game. Any wish to move, a jump or `E` gets you up
  (`Motion::GettingUp`, 2.2 seconds, `Effect::GotUp`).
- `View::setting` says which room you are in. The client then brings the camera closer with a wider lens
  and lets the eye adapt to the shade.

## Changing something

1. Edit `home-interior.json`.
2. A window or door in an outer wall (`"facade": true`) also changes the house's outside: run
   `osm_to_world.py` first, and `build_models.sh` instead of step 3.
3. For everything else (about half a minute):

   ```bash
   python3 assets/scripts/home_interior.py assets/export/world.json assets/export/home.json
   blender -b -P assets/scripts/blender_home.py -- /tmp/home.glb
   npx -y @gltf-transform/cli@4 meshopt /tmp/home.glb assets/export/models/home.glb
   ```

4. Look: `cd web && npx vite`, then `http://localhost:5173/home.html`. In the console,
   `__shoot(x, y, eye, yaw, pitch)` takes a view from a spot in the house's frame; `?water=Filtered` puts the
   water on the worktop.
5. `cargo test -p paros_core home_tests`: every room must still be reachable.

In the game itself, `?play&at=x,y,z` (town metres) starts on the highest floor below `z`, so in a room.

## Not there yet

- Doors stand open and cannot be closed; of the rooms only the kitchen can be used.
- The apartment below and the upper neighbours are closed doors.
- No evening light from the lamps: evenings only dim the rooms.
