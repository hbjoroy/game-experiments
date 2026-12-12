"""Boats for Parikia's harbours, modelled in Blender: a varka (small open fishing boat), a caique
(the island's wooden fishing boat with a wheelhouse), a RIB, a sailing yacht and a motor cruiser,
and the steel cradle a hauled-out boat stands on, written to one glTF (`boats.glb`) that the web
client instances at the boats in the tile files.

    blender -b -P assets/scripts/blender_boats.py -- assets/export/models/boats.glb

Conventions (the client and the rules rely on them):
- Blender units are metres, z up, the bow towards +x. The origin is midships on the waterline, so
  an afloat boat stands at sea level; the client scales a model uniformly by the boat's length over
  HULL's length (BoatKind::hull in crates/core/src/world.rs, BOAT_HULL in osm_to_world.py).
- Each hull's plan outline is the core's: the beam widest just aft of midships (x = -0.08 L), a
  point at the bow, the transom STERN of the half beam; its sheer at midships is HULL's deck height,
  where the rules stand the player. The script checks length, beam and deck and fails otherwise.
- The Cradle model is CRADLE (0.45 m) high under a keel at z = 0 at its top; the client scales its
  plan with the boat and keeps its height.
- Materials by name: Hull (white topsides), Band (the coloured sheer strake; the client tints it per
  boat), Antifoul (below the waterline), Deck, Cabin (wheelhouses and coachroofs; tinted on caiques),
  Glass, Trim (dark fittings, engines, masts), Wood, Canvas (furled sails, covers), Tube (RIB tubes),
  Steel (the cradle). Flat shaded, no textures.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

MATERIALS = ["Hull", "Band", "Antifoul", "Deck", "Cabin", "Glass", "Trim", "Wood", "Canvas", "Tube", "Steel"]
SLOT = {name: i for i, name in enumerate(MATERIALS)}
COLOURS = {
    "Hull": (0.92, 0.92, 0.9, 1),
    "Band": (0.1, 0.3, 0.65, 1),
    "Antifoul": (0.45, 0.1, 0.08, 1),
    "Deck": (0.75, 0.68, 0.55, 1),
    "Cabin": (0.9, 0.9, 0.88, 1),
    "Glass": (0.05, 0.07, 0.09, 1),
    "Trim": (0.08, 0.08, 0.09, 1),
    "Wood": (0.45, 0.3, 0.17, 1),
    "Canvas": (0.85, 0.83, 0.75, 1),
    "Tube": (0.3, 0.32, 0.34, 1),
    "Steel": (0.35, 0.36, 0.38, 1),
}
# length, beam, deck (sheer at midships above the waterline), draft, stern (transom half-width share).
# Keep in sync with BoatKind::hull in crates/core/src/world.rs and BOAT_HULL in osm_to_world.py.
HULL = {
    "Varka": (5.5, 2.0, 0.6, 0.4, 0.55),
    "Caique": (9.0, 3.0, 0.85, 1.0, 0.3),
    "Rib": (6.0, 2.4, 0.65, 0.35, 0.9),
    "Yacht": (13.0, 4.0, 1.1, 2.0, 0.85),
    "Cruiser": (11.0, 3.6, 1.3, 0.9, 0.9),
}
CRADLE = 0.45
# The core's plan outline: (share of the length from midships, share of the half beam).
OUTLINE = [(0.5, 0.0), (0.28, 0.82), (-0.08, 1.0), (-0.5, None)]


def half_beam(x: float, stern: float) -> float:
    """Half-width share at x (a share of the length, -0.5 stern .. 0.5 bow), along the core's outline
    with the straight runs rounded a little so the hull reads as a hull."""
    pts = [(0.5, 0.0), (0.28, 0.82), (-0.08, 1.0), (-0.5, stern)]
    for (x0, w0), (x1, w1) in zip(pts, pts[1:]):
        if x1 <= x <= x0:
            t = (x0 - x) / (x0 - x1)
            straight = w0 + (w1 - w0) * t
            bulge = 0.06 * math.sin(math.pi * t) if x0 == 0.5 else 0.0
            return min(1.0, straight + bulge)
    return stern


def face(bm, verts, slot):
    f = bm.faces.new(verts)
    f.material_index = SLOT[slot]
    return f


def hull(bm, kind: str, sheer_rise: float, body_draft: float, band: float = 0.18) -> None:
    """The hull: a loft of rings from transom to stem. Each half ring runs sheer, band foot, boot top
    (just over the waterline), bilge, keel; faces get Band, Hull or Antifoul by the ring segment."""
    length, beam, deck, _, stern = HULL[kind]
    half = beam / 2
    n = 16
    xs = sorted({round(-0.5 + k / n, 4) for k in range(n + 1)} | {-0.08, 0.28})

    def ring(xf: float) -> list:
        w = max(half_beam(xf, stern), 0.015) * half
        t = xf + 0.5
        sheer = deck + sheer_rise * max(0.0, (t - 0.45) / 0.55) ** 2 + 0.06 * max(0.0, (0.3 - t) / 0.3)
        keel = -body_draft * (1 - 0.65 * max(0.0, (xf - 0.25) / 0.25) ** 1.5)
        side = [
            (w, sheer),
            (w * 0.995, sheer - band),
            (w * 0.93, 0.06),
            (w * 0.7, keel * 0.6),
            (w * 0.12, keel),
        ]
        return [Vector((xf * length, y * s, z)) for s in (1, -1) for y, z in (side if s == 1 else side[::-1])]

    rings = [[bm.verts.new(p) for p in ring(xf)] for xf in xs]
    m = len(rings[0])
    slots = ["Band", "Hull", "Antifoul", "Antifoul", "Antifoul", "Antifoul", "Antifoul", "Hull", "Band"]
    for a, b in zip(rings, rings[1:]):
        for k in range(m - 1):
            face(bm, [a[k], b[k], b[k + 1], a[k + 1]], slots[k])
    # transom, and the deck as a strip of quads between the two sheers
    face(bm, rings[0][::-1], "Hull")
    for a, b in zip(rings, rings[1:]):
        face(bm, [a[0], a[-1], b[-1], b[0]], "Deck")


def box(bm, centre, size, slot: str, rotation=Matrix.Identity(3)) -> None:
    matrix = Matrix.Translation(Vector(centre)) @ rotation.to_4x4() @ Matrix.Diagonal((*size, 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix)
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = SLOT[slot]


def rod(bm, a, b, radius: float, slot: str, sides: int = 6) -> None:
    a, b = Vector(a), Vector(b)
    d = b - a
    rot = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
    geom = bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=d.length, matrix=Matrix.Translation((a + b) / 2) @ rot)
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = SLOT[slot]


def cabin(bm, x0, x1, half_w, z0, height, slot="Cabin", window=0.35, roof_over=0.08) -> None:
    """A box cabin from x0 (aft) to x1 (fore) with a band of windows and a slightly wider roof."""
    cx, lx = (x0 + x1) / 2, x1 - x0
    box(bm, (cx, 0, z0 + (height - window) / 2 - 0.02), (lx, 2 * half_w, height - window), slot)
    box(bm, (cx, 0, z0 + height - window / 2 - 0.02), (lx - 0.04, 2 * half_w - 0.04, window), "Glass")
    box(bm, (cx, 0, z0 + height), (lx + 2 * roof_over, 2 * half_w + 2 * roof_over, 0.06), slot)


def varka(bm) -> None:
    length, beam, deck, draft, _ = HULL["Varka"]
    hull(bm, "Varka", 0.22, draft, band=0.14)
    # wooden rubbing strake, thwarts, an engine box and a short mast for the lamp
    box(bm, (-0.6, 0, deck + 0.18), (0.7, 0.6, 0.36), "Wood")
    box(bm, (0.6, 0, deck + 0.03), (0.3, beam * 0.8, 0.06), "Wood")
    rod(bm, (1.2, 0, deck), (1.2, 0, deck + 1.6), 0.04, "Wood")
    box(bm, (-2.1, 0, deck + 0.05), (0.5, beam * 0.5, 0.1), "Canvas")


def caique(bm) -> None:
    length, beam, deck, draft, _ = HULL["Caique"]
    hull(bm, "Caique", 0.75, draft * 0.75, band=0.22)
    # keel, wheelhouse aft, mast and boom forward, bulwark rail, a pile of nets
    box(bm, (0, 0, -draft * 0.85), (length * 0.7, 0.18, draft * 0.3), "Antifoul")
    cabin(bm, -3.3, -1.3, 0.85, deck, 1.95, "Cabin", window=0.5)
    rod(bm, (1.2, 0, deck), (1.2, 0, deck + 5.0), 0.09, "Wood")
    rod(bm, (1.2, 0, deck + 1.6), (3.4, 0, deck + 1.1), 0.05, "Wood")
    rod(bm, (-2.3, 0, deck + 1.95), (-2.3, 0, deck + 3.2), 0.04, "Trim")
    box(bm, (2.3, 0, deck + 0.18), (1.6, 1.4, 0.36), "Canvas")
    box(bm, (-4.1, 0, deck + 0.15), (0.6, 1.8, 0.3), "Wood")


def rib(bm) -> None:
    length, beam, deck, draft, stern = HULL["Rib"]
    hull(bm, "Rib", 0.12, draft, band=0.05)
    # the tube along the outline, a console with a screen, an outboard
    pts = [Vector((xf * length, half_beam(xf, stern) * beam / 2 * 0.93, deck + 0.05)) for xf in (-0.5, -0.3, -0.08, 0.12, 0.28, 0.42, 0.49)]
    for side in (1, -1):
        for a, b in zip(pts, pts[1:]):
            rod(bm, (a.x, a.y * side, a.z), (b.x, b.y * side, b.z), 0.22, "Tube", 8)
    box(bm, (-0.2, 0, deck + 0.45), (0.7, 0.8, 0.9), "Hull")
    box(bm, (0.08, 0, deck + 1.05), (0.12, 0.7, 0.35), "Glass", Matrix.Rotation(-0.5, 3, "Y"))
    box(bm, (-0.9, 0, deck + 0.25), (0.8, 1.2, 0.5), "Canvas")
    box(bm, (-3.15, 0, deck - 0.1), (0.35, 0.4, 0.95), "Trim")


def yacht(bm) -> None:
    length, beam, deck, draft, _ = HULL["Yacht"]
    hull(bm, "Yacht", 0.3, 0.75, band=0.12)
    # fin keel and rudder, coachroof, mast, boom with the furled main, guard rail
    box(bm, (0.3, 0, -1.35), (1.4, 0.22, 1.3), "Antifoul")
    box(bm, (0.3, 0, -1.9), (1.6, 0.5, 0.2), "Trim")
    box(bm, (-5.3, 0, -0.75), (0.5, 0.12, 0.9), "Antifoul")
    cabin(bm, -1.8, 2.6, 1.25, deck, 0.55, "Cabin", window=0.2, roof_over=0.04)
    rod(bm, (1.6, 0, deck + 0.5), (1.6, 0, deck + 16.0), 0.09, "Trim")
    rod(bm, (1.6, 0, deck + 1.6), (-3.4, 0, deck + 1.6), 0.07, "Trim")
    rod(bm, (1.4, 0, deck + 1.75), (-3.2, 0, deck + 1.75), 0.16, "Canvas")
    rod(bm, (1.6, 0, deck + 16.0), (6.2, 0, deck + 0.2), 0.02, "Trim", 4)
    rod(bm, (1.6, 0, deck + 16.0), (-6.3, 0, deck + 0.2), 0.02, "Trim", 4)
    for side in (1, -1):
        rod(bm, (-6.2, 1.55 * side, deck + 0.6), (4.5, 1.55 * side, deck + 0.6), 0.02, "Trim", 4)


def cruiser(bm) -> None:
    length, beam, deck, draft, _ = HULL["Cruiser"]
    hull(bm, "Cruiser", 0.35, draft, band=0.25)
    # saloon with a raked screen, flybridge with its console and a bimini, bathing platform
    cabin(bm, -2.6, 2.2, 1.45, deck, 1.6, "Cabin", window=0.6)
    box(bm, (2.45, 0, deck + 0.9), (0.6, 2.6, 1.0), "Glass", Matrix.Rotation(0.6, 3, "Y"))
    box(bm, (-1.4, 0, deck + 1.95), (2.4, 2.4, 0.5), "Cabin")
    box(bm, (-0.6, 0, deck + 2.45), (0.5, 0.9, 0.5), "Trim")
    box(bm, (-1.4, 0, deck + 3.15), (2.6, 2.6, 0.05), "Canvas")
    for dx in (-2.6, -0.2):
        for side in (1, -1):
            rod(bm, (dx, 1.25 * side, deck + 2.2), (dx, 1.25 * side, deck + 3.12), 0.025, "Trim", 4)
    box(bm, (-5.7, 0, 0.35), (0.6, beam * 0.8, 0.08), "Deck")
    for side in (1, -1):
        rod(bm, (-1.0, 1.65 * side, deck + 0.75), (4.0, 1.3 * side, deck + 0.75), 0.02, "Trim", 4)


def cradle(bm) -> None:
    """A steel boat cradle for a boat of length 1 m-units scaled by the client: two keel beams on the
    ground, four posts with pads, CRADLE high under the keel (z 0 is the keel, the ground at -CRADLE)."""
    for x in (-1.6, 1.6):
        box(bm, (x, 0, -CRADLE + 0.08), (0.18, 2.2, 0.16), "Steel")
        box(bm, (x, 0, -0.06), (0.5, 0.3, 0.12), "Wood")
        for y in (-0.9, 0.9):
            rod(bm, (x, y, -CRADLE), (x, y * 0.75, 0.55), 0.05, "Steel")
            box(bm, (x, y * 0.73, 0.58), (0.3, 0.05, 0.3), "Wood", Matrix.Rotation(-0.6 * math.copysign(1, y), 3, "X"))
    box(bm, (0, 0, -CRADLE + 0.08), (3.4, 0.16, 0.14), "Steel")


MODELS = {"Varka": varka, "Caique": caique, "Rib": rib, "Yacht": yacht, "Cruiser": cruiser, "Cradle": cradle}


def build(name: str, make, mats: list) -> bpy.types.Object:
    bm = bmesh.new()
    make(bm)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = False
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if name in HULL:
        length, beam, deck, _, _ = HULL[name]
        hull_verts = [v.co for p in me.polygons if p.material_index in (SLOT["Band"], SLOT["Hull"], SLOT["Antifoul"]) for v in (me.vertices[i] for i in p.vertices)]
        xs, ys = [c.x for c in hull_verts], [c.y for c in hull_verts]
        mid = [c.z for c in hull_verts if abs(c.x + 0.08 * length) < 1e-3 and abs(abs(c.y) - max(ys)) < 0.05]
        if abs(max(xs) - min(xs) - length) > 0.02 or abs(max(ys) * 2 - beam) > 0.02 or not mid or abs(max(mid) - deck) > 0.08:
            raise SystemExit(f"{name}: hull {max(xs) - min(xs):.2f} x {max(ys) * 2:.2f}, deck {max(mid) if mid else None}, want {length} x {beam}, deck {deck}")
    return ob


def main() -> None:
    out = Path(sys.argv[sys.argv.index("--") + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = []
    for n in MATERIALS:
        m = bpy.data.materials.new(n)
        m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = COLOURS[n]
        mats.append(m)
    objects = [build(name, make, mats) for name, make in MODELS.items()]
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_normals=True,
        export_texcoords=False,
        export_materials="EXPORT",
    )
    for o in objects:
        print(f"{o.name}: {sum(len(p.vertices) - 2 for p in o.data.polygons)} triangles", flush=True)
    print(f"wrote {out}: {len(objects)} boat models", flush=True)


if __name__ == "__main__":
    main()
