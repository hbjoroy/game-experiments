# paros: characters

The people in the game (the locals, and the characters the player chooses between) are built from
recipes by the *character kit*: MakeHuman bodies, hair and clothes on one shared skeleton, exported as
one small glTF file each and animated in the client by code. The kit replaced the stand-in figure made
of capsules and a sphere, which is still what a person looks like until their model has loaded, and for
anyone without a recipe.

## The pieces

| Piece | What it does |
|---|---|
| `assets/source/people.json` | The recipes: one per person |
| `assets/scripts/blender_people.py` | Blender + MPFB: builds one rigged `<id>.glb` per recipe |
| `assets/scripts/build_people.sh` | Runs it and compresses the results into `assets/export/models/people/` |
| `assets/scripts/people_portraits.cjs` | Takes the portraits of the player choices for the title card |
| `web/src/render/people.ts` | Loads a model when the player comes near and animates its bones |
| `web/src/render/character.ts` | The stand-in figure, and the animator both share (poses to joint angles) |
| `web/src/player.ts`, `web/src/chooser.ts` | The player choices and the "who are you?" row on the title card |
| `web/people.html`, `web/src/gallery.ts` | Development page: every model side by side, in any pose |

## Adding or changing a person

1. Add a recipe to `people.json`. Its `id` is the person's `id` in `story.json` or `neighbourhood.json`, or `player-<x>` for a
   player choice (then also add it to `PLAYER_CHOICES` in `web/src/player.ts`).
2. `assets/scripts/build_people.sh <id>` (no ids: rebuild everyone, about 3 s each).
3. Look at the result: `cd web && npx vite`, then `http://localhost:5173/people.html?only=<id>`.
   The buttons switch pose; `?pose=Walk`, `?d=<distance>`, `?cy=<height>`, `?yaw=<radians>` frame it.
4. For a player choice: `node assets/scripts/people_portraits.cjs` with the dev server running.

A person's height is not in the recipe: the model is scaled to `look.height` from `story.json` (or the
player choice), so the same recipe serves any height.

## A recipe

```json
{ "id": "manolis",
  "body": { "gender": 1.0, "age": 0.93, "weight": 0.8, "muscle": 0.45 },
  "skin": "old_caucasian_male", "skin_tone": "#f4dcc6",
  "hair": { "asset": "short02", "colour": "#efefef" }, "eyebrows": "eyebrow001",
  "top": { "asset": "namuhekam_male_polo_shirt", "colour": "#e8e4da" },
  "bottom": { "asset": "toigo_wool_pants", "colour": "#4a4038" },
  "shoes": "shoes01", "hat": "jujube_newsboy_cap" }
```

- **`body`**: MakeHuman's macro sliders, each 0 to 1. `gender` 0 is a woman and 1 a man; `age` 0.5 is
  about 25 years, 0.7 about 50, 0.9 about 75; `weight` and `muscle` 0.5 are average. Also `proportions`,
  `height`, `cupsize`, `firmness`, and `race` (`{"asian": 0, "caucasian": 1, "african": 0}` by default).
- **`skin`**: a skin from the system assets, named `<young|middleage|old>_<caucasian|asian|african>_<female|male>`.
  **`skin_tone`** (optional) multiplies a colour over it: keep it pale, it is a tint and not the skin's colour.
- **Pieces**: `hair`, `eyebrows`, `eyelashes`, `beard`, `top`, `bottom`, `dress`, `shoes`, `hat`, `glasses`.
  Each is an asset name, or `{ "asset", "colour", "crop" }`:
  - `colour` reduces the piece's texture to light and shade and multiplies the colour in, so one shirt
    comes in any colour. Without it the piece keeps its own texture.
  - `crop` cuts the piece off below that fraction of the body's height and gives the body its skin back
    there: `0.3` on trousers makes knee-length shorts.

The asset names are the directory names under MPFB's data directory (`clothes/`, `hair/`, `eyebrows/`).
What the installed packs hold that suits a Greek summer:

- Men: `namuhekam_male_polo_shirt`, `elvs_crude_t-shirt_male` (a plain T-shirt once coloured),
  `toigo_fisherman_sweater`, `cortu_cargo_pants` (cropped: shorts), `toigo_wool_pants`,
  `male_casualsuit01` (shirt and jeans in one piece: use as `top`, no `bottom`).
- Women: `toigo_camisole_top`, `toigo_basic_tucked_t-shirt`, `toigo_shift_dress`, `toigo_halter_dress_midi`,
  `toigo_tiered_skirt`, `toigo_long_full_skirt`, `cortu_jeans_shorts`.
- Shoes: `shoes01` to `shoes06`, `toigo_flats`, `toigo_ballet_flats`. Hats: `jujube_newsboy_cap`, `fedora01`.
- Hair: `short01` to `short04`, `bob01`, `bob02`, `long01`, `ponytail01`, `rehmanpolanski_hair_bun_brown`,
  `toigo_inverted_bob`. Beards: `wdg_scruffy_beard`.

Avoid the system suits with the MakeHuman logo on the chest (`male_casualsuit02`, `female_casualsuit01`).
There are no sandals and few men's clothes in the CC0 packs: see "Next" below.

## Setting up the tools

Needed only to rebuild models; the built `.glb` files are committed.

1. **Blender 4.2 LTS** on `PATH` (the same version the town's models use).
2. **MPFB** (MakeHuman for Blender, 2.0.18 or later), from https://extensions.blender.org/add-ons/mpfb/:
   `blender -b --command extension install-file -r user_default -e add-on-mpfb-v2.0.18.zip`
3. **Asset packs**, from https://static.makehumancommunity.org/assets/assetpacks.html, unzipped into
   MPFB's user data directory (`~/.config/blender/4.2/extensions/.user/user_default/mpfb/data/` on Linux).
   The recipes use only CC0 packs: *MakeHuman system assets*, *Shirts 01*, *Pants 01*, *Shoes 01*,
   *Dress 01*, *Skirts 01*, *Hair 01*, *Hats 01*, *Hats 02*, *Glasses 01*, *Bodyparts 05*.

Licences: the MakeHuman base mesh, targets and skins and the packs above are CC0, so the exported
characters need no attribution. MPFB itself is GPL-3.0; it is a tool used at build time, nothing of it
ships with the game. The packs marked CC-BY on that page hold more clothes: using one means adding its
authors to the game's attribution line.

## How a model is built

`blender_people.py`, per recipe: morph the base mesh with the macro sliders; add the `game_engine`
skeleton (53 bones, the Unreal-style names `pelvis`, `spine_01`, `upperarm_l`, `thigh_r`, ...); set the
skin; fit each piece to the body, which also binds it to the skeleton and marks the skin under it as
hidden; crop, colour, thin (pieces are collapsed to a triangle budget: some shoes come with 57,000
triangles) and loosen (a top is pushed 6 mm outwards so it sits over a waistband); bake the morphs in and
delete the hidden skin and MakeHuman's helper geometry; export with WebP textures (1024 px for skin, 512
for the rest). Then glTF-Transform quantises and meshopt-compresses the file.

A finished person is about 500 kB and 40,000 triangles (24,000 of them the body), in six or seven draw
calls. Materials are named by role (`Skin`, `Eyes`, `Brows`, `Hair`, `Beard`, `Top`, `Bottom`, `Dress`,
`Shoes`, `Hat`, `Glasses`). Skin and eyes are opaque; everything else is alpha-tested, which sorts
correctly and casts shadows.

## How a model moves

There are no animation clips. The animator in `character.ts` turns a `Pose` (idle, move at a speed, in
the air, climbing, mantling, swimming, talking) into joint angles for a simple figure: hips, spine, neck,
two shoulders, elbows, thighs and knees. `people.ts` applies those angles to the model's bones. The
figure hangs its arms and legs straight down with every joint's axes aligned to the body, while the
model rests in an A-pose with bones at all angles, so each driven bone gets a fixed correction worked
out once from its rest pose (the comment on `bind` has the formula). Spine and neck bends are shared
along their chains; fingers are curled once into a relaxed hand; hands, feet and collar bones follow.

So every pose the stand-in had works on every model, and a new pose is written once for both.

## Loading

`createPerson(id, look)` returns the stand-in at once. `attend(distance)` is called each frame with the
distance to the player: the model is fetched the first time it is under 120 m, and the person is hidden
beyond 260 m (a skinned mesh cannot be culled by its rest-pose bounds, so distance does it). The
player's own model loads at start.

## Next

- **Clothes.** The CC0 wardrobe is thin for men and has no sandals, sun hats or aprons (waiters, the
  fishmonger). Options: CC-BY packs with attribution, or modelling a few pieces in Blender as `.mhclo`
  assets (MakeClothes), which then fit every body.
- **Faces.** Everyone shares a neutral expression and the eyes do not move. MPFB has expression and
  viseme targets (asset packs *Faceunits 01*, *Visemes*): export a few as morph targets for smiles,
  frowns and speech, which the "helper or exploiter" gameplay will want.
- **Distinct faces.** The macro sliders give age and build; MakeHuman's detail targets (nose, jaw,
  cheeks, ears) are not in the recipe yet. Add them as a `details` map for people who must be
  recognisable across the street.
- **Skirts and long dresses** follow the legs through skinning, so a long stride stretches them and a
  leg can show through. Fine at walking pace; a sprint looks odd.
- **Sitting.** Taverna scenes need a `Sit` pose (and chairs to sit on).
- **Level of detail.** 40,000 triangles per person is fine for a street; a full taverna would want a
  lighter body (MPFB's proxy meshes) at a distance.
- **A character editor.** The player picks one of four ready-made characters. Clothes colours could be
  changed in the client (the materials are named by role); bodies and faces need Blender.
