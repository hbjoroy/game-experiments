"""Trees for Parikia, modelled in Blender: Aleppo pines, olives, date palms, tamarisks and big
broadleaf shade trees, three variants each, written to one glTF (`trees.glb`) the web client instances at the trees in
world.json.

    blender -b -P assets/scripts/blender_trees.py -- assets/export/models/trees.glb

Each tree is a branching trunk (tubes) and foliage made of leaf cards: textured quads whose
texture (needles, leaves, leaflets) the client draws, with alpha cut-out. Card normals point
away from the crown's centre, so a crown is lit like one soft volume rather than a heap of
flat quads, and a vertex colour darkens the inside and underside of the crown, where little
light gets in. Blender units are metres, z up; a tree stands at the origin, at size 1, with the
trunk radius at the ground core uses for collision. Deterministic: every variant has its seed.
"""

import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

MATERIALS = ["Bark", "Leaves", "PalmBark", "Frond"]
SLOT = {name: i for i, name in enumerate(MATERIALS)}
VARIANTS = 3
# The Norfolk Island pine is one tree, a landmark: one variant is enough.
VARIANTS_OF = {"Araucaria": 1}

# Collision radius per unit of tree size, as the converter's TRUNK_RADIUS.
TRUNK = {"Pine": 0.22, "Olive": 0.26, "Palm": 0.24, "Tamarisk": 0.2, "Broadleaf": 0.4, "Araucaria": 0.35}
# Crown radius of a Broadleaf at size 1, as the converter's BROADLEAF_CANOPY: a surveyed canopy
# of radius R becomes a tree of size R / 5.
BROADLEAF_CANOPY = 5.0
# Height of the Norfolk Island pine at size 1, as the converter's ARAUCARIA_HEIGHT.
ARAUCARIA_HEIGHT = 21.0


class Tree:
    """A bmesh being built, with what the finishing pass needs per face: the centre and radius
    of the crown a leaf card belongs to (None for bark), in face order."""

    def __init__(self) -> None:
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UVMap")
        self.crowns: list = []

    def face(self, verts: list, uvs: list, slot: int, crown=None) -> None:
        f = self.bm.faces.new(verts)
        f.material_index = slot
        f.smooth = True
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv].uv = uv
        self.crowns.append(crown)


# --- parts ------------------------------------------------------------------------------------


def frames(points: list) -> list:
    """A rotation-minimising frame (tangent, normal, binormal) at each point of a polyline."""
    tangents = [(points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized() for i in range(len(points))]
    t0 = tangents[0]
    n0 = t0.cross(Vector((1, 0, 0)) if abs(t0.x) < 0.9 else Vector((0, 1, 0))).normalized()
    out = [(t0, n0, t0.cross(n0))]
    for t in tangents[1:]:
        n = out[-1][1]
        n = (n - t * n.dot(t)).normalized()
        out.append((t, n, t.cross(n)))
    return out


def tube(tree: Tree, points: list, radii: list, sides: int, slot: int, roughness: float = 0.0, seed: int = 0) -> None:
    """A tube along `points` with a radius per point, open at both ends (the base is buried, the
    tip hidden in foliage). `roughness` jitters ring vertices for gnarled olive bark."""
    rng = random.Random(seed)
    length = [0.0]
    for a, b in zip(points, points[1:]):
        length.append(length[-1] + (b - a).length)
    rings = [
        [
            tree.bm.verts.new(p + (n * math.cos(a) + bn * math.sin(a)) * r * (1 + roughness * (rng.random() - 0.5)))
            for a in (2 * math.pi * k / sides for k in range(sides))
        ]
        for p, r, (_, n, bn) in zip(points, radii, frames(points))
    ]
    for i in range(len(rings) - 1):
        for k in range(sides):
            k1 = (k + 1) % sides
            tree.face(
                [rings[i][k], rings[i][k1], rings[i + 1][k1], rings[i + 1][k]],
                [(k / sides, length[i] / 2), ((k + 1) / sides, length[i] / 2), ((k + 1) / sides, length[i + 1] / 2), (k / sides, length[i + 1] / 2)],
                slot,
            )


def card(tree: Tree, centre: Vector, normal: Vector, roll: float, size: float, crown: tuple) -> None:
    """One leaf card: a square facing `normal`, turned by `roll` about it."""
    n = normal.normalized()
    side = n.cross(Vector((0, 0, 1)) if abs(n.z) < 0.95 else Vector((1, 0, 0))).normalized()
    up = n.cross(side)
    u = side * math.cos(roll) + up * math.sin(roll)
    v = n.cross(u)
    h = size / 2
    corners = [centre - u * h - v * h, centre + u * h - v * h, centre + u * h + v * h, centre - u * h + v * h]
    tree.face([tree.bm.verts.new(c) for c in corners], [(0, 0), (1, 0), (1, 1), (0, 1)], SLOT["Leaves"], crown)


def cluster(tree: Tree, rng: random.Random, centre: Vector, radius: Vector, count: int, size: float, droop: float = 0.0, flat: float = 0.0) -> None:
    """Leaf cards scattered through an ellipsoid, denser towards its surface. `flat` tilts cards
    towards horizontal (layered pine needles), `droop` hangs them (tamarisk sprays)."""
    crown = (centre, max(radius))
    for _ in range(count):
        d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
        depth = rng.random() ** 0.35  # mostly near the surface
        p = centre + Vector((d.x * radius.x, d.y * radius.y, d.z * radius.z)) * depth
        outward = (p - centre).normalized() if (p - centre).length > 1e-3 else Vector((0, 0, 1))
        jitter = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))) * 0.6
        n = (outward + jitter).lerp(Vector((0, 0, 1)), flat).lerp(Vector((outward.x, outward.y, 0.0)), droop)
        card(tree, p, n if n.length > 1e-3 else Vector((0, 0, 1)), rng.uniform(0, 2 * math.pi), size * rng.uniform(0.75, 1.25), crown)


def limb(start: Vector, end: Vector, rng: random.Random, bend: float, steps: int = 5) -> list:
    """Points of a branch from `start` to `end`, sagging and wandering a little."""
    def at(k: int) -> Vector:
        t = k / steps
        wobble = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)) * bend * math.sin(math.pi * t)
        return start.lerp(end, t) + Vector((0, 0, bend * math.sin(math.pi * t))) + wobble

    return [at(k) for k in range(steps + 1)]


# --- species ----------------------------------------------------------------------------------


def pine(tree: Tree, rng: random.Random) -> None:
    """Aleppo pine: a tall, slightly crooked trunk forking into a few upswept limbs that carry a
    broad, flat, uneven umbrella of needle tufts."""
    r = TRUNK["Pine"]
    lean = Vector((rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 0))
    fork_z = rng.uniform(4.0, 4.8)
    trunk = [Vector((0, 0, -0.3))] + [Vector((0, 0, fork_z * t)) + lean * t * t + Vector((rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), 0)) for t in (0.2, 0.4, 0.6, 0.8, 1.0)]
    tube(tree, trunk, [r * 1.15, r, r * 0.9, r * 0.8, r * 0.72, r * 0.62], 8, SLOT["Bark"], 0.05, rng.randint(0, 9999))
    top = trunk[-1]
    limbs = rng.randint(4, 5)
    for i in range(limbs):
        a = 2 * math.pi * i / limbs + rng.uniform(-0.4, 0.4)
        reach = rng.uniform(1.0, 2.3)
        end = top + Vector((math.cos(a) * reach, math.sin(a) * reach, rng.uniform(1.2, 2.4)))
        pts = limb(top, end, rng, 0.25)
        tube(tree, pts, [r * 0.5 * (1 - 0.7 * k / (len(pts) - 1)) + 0.02 for k in range(len(pts))], 5, SLOT["Bark"])
        cluster(tree, rng, end + Vector((0, 0, 0.25)), Vector((rng.uniform(1.3, 1.8), rng.uniform(1.3, 1.8), rng.uniform(0.55, 0.75))), 26, 1.15, flat=0.55)
    cluster(tree, rng, top + Vector((0, 0, 2.4)), Vector((1.5, 1.5, 0.6)), 22, 1.15, flat=0.6)


def olive(tree: Tree, rng: random.Random) -> None:
    """Olive: a short, thick, twisted trunk splitting low into a few gnarled limbs, under a
    rounded, open crown of small silvery leaves."""
    r = TRUNK["Olive"]
    twist = rng.uniform(0, 2 * math.pi)
    trunk = [Vector((0, 0, -0.3))] + [Vector((0.12 * math.cos(twist + k), 0.12 * math.sin(twist + k), z)) for k, z in enumerate((0.35, 0.8, 1.2, 1.5), 1)]
    tube(tree, trunk, [r * 1.35, r * 1.2, r * 1.05, r, r * 0.95], 9, SLOT["Bark"], 0.35, rng.randint(0, 9999))
    top = trunk[-1]
    limbs = rng.randint(3, 4)
    for i in range(limbs):
        a = 2 * math.pi * i / limbs + rng.uniform(-0.5, 0.5)
        reach = rng.uniform(0.8, 1.4)
        end = top + Vector((math.cos(a) * reach, math.sin(a) * reach, rng.uniform(0.9, 1.5)))
        pts = limb(top, end, rng, 0.2, 4)
        tube(tree, pts, [r * 0.6 * (1 - 0.6 * k / (len(pts) - 1)) for k in range(len(pts))], 6, SLOT["Bark"], 0.25, rng.randint(0, 9999))
        cluster(tree, rng, end + Vector((0, 0, 0.3)), Vector((rng.uniform(1.0, 1.35), rng.uniform(1.0, 1.35), rng.uniform(0.7, 0.9))), 46, 1.0)
    cluster(tree, rng, top + Vector((0, 0, 1.5)), Vector((1.2, 1.2, 0.8)), 34, 1.0)


def tamarisk(tree: Tree, rng: random.Random) -> None:
    """Tamarisk: two or three leaning stems from the sand and a loose crown of feathery sprays
    that hang down at the edges, the lowest almost to the ground."""
    r = TRUNK["Tamarisk"]
    for s in range(rng.randint(2, 3)):
        a = rng.uniform(0, 2 * math.pi)
        base = Vector((math.cos(a), math.sin(a), 0)) * (0.0 if s == 0 else 0.12)
        end = base + Vector((math.cos(a) * rng.uniform(0.6, 1.2), math.sin(a) * rng.uniform(0.6, 1.2), rng.uniform(2.0, 2.6)))
        pts = [base - Vector((0, 0, 0.3))] + limb(base, end, rng, 0.2, 5)[1:]
        tube(tree, pts, [(r if s == 0 else r * 0.6) * (1 - 0.6 * k / (len(pts) - 1)) for k in range(len(pts))], 7, SLOT["Bark"], 0.2, rng.randint(0, 9999))
        cluster(tree, rng, end + Vector((0, 0, 0.2)), Vector((1.1, 1.1, 0.8)), 36, 1.05, droop=0.5)
    for i in range(6):
        a = 2 * math.pi * i / 6 + rng.uniform(-0.3, 0.3)
        reach = rng.uniform(1.3, 1.9)
        cluster(tree, rng, Vector((math.cos(a) * reach, math.sin(a) * reach, rng.uniform(1.2, 1.9))), Vector((0.75, 0.75, 0.85)), 16, 1.0, droop=0.8)


def palm(tree: Tree, rng: random.Random) -> None:
    """Date palm: a ringed, gently curving trunk with a swollen base, a knob of old frond bases,
    and a head of long arching fronds, a few dead ones hanging below."""
    r = TRUNK["Palm"]
    height = rng.uniform(6.4, 7.2)
    bend = Vector((rng.uniform(0.3, 0.8), rng.uniform(-0.2, 0.2), 0))
    steps = 28
    pts = [Vector((0, 0, -0.3))] + [Vector((0, 0, height * k / steps)) + bend * (k / steps) ** 2 for k in range(1, steps + 1)]
    radii = [r * 1.3] + [r * (1 + 0.35 * max(0.0, 1 - 4 * k / steps)) * (1 - 0.22 * k / steps) * (1 + 0.07 * (k % 2)) for k in range(1, steps + 1)]
    tube(tree, pts, radii, 10, SLOT["PalmBark"])
    top = pts[-1]
    tube(tree, [top - Vector((0, 0, 0.6)), top, top + Vector((0, 0, 0.5))], [r * 1.25, r * 1.5, r * 0.6], 10, SLOT["PalmBark"], 0.3, rng.randint(0, 9999))
    count = 26
    for i in range(count):
        a = i * 2.39996 + rng.uniform(-0.15, 0.15)  # golden-angle phyllotaxis
        tier = i / count  # 0: young, upright; 1: old, drooping
        frond(tree, rng, top + Vector((0, 0, 0.35 - 0.5 * tier)), a, rng.uniform(3.0, 3.8), 1.1 - 1.5 * tier, dead=False)
    for i in range(5):
        frond(tree, rng, top - Vector((0, 0, 0.45)), rng.uniform(0, 2 * math.pi), rng.uniform(2.0, 2.6), -2.4, dead=True)


def frond(tree: Tree, rng: random.Random, base: Vector, angle: float, length: float, rise: float, dead: bool) -> None:
    """A frond: a strip folded into a shallow V along its midrib, arching from `base`. u runs
    across the strip, v from the base (0) to the tip (1)."""
    along = Vector((math.cos(angle), math.sin(angle), 0))
    across = Vector((-math.sin(angle), math.cos(angle), 0))
    steps = 9
    centre = (base, length)

    def spine(k: int) -> Vector:
        s = k / steps * length
        return base + along * s * (0.95 if not dead else 0.35) + Vector((0, 0, s * rise * 0.6 - 0.55 * s * s / length * (0 if dead else 1)))

    rows = []
    for k in range(steps + 1):
        t = k / steps
        w = (0.55 * math.sin(math.pi * min(1.0, t * 1.1)) + 0.05) * (0.5 if dead else 1)
        mid = spine(k)
        fold = Vector((0, 0, -0.12 * w / 0.6))
        rows.append([tree.bm.verts.new(mid + across * w + fold), tree.bm.verts.new(mid), tree.bm.verts.new(mid - across * w + fold)])
    slot = SLOT["Frond"]
    for k in range(steps):
        v0, v1 = k / steps, (k + 1) / steps
        a, b = rows[k], rows[k + 1]
        tree.face([a[0], a[1], b[1], b[0]], [(0, v0), (0.5, v0), (0.5, v1), (0, v1)], slot, ("dead", centre) if dead else centre)
        tree.face([a[1], a[2], b[2], b[1]], [(0.5, v0), (1, v0), (1, v1), (0.5, v1)], slot, ("dead", centre) if dead else centre)


def broadleaf(tree: Tree, rng: random.Random) -> None:
    """A big broadleaf shade tree (the kind that shades a café terrace or a courtyard; the species
    near the start is not known: ficus, plane or similar): a stout trunk forking at about head
    height into a few thick limbs that spread wide, under a broad, dense, domed crown about
    BROADLEAF_CANOPY in radius, low enough at the rim to walk under."""
    r = TRUNK["Broadleaf"]
    fork_z = rng.uniform(2.4, 2.9)
    lean = Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), 0))
    trunk = [Vector((0, 0, -0.3))] + [Vector((0, 0, fork_z * t)) + lean * t for t in (0.25, 0.5, 0.75, 1.0)]
    tube(tree, trunk, [r * 1.3, r * 1.1, r, r * 0.95, r * 0.9], 10, SLOT["Bark"], 0.12, rng.randint(0, 9999))
    top = trunk[-1]
    limbs = rng.randint(5, 6)
    for i in range(limbs):
        a = 2 * math.pi * i / limbs + rng.uniform(-0.35, 0.35)
        reach = rng.uniform(2.4, 3.4)
        end = top + Vector((math.cos(a) * reach, math.sin(a) * reach, rng.uniform(1.8, 2.8)))
        pts = limb(top, end, rng, 0.35, 5)
        tube(tree, pts, [r * 0.55 * (1 - 0.65 * k / (len(pts) - 1)) + 0.03 for k in range(len(pts))], 7, SLOT["Bark"], 0.1, rng.randint(0, 9999))
        rim = Vector((math.cos(a), math.sin(a), 0)) * rng.uniform(1.0, 1.6)
        cluster(tree, rng, end + rim + Vector((0, 0, 0.4)), Vector((rng.uniform(1.9, 2.4), rng.uniform(1.9, 2.4), rng.uniform(1.3, 1.6))), 60, 1.35)
    # The dome over the middle, so the crown reads as one mass from below and above.
    cluster(tree, rng, top + Vector((0, 0, 3.4)), Vector((3.0, 3.0, 1.7)), 70, 1.4)


def araucaria(tree: Tree, rng: random.Random) -> None:
    """Norfolk Island pine (Araucaria heterophylla), the landmark by the Little Green Rocket: a
    straight trunk ARAUCARIA_HEIGHT tall, bare to about 4 m, carrying tiers of five near-horizontal
    branches whose tips sweep up, shorter towards the top, so the crown is a stepped cone about
    9.5 m across at the bottom; the foliage lies in flat dark sprays along each branch."""
    r = 0.35
    height = ARAUCARIA_HEIGHT
    first = 4.0
    spine = [Vector((0, 0, -0.3))] + [Vector((rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03), height * k / 8)) for k in range(1, 9)]
    tube(tree, spine, [r * 1.15] + [r * (1 - 0.85 * k / 8) + 0.03 for k in range(1, 9)], 10, SLOT["Bark"], 0.04, rng.randint(0, 9999))
    whorls = 12
    for w in range(whorls):
        t = w / (whorls - 1)
        z = first + (height - 1.6 - first) * t + rng.uniform(-0.15, 0.15)
        reach = 4.75 * (1 - t) ** 0.95 + 0.45
        twist = rng.uniform(0, 2 * math.pi)
        for i in range(5):
            a = twist + 2 * math.pi * i / 5 + rng.uniform(-0.15, 0.15)
            d = Vector((math.cos(a), math.sin(a), 0))
            L = reach * rng.uniform(0.88, 1.05)
            pts = [Vector((0, 0, z)) + d * (L * f) + Vector((0, 0, sag)) for f, sag in ((0.0, 0.0), (0.35, -0.08 * L / 4), (0.7, -0.05 * L / 4), (1.0, 0.35 + 0.1 * L))]
            tube(tree, pts, [0.07 + 0.03 * (1 - t), 0.05, 0.035, 0.015], 4, SLOT["Bark"])
            crown = (Vector((0, 0, z)), max(L, 0.5))
            cards = max(3, int(L / 0.45))
            for k in range(cards):
                f = 0.2 + 0.8 * (k + 0.5) / cards
                p = pts[0].lerp(pts[-1], f) + Vector((0, 0, (0.35 + 0.1 * L) * f ** 3 - 0.06 * L / 4 * math.sin(math.pi * f)))
                # Sprays stand in a fan along the branch: some flat on it, most tilted up to
                # vertical across it, so a tier reads as a dark shelf from below and from the side.
                side = Vector((-d.y, d.x, 0))
                tilt = (0.15, 0.45, 1.1)[k % 3] * (1 if (k + i) % 2 else -1)
                n = (Vector((0, 0, 1)) + side * tilt + Vector((rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), 0))).normalized()
                card(tree, p, n, a + rng.uniform(-0.25, 0.25), (1.05 + 0.4 * (1 - t)) * rng.uniform(0.85, 1.1), crown)
    # the leader
    tip = Vector((0, 0, height - 1.6))
    for k in range(4):
        card(tree, tip + Vector((0, 0, 0.4 * k)), Vector((math.cos(k), math.sin(k), 0.3)), 0.0, 0.7 - 0.12 * k, (tip, 1.0))


SPECIES = {"Pine": pine, "Olive": olive, "Palm": palm, "Tamarisk": tamarisk, "Broadleaf": broadleaf, "Araucaria": araucaria}
# Seeds go by position in this list: new kinds go at the end, so the older trees keep their shapes.
SEED_ORDER = ["Olive", "Palm", "Pine", "Tamarisk", "Broadleaf", "Araucaria"]


# --- finishing --------------------------------------------------------------------------------


def finish(name: str, tree: Tree, mats: list) -> bpy.types.Object:
    """Mesh object with custom normals (foliage: away from its crown centre, mixed with the
    card's own facing) and a linear float vertex colour for self-shading."""
    me = bpy.data.meshes.new(name)
    tree.bm.to_mesh(me)
    tree.bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)

    zs = [v.co.z for v in me.vertices]
    z_top = max(zs)
    corner = me.corner_normals
    colours = [1.0] * (len(me.vertices) * 4)
    normals = []
    for poly, crown in zip(me.polygons, tree.crowns):
        dead = isinstance(crown, tuple) and isinstance(crown[0], str)
        crown = crown[1] if dead else crown
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            co = me.vertices[vi].co
            if crown is None:
                normals.append(corner[li].vector.copy())
                # Bark: darker low down and under the crown.
                shade = 0.55 + 0.45 * min(1.0, max(0.0, co.z / max(z_top * 0.6, 0.1)))
            else:
                centre, radius = crown
                out = co - centre
                d = min(1.0, out.length / max(radius, 0.1))
                normals.append((out.normalized() * 0.75 + poly.normal * 0.25).normalized() if out.length > 1e-3 else poly.normal.copy())
                shade = (0.38 + 0.62 * d ** 0.8) * (0.75 + 0.25 * min(1.0, max(0.0, co.z / z_top)))
                shade *= 0.55 if dead else 1.0
            colours[vi * 4 : vi * 4 + 3] = [shade] * 3
    me.normals_split_custom_set(normals)
    attr = me.color_attributes.new("shade", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", colours)
    me.color_attributes.active_color = attr
    return ob


def main() -> None:
    out = Path(sys.argv[sys.argv.index("--") + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = [bpy.data.materials.new(n) for n in MATERIALS]
    objects = []
    for s, kind in enumerate(SEED_ORDER):
        for v in range(VARIANTS_OF.get(kind, VARIANTS)):
            tree = Tree()
            SPECIES[kind](tree, random.Random(1000 * s + v))
            objects.append(finish(f"{kind}{v}", tree, mats))
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_vertex_color="ACTIVE",
        export_normals=True,
        export_texcoords=True,
        export_materials="EXPORT",
    )
    print(f"wrote {out}: {len(objects)} trees, {sum(len(o.data.polygons) for o in objects)} faces", flush=True)


if __name__ == "__main__":
    main()
