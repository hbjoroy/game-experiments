# People

Eight people, one skeleton, one set of motions. Bodies, clothes and hair are MakeHuman assets put together by script;
the motion is motion capture from Carnegie Mellon University, retargeted by script; the rest happens every frame in
`godot/scripts/person.gd`.

## The pieces

| File | What it is |
|---|---|
| `assets/source/people.json` | who they are: body, age, skin, hair, clothes, colours, height |
| `assets/source/motion.json` | which seconds of which CMU take make each clip |
| `assets/scripts/build_people.sh` | builds everything below, in order |
| `assets/scripts/people_rig.py` | the skeleton, the glTF writer and the licence check, shared by the two builders |
| `assets/scripts/blender_people.py` | bodies → `godot/models/people/<id>.glb` and `looks.json` |
| `assets/scripts/make_people_textures.py` | → `godot/models/people/textures/` (skins, hair, cloth, fine normals) |
| `assets/scripts/fetch_cmu.py` | takes → `assets/cache/cmu/` (not in git) |
| `assets/scripts/blender_motion.py` | takes → `godot/models/people/motion.glb` and `motion.json` |
| `godot/materials/Person*.gdshader`, `.tres` | skin, eyes, brows and lashes, hair, cloth |
| `godot/scripts/person.gd` | `class_name Person`: blends, plants the feet, looks around, blinks, swings the skirt |
| `godot/dev/people.gd` | takes the pictures and the measurements |

## Frame

A person faces **+x**, y is up, and the right hand is at +z; the origin is on the ground between the feet. In Godot
`rotation.y` is therefore the heading of the rules (radians counter-clockwise from east), with nothing to add. While
swimming the origin is 1.25 m (times `body_scale`) below the surface; while lying it is on the mattress under the hips, feet towards +x.

## Using a person

```gdscript
var person := Person.new()
add_child(person)
person.setup("player-a", 0.0)                    # 0: the height in people.json
person.look_at_point = Vector3.INF               # or a point in the world to look at
person.speaking = true                           # whether the mouth moves while "Talking"
person.show_motion("Walk", 1.6, 0.0, delta)      # every frame, after moving the node
```

Motions: `Idle Walk Run Sprint Airborne Climbing Mantling Swimming Lying GettingUp Talking`. `speed` is metres a second over
the ground (up the wall for a climb), `progress` 0..1 is for Mantling and GettingUp. Steps are as long as the speed
needs, so feet do not slide. Hair is cut out with alpha to coverage: its edges are
smooth with MSAA (as in `dev/people.gd`); without it they lean on what else smooths the picture (FSR2, SMAA).

## Clips

| Clips | Source |
|---|---|
| idle; talk, talk_2, talk_3 | CMU 113_21; 138_50, 138_33, 19_08 (only the upper body: the actors walked about) |
| walk, jog | CMU 16_22, 09_01, set to 1.6 and 3.9 m/s |
| sprint | **not a sprint take**: the jog 09_01 with longer, quicker steps, higher knees and more lean |
| jump, land; leap | CMU 16_03; 127_25. `land` is built but not played: a landing is a spring in the knees |
| swim, breast | CMU 126_12, 126_05 |
| lie, get_up | CMU 113_08 and 113_15, fitted to the bed; partly posed |
| climb, mantle, tread | **no take**: posed in `blender_motion.py`, hands and feet placed with inverse kinematics |

Fingers, face, gaze and skirts are not in the takes; they are made in `person.gd`.

## Build

Needs Blender 5.2 with the MPFB add-on (2.0.18 was used), and in MPFB these asset packs from
<https://static.makehumancommunity.org/assets/assetpacks.html>: `makehuman_system_assets`, `shirts01`, `pants01`, `shoes01`,
`dress01`, `skirts01`, `hair01`, `faceunits01`. Python needs numpy and Pillow.

```bash
MPFB_HOME=<that Blender's BLENDER_USER_RESOURCES> assets/scripts/build_people.sh
```

## Looking at it

The first argument is the folder for the pictures; the names after it are listed at the top of `dev/people.gd`.

```bash
xvfb-run -a godot --path godot --rendering-driver vulkan --resolution 1280x720 -s dev/people.gd -- /tmp/people stand walk climb:player-d
godot --headless --path godot -s dev/people.gd -- /tmp/people check     # do feet slide, do joints jump
```

## Sources and licences

- **MakeHuman bodies, skins, hair and clothes: CC0.** The licence is read from each asset's own file header, not from the
  pack: packs that call themselves CC0 hold pieces marked AGPL3 and CC BY. `only_cc0` in `people_rig.py` stops the build
  at such a piece. (The face shapes in `faceunits01` have no header; the list in the pack gives CC0 for each.)
- **CMU motion capture**: free for any use, also in products, but the data itself may not be resold. Taken from a copy that
  has each take as a .glb (address in `motion.json`). Credit line for the game's credits:

  > The data used in this project was obtained from mocap.cs.cmu.edu. The database was created with funding from NSF
  > EIA-0196217.

- Giorgos' beard, the fine skin, weave and fold textures, and all posed motion: our own.
