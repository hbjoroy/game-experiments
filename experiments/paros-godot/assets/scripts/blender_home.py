"""The inside of the home (first made for experiments/paros, docs/home.md there; copied and reworked).

  blender -b -P assets/scripts/blender_home.py

Reads assets/source/home-interior.json (rooms, openings, stairs, furniture, in the house's own frame)
and assets/source/home.json (where that frame lies in the world), and writes in the town's own mesh format, for
blender_light.py to light and dev/build_town.gd to turn into Godot meshes:
  assets/cache/town/home_inside.mesh   walls, floors and ceilings seen from inside, reveals, doors
                                       and windows, the stairs from the street door to the roof
                                       terrace, and the furniture
  assets/cache/town/home_cover.mesh    the bed clothes over the sleeping player

Every surface gets a place in a light map of the home's own. Vertex colours are plain paint; the
materials (Room*.tres, make_materials.py) say what a surface is made of.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import home_interior  # noqa: E402
from town import mesh as town_mesh  # noqa: E402

ASSETS = Path(__file__).resolve().parent.parent
MATERIALS = ["Wall", "Matte", "Satin", "Door", "Terrazzo", "FloorTile", "Cloth", "Metal", "Glass"]
SLOT = {name: i for i, name in enumerate(MATERIALS)}
GRID = 1.6  # longest side of a wall or floor cell
RISERS = 8
NAMES = {"home": "inside", "cover": "cover"}

WHITE = "#f3f1ea"
LINEN = "#efe8da"
DOOR_WHITE = "#e9e6dc"
RED_BROWN = "#4a2216"
CREAM = "#e8dfc4"
OAK = "#a9794a"
NAVY = "#33426a"
TEAL = "#2f8f8d"
BLUE = "#1f4fa0"
STEEL = "#b9bcbd"
BLACK = "#1b1b1d"
MARBLE = "#dcdad3"
TERRACOTTA = "#a8532e"
LEAF = "#4a6a30"
FLOORS = {
    "OrangeTerrazzo": ("Terrazzo", "#cf8a58"),
    "GreenTerrazzo": ("Terrazzo", "#a9b39f"),
    "RedTerrazzo": ("Terrazzo", "#ab5140"),
    "BlackTerrazzo": ("Terrazzo", "#5f5c59"),
    "TerracottaTile": ("FloorTile", "#b5694a"),
    "GreyTile": ("FloorTile", "#a9a8a2"),
    "Marble": ("Satin", "#cfccc3"),
}


def linear(hexa: str) -> tuple:
    c = [int(hexa[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in c)


class Sketch:
    """The mesh being built: every face gets a material and its corners a colour."""

    def __init__(self, frame: dict, floor: float):
        self.bm = bmesh.new()
        self.bm.verts.layers.float_color.new("paint")
        self.bm.verts.layers.float_vector.new("flat")
        self.paint, self.flat = self.bm.verts.layers.float_color["paint"], self.bm.verts.layers.float_vector["flat"]
        self.of_sheet = self.bm.faces.layers.int.new("sheet")
        self.sheets = 0
        self.o = Vector((*frame["origin"], floor))
        self.x, self.y = Vector((*frame["x"], 0)), Vector((*frame["y"], 0))

    def at(self, x: float, y: float, z: float) -> Vector:
        return self.o + self.x * x + self.y * y + Vector((0, 0, z))

    def way(self, dx: float, dy: float) -> Vector:
        return (self.x * dx + self.y * dy).normalized()

    def colour(self, verts, hexa: str) -> None:
        c = (*linear(hexa), 1.0)
        for v in verts:
            v[self.paint] = c

    def face(self, points: list, toward: Vector, material: str, hexa: str) -> None:
        """A flat face through world points, turned to face `toward`."""
        verts = [self.bm.verts.new(p) for p in points]
        f = self.bm.faces.new(verts)
        f.normal_update()
        if f.normal.dot(toward) < 0:
            f.normal_flip()
        f.material_index = SLOT[material]
        self.colour(verts, hexa)

    def panel(self, a: tuple, c: tuple, z0: float, z1: float, toward: tuple, holes: list, material="Wall", hexa=WHITE) -> None:
        """An upright wall face from a to c (house x, y), z0 to z1, with rectangular holes
        ((s0, s1), (z0, z1)) measured along it; cut into cells no longer than GRID."""
        length = math.dist(a, c)
        holes = [((max(0, h[0][0]), min(length, h[0][1])), (max(z0, h[1][0]), min(z1, h[1][1]))) for h in holes]
        along = lambda s: (a[0] + (c[0] - a[0]) * s / length, a[1] + (c[1] - a[1]) * s / length)
        ss = steps(0, length, [v for h in holes for v in h[0]])
        zs = steps(z0, z1, [v for h in holes for v in h[1]])
        self.cells(ss, zs, holes, lambda s, z: self.at(*along(s), z), self.way(*toward), material, hexa)

    def level(self, rect: list, z: float, up: bool, holes: list, material: str, hexa: str) -> None:
        """A floor (up) or ceiling over a rectangle, with rectangular holes."""
        x0, y0, x1, y1 = rect
        hs = [((h[0], h[2]), (h[1], h[3])) for h in holes]
        xs, ys = steps(x0, x1, [v for h in hs for v in h[0]]), steps(y0, y1, [v for h in hs for v in h[1]])
        self.cells(xs, ys, hs, lambda x, y: self.at(x, y, z), Vector((0, 0, 1 if up else -1)), material, hexa)

    def cells(self, us: list, vs: list, holes: list, point, toward: Vector, material: str, hexa: str) -> None:
        verts = {}

        def vert(i, j):
            if (i, j) not in verts:
                verts[i, j] = self.bm.verts.new(point(us[i], vs[j]))
            return verts[i, j]

        for i in range(len(us) - 1):
            for j in range(len(vs) - 1):
                u, v = (us[i] + us[i + 1]) / 2, (vs[j] + vs[j + 1]) / 2
                if any(h[0][0] < u < h[0][1] and h[1][0] < v < h[1][1] for h in holes):
                    continue
                f = self.bm.faces.new((vert(i, j), vert(i + 1, j), vert(i + 1, j + 1), vert(i, j + 1)))
                f.normal_update()
                if f.normal.dot(toward) < 0:
                    f.normal_flip()
                f.material_index = SLOT[material]
        self.colour(verts.values(), hexa)

    def place(self, x: float, y: float, z: float, front: tuple) -> Matrix:
        """A right-handed frame at a house point: local y towards `front`, z up."""
        fy = self.way(*front)
        fx = fy.cross(Vector((0, 0, 1)))
        m = Matrix((fx, fy, Vector((0, 0, 1)))).transposed().to_4x4()
        m.translation = self.at(x, y, z)
        return m

    def box(self, m: Matrix, lo: tuple, hi: tuple, hexa: str, material="Matte", round_=0.0, segments=2) -> None:
        size = [max(h - l, 1e-4) for l, h in zip(lo, hi)]
        mid = [(h + l) / 2 for l, h in zip(lo, hi)]
        made = bmesh.ops.create_cube(self.bm, size=1.0)
        verts = made["verts"]
        # sized before it is placed, so that a rounded edge is as wide on every side
        bmesh.ops.transform(self.bm, matrix=Matrix.Translation(mid) @ Matrix.Diagonal((*size, 1.0)), verts=verts)
        if round_ > 0:
            edges = list({e for v in verts for e in v.link_edges})
            verts = bmesh.ops.bevel(self.bm, geom=edges, offset=min(round_, min(size) * 0.49), segments=segments, affect="EDGES", profile=0.5)["verts"]
        self.finish(verts, m, material, hexa)

    def finish(self, verts, m: Matrix, material: str, hexa: str) -> None:
        verts = list(set(verts))
        bmesh.ops.transform(self.bm, matrix=m, verts=verts)
        for f in {f for v in verts for f in v.link_faces}:
            f.material_index = SLOT[material]
        self.colour(verts, hexa)

    def rod(self, m: Matrix, a: tuple, c: tuple, r: float, hexa: str, material="Metal", sides=10, r2=None) -> None:
        a, c = Vector(a), Vector(c)
        d = c - a
        turn = d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        made = bmesh.ops.create_cone(self.bm, cap_ends=True, segments=sides, radius1=r, radius2=r if r2 is None else r2, depth=d.length)
        self.finish(made["verts"], m @ Matrix.Translation((a + c) / 2) @ turn, material, hexa)

    def ball(self, m: Matrix, at: tuple, size: tuple, hexa: str, material="Matte", rough=0.0, seed=1) -> None:
        made = bmesh.ops.create_icosphere(self.bm, subdivisions=2, radius=1.0)
        rnd = random.Random(seed)
        for v in made["verts"]:
            v.co *= 1 + rough * (rnd.random() - 0.5)
        self.finish(made["verts"], m @ Matrix.Translation(at) @ Matrix.Diagonal((*size, 1.0)), material, hexa)

    def cushion(self, m: Matrix, size: tuple, hexa: str) -> None:
        """A stuffed square: local x by z, thick along y, pinched at the seams."""
        n = 14
        for side in (-1, 1):

            def f(s, t, side=side):
                u, v = 2 * s - 1, 2 * t - 1
                full = (max(0.0, 1 - u**4) * max(0.0, 1 - v**4)) ** 0.5
                pull = 1 - 0.06 * (1 - abs(u * v))
                return (u * size[0] * pull, side * size[1] * full, v * size[2] * pull)

            self.sheet(m, n, n, f, hexa, outward=(0, side, 0))

    def sheet(self, m: Matrix, nu: int, nv: int, f, hexa: str, material="Cloth", outward=None) -> None:
        """A soft surface: f(s, t) in 0..1 gives local points; its lit side faces `outward`."""
        verts = [[self.bm.verts.new(f(i / nu, j / nv)) for j in range(nv + 1)] for i in range(nu + 1)]
        # laid out flat for the light map: one piece, as long and wide as the cloth
        self.sheets += 1
        long = sum((verts[i + 1][nv // 2].co - verts[i][nv // 2].co).length for i in range(nu))
        wide = sum((verts[nu // 2][j + 1].co - verts[nu // 2][j].co).length for j in range(nv))
        for i, row in enumerate(verts):
            for j, v in enumerate(row):
                v[self.flat] = (i / nu * long + 10 * self.sheets, j / nv * wide, 0)
        for i in range(nu):
            for j in range(nv):
                quad = self.bm.faces.new((verts[i][j], verts[i + 1][j], verts[i + 1][j + 1], verts[i][j + 1]))
                quad.normal_update()
                if outward and quad.normal.dot(Vector(outward)) < 0:
                    quad.normal_flip()
                quad[self.of_sheet] = self.sheets
        self.finish([v for row in verts for v in row], m, material, hexa)

    def curtain(self, m: Matrix, x0: float, x1: float, z0: float, z1: float, folds: int, hexa: str) -> None:
        n = folds * 6

        def f(s, t):
            deep = 0.045 * (0.55 + 0.45 * (1 - t))
            return (x0 + (x1 - x0) * s, deep * math.sin(2 * math.pi * folds * s), z0 + (z1 - z0) * t)

        for side in (-1, 1):  # seen from the room and from the window
            self.sheet(m, n, 5, f, hexa, outward=(0, side, 0))


def steps(a: float, b: float, extra: list) -> list:
    """a..b cut at the extra values and then into pieces no longer than GRID."""
    marks = sorted({round(v, 4) for v in [a, b, *extra] if a - 1e-6 <= v <= b + 1e-6})
    out = [marks[0]]
    for p, q in zip(marks, marks[1:]):
        n = max(1, math.ceil((q - p) / GRID - 1e-6))
        out += [p + (q - p) * (k + 1) / n for k in range(n)]
    return out


# --- rooms ---------------------------------------------------------------------------------------


def holes_on(openings: list, a: tuple, c: tuple) -> list:
    """The openings through the wall whose face runs from a to c, along that face."""
    vertical = abs(a[0] - c[0]) < 1e-6
    k, s = (0, 1) if vertical else (1, 0)
    lo, hi = min(a[s], c[s]), max(a[s], c[s])
    out = []
    for o in openings:
        r = o["rect"]
        if r[k] - 0.02 <= a[k] <= r[k + 2] + 0.02 and r[s] < hi and r[s + 2] > lo:
            p, q = (r[s] - a[s], r[s + 2] - a[s]) if c[s] > a[s] else (a[s] - r[s + 2], a[s] - r[s])
            out.append(((p, q), tuple(o["z"])))
    return out


def shell(sk: Sketch, rect: list, z: tuple, openings: list, extra=None, floor=None, ceiling=True, sides="NSEW") -> None:
    """A room's four walls, floor and ceiling as seen from inside. Sides: S at y0 (the street), N at
    y1, W at x0, E at x1."""
    x0, y0, x1, y1 = rect
    extra = extra or {}
    for name, a, c, toward in (("S", (x0, y0), (x1, y0), (0, 1)), ("N", (x0, y1), (x1, y1), (0, -1)), ("W", (x0, y0), (x0, y1), (1, 0)), ("E", (x1, y0), (x1, y1), (-1, 0))):
        if name in sides:
            sk.panel(a, c, *z, toward, holes_on(openings, a, c) + extra.get(name, []))
            if floor and floor != "Marble":  # a low skirting
                holes = [h for h in holes_on(openings, a, c) if h[1][0] < z[0] + 0.05]
                spans = steps(0, math.dist(a, c), [v for h in holes for v in h[0]])
                m = sk.place(*a, z[0], toward)
                sign = 1 if m.to_3x3().col[0].dot(sk.way(c[0] - a[0], c[1] - a[1])) > 0 else -1
                for p, q in zip(spans, spans[1:]):
                    if not any(h[0][0] < (p + q) / 2 < h[0][1] for h in holes):
                        sk.box(m, (min(p * sign, q * sign), 0, 0), (max(p * sign, q * sign), 0.012, 0.08), FLOORS[floor][1], "Satin")
    if floor:
        material, hexa = FLOORS[floor]
        sk.level(rect, z[0], True, [], material, hexa)
    if ceiling:
        sk.level(rect, z[1], False, [], "Wall", WHITE)


def reveal(sk: Sketch, o: dict, hexa=WHITE, floor=None) -> None:
    """The inside of the hole through a wall: jambs, head and foot."""
    x0, y0, x1, y1 = o["rect"]
    z0, z1 = o["z"]
    P = sk.at
    if x1 - x0 > y1 - y0:
        jambs = [([P(x0, y0, z0), P(x0, y1, z0), P(x0, y1, z1), P(x0, y0, z1)], sk.way(1, 0)), ([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], sk.way(-1, 0))]
    else:
        jambs = [([P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)], sk.way(0, 1)), ([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)], sk.way(0, -1))]
    for points, toward in jambs:
        sk.face(points, toward, "Wall", hexa)
    corners = lambda z: [P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)]
    sk.face(corners(z1), Vector((0, 0, -1)), "Wall", hexa)
    material, colour = FLOORS[floor] if floor else ("Satin", MARBLE)
    sk.face(corners(z0), Vector((0, 0, 1)), material, colour)


def arch(sk: Sketch, o: dict) -> None:
    """The wall left over an opening's round head: between the curve and the square top."""
    before = set(sk.bm.verts)
    x0, y0, x1, y1 = o["rect"]
    wide = x1 - x0 > y1 - y0
    lo, hi = (x0, x1) if wide else (y0, y1)
    top, spring = o["z"][1], o["spring"]
    n = 28
    curve = []
    for i in range(n + 1):
        t = -math.cos(math.pi * i / n)
        curve.append(((lo + hi) / 2 + t * (hi - lo) / 2, min(spring + (top - spring) * math.sqrt(max(0.0, 1 - t * t)), top - 0.002)))
    faces = ((y0, (0, -1)), (y1, (0, 1))) if wide else ((x0, (-1, 0)), (x1, (1, 0)))
    P = (lambda s, d, z: sk.at(s, d, z)) if wide else (lambda s, d, z: sk.at(d, s, z))
    mid = Vector(P((lo + hi) / 2, (faces[0][0] + faces[1][0]) / 2, spring))
    for (sa, za), (sb, zb) in zip(curve, curve[1:]):
        for d, toward in faces:
            sk.face([P(sa, d, za), P(sb, d, zb), P(sb, d, top), P(sa, d, top)], sk.way(*toward), "Wall", WHITE)
        d0, d1 = faces[0][0], faces[1][0]
        points = [P(sa, d0, za), P(sb, d0, zb), P(sb, d1, zb), P(sa, d1, za)]
        sk.face(points, mid - sum(points, Vector()) / 4, "Wall", WHITE)
    # one skin, so that the light runs smoothly along it instead of stave by stave
    bmesh.ops.remove_doubles(sk.bm, verts=[v for v in sk.bm.verts if v not in before], dist=0.0005)


def wall_frame(sk: Sketch, o: dict, outward: tuple) -> tuple:
    """A frame in the middle of an opening's foot, local y outward; and its width."""
    x0, y0, x1, y1 = o["rect"]
    return sk.place((x0 + x1) / 2, (y0 + y1) / 2, 0.0, outward), max(x1 - x0, y1 - y0)


def casing(sk: Sketch, m: Matrix, w: float, z0: float, z1: float, y: float, hexa: str, foot=False) -> None:
    c, t = 0.07, 0.02
    sk.box(m, (-w / 2 - c, y - t / 2, z0), (-w / 2, y + t / 2, z1 + c), hexa, "Satin")
    sk.box(m, (w / 2, y - t / 2, z0), (w / 2 + c, y + t / 2, z1 + c), hexa, "Satin")
    sk.box(m, (-w / 2, y - t / 2, z1), (w / 2, y + t / 2, z1 + c), hexa, "Satin")
    if foot:
        sk.box(m, (-w / 2 - c, y - t / 2, z0 - c), (w / 2 + c, y + t / 2, z0), hexa, "Satin")


def door(sk: Sketch, o: dict) -> None:
    x0, y0, x1, y1 = o["rect"]
    outward = (1, 0) if x1 - x0 < y1 - y0 else (0, 1)
    thick = min(x1 - x0, y1 - y0)
    m, w = wall_frame(sk, o, outward)
    z0, z1 = o["z"]
    leaf = o["leaf"]
    hexa = RED_BROWN if leaf.get("wood") else DOOR_WHITE
    for side in (-1, 1):
        casing(sk, m, w, z0, z1, side * (thick / 2 + 0.008), hexa)
    (hx, hy), d = leaf["hinge"], leaf["dir"]
    # the leaf's frame: local x along it from the hinge
    ux = sk.way(*d)
    uy = Vector((0, 0, 1)).cross(ux)
    f = Matrix((ux, uy, Vector((0, 0, 1)))).transposed().to_4x4()
    f.translation = sk.at(hx, hy, z0)
    h, lw = z1 - z0 - 0.02, w - 0.02
    sk.box(f, (0, -0.02, 0.01), (lw, 0.02, h), hexa, "Door", 0.004, 1)
    for side in (-1, 1):
        for a, b in ((0.16, 0.92), (1.06, h - 0.14)):
            sk.box(f, (0.12, side * 0.022 - 0.006, a), (lw - 0.12, side * 0.022 + 0.006, b), hexa, "Satin", 0.005, 1)
        sk.rod(f, (lw - 0.07, side * 0.02, 1.02), (lw - 0.07, side * 0.06, 1.02), 0.009, STEEL)
        sk.rod(f, (lw - 0.07, side * 0.06, 1.02), (lw - 0.18, side * 0.06, 1.02), 0.009, STEEL)


def louvre(sk: Sketch, m: Matrix, w: float, h: float, hexa: str) -> None:
    """A shutter leaf: local x 0..w, z 0..h."""
    e = 0.055
    for lo, hi in (((0, 0), (e, h)), ((w - e, 0), (w, h)), ((e, 0), (w - e, e)), ((e, h - e), (w - e, h)), ((e, h / 2 - e / 2), (w - e, h / 2 + e / 2))):
        sk.box(m, (lo[0], -0.018, lo[1]), (hi[0], 0.018, hi[1]), hexa, "Satin")
    n = int((h - 0.12) / 0.075)
    for k in range(n):
        z = 0.08 + k * (h - 0.14) / n
        slat = m @ Matrix.Translation((w / 2, 0, z)) @ Matrix.Rotation(math.radians(35), 4, "X")
        sk.box(slat, (-w / 2 + e, -0.03, -0.004), (w / 2 - e, 0.03, 0.004), hexa, "Satin")


def sash(sk: Sketch, m: Matrix, x0: float, x1: float, z0: float, z1: float, panel_to=None) -> None:
    """A white window or door leaf in its frame's plane: stiles, rails, glass (and a solid panel up
    to `panel_to`)."""
    e = 0.06
    for lo, hi in (((x0, z0), (x0 + e, z1)), ((x1 - e, z0), (x1, z1)), ((x0 + e, z0), (x1 - e, z0 + e)), ((x0 + e, z1 - e), (x1 - e, z1))):
        sk.box(m, (lo[0], -0.025, lo[1]), (hi[0], 0.025, hi[1]), WHITE, "Satin")
    glass_from = z0 + e
    if panel_to is not None:
        sk.box(m, (x0 + e, -0.012, z0 + e), (x1 - e, 0.012, panel_to), WHITE, "Satin")
        sk.box(m, (x0 + e, -0.025, panel_to), (x1 - e, 0.025, panel_to + e), WHITE, "Satin")
        glass_from = panel_to + e
    sk.box(m, (x0 + e, -0.003, glass_from), (x1 - e, 0.003, z1 - e), "#ffffff", "Glass")


def window(sk: Sketch, o: dict, outward: tuple, shutters: bool) -> None:
    m, w = wall_frame(sk, o, outward)
    z0, z1 = o["z"]
    reveal(sk, o)
    inner = m @ Matrix.Translation((0, -0.02, 0))
    sk.box(inner, (-w / 2, -0.03, z0), (w / 2, 0.03, z0 + 0.03), WHITE, "Satin")
    for a, b in ((-w / 2, 0.0), (0.0, w / 2)):
        sash(sk, inner, a, b, z0 + 0.03, z1)
    casing(sk, m, w, z0, z1, -0.108, WHITE, foot=True)
    sk.box(m, (-w / 2 - 0.06, 0.02, z0 - 0.035), (w / 2 + 0.06, 0.17, z0), MARBLE, "Satin")
    if shutters:
        for x in (-w / 2 - w / 2 - 0.02, w / 2 + 0.02):
            louvre(sk, m @ Matrix.Translation((x, 0.13, z0)), w / 2, z1 - z0, BLUE)


def balcony_door(sk: Sketch, o: dict) -> None:
    """French doors standing open into the bedroom, blue shutters folded back outside, turquoise
    curtains inside."""
    reveal(sk, o)
    x0, y0, x1, y1 = o["rect"]
    z0, z1 = o["z"]
    m, w = wall_frame(sk, o, (0, -1))
    casing(sk, m, w, z0, z1, -0.108, WHITE)
    lw = w / 2 - 0.02
    for hx, dx in ((x0 + 0.02, -0.97), (x1 - 0.02, 0.97)):
        ux = sk.way(dx, 0.26)
        uy = Vector((0, 0, 1)).cross(ux)
        f = Matrix((ux, uy, Vector((0, 0, 1)))).transposed().to_4x4()
        f.translation = sk.at(hx, y1 + 0.03, z0 + 0.02)
        sash(sk, f, 0, lw, 0, z1 - 0.05, 0.7)
    outside = lambda x: sk.place(x, y0, z0 + 0.03, (0, -1)) @ Matrix.Translation((0, 0.035, 0))
    # in this frame local x runs towards -x of the house or +x; the leaves lie beside the opening
    f = outside((x0 + x1) / 2)
    louvre(sk, f @ Matrix.Translation((w / 2 + 0.03, 0, 0)) if (f.to_3x3().col[0]).dot(sk.x) < 0 else f @ Matrix.Translation((-w - 0.03, 0, 0)), w / 2, z1 - 0.05, BLUE)
    curtains = sk.place((x0 + x1) / 2, y1 + 0.27, 0, (0, 1))
    side = 1 if curtains.to_3x3().col[0].dot(sk.x) > 0 else -1
    for a, b in ((-1.22, -0.84), (0.86, 1.24)):
        lo, hi = sorted((a * side, b * side))
        sk.curtain(curtains, lo, hi, 0.03, 2.42, 4, TEAL)
    sk.rod(curtains, (-1.35, 0, 2.44), (1.35, 0, 2.44), 0.012, STEEL)


# --- stairs --------------------------------------------------------------------------------------


def flight(sk: Sketch, f: dict) -> None:
    """Marble treads on a white soffit, from landing to landing."""
    (ya, za), (yb, zb) = f["from"], f["to"]
    x0, x1 = f["x"]
    rise, tread = (zb - za) / RISERS, (yb - ya) / (RISERS - 1)
    s = 1 if tread > 0 else -1
    for k in range(RISERS):
        y, z = ya + tread * k, za + rise * k
        a, b = sk.at(x0, y, z), sk.at(x1, y, z)
        up = Vector((0, 0, rise))
        sk.face([a, b, b + up, a + up], sk.way(0, -s), "Wall", WHITE)
        if k < RISERS - 1:
            y0, y1 = sorted((y - s * 0.02, y + tread))
            m = sk.place((x0 + x1) / 2, (y0 + y1) / 2, z + rise, (0, 1))
            w, d = (x1 - x0) / 2, (y1 - y0) / 2
            sk.box(m, (-w, -d, -0.03), (w, d, 0.0), FLOORS["Marble"][1], "Satin")
    under = 0.16
    low = [(ya, za - under), (yb, zb - under)]
    for (y, z), (y2, z2) in zip(low, low[1:]):
        sk.face([sk.at(x0, y, z), sk.at(x1, y, z), sk.at(x1, y2, z2), sk.at(x0, y2, z2)], Vector((0, 0, -1)), "Wall", WHITE)
    for x, toward in ((x0, (-1, 0)), (x1, (1, 0))):
        for k in range(RISERS - 1):
            y, y2 = ya + tread * k, ya + tread * (k + 1)
            t = lambda q: za + (zb - za) * (q - ya) / (yb - ya) - under
            top = za + rise * (k + 1) - 0.03
            sk.face([sk.at(x, y, t(y)), sk.at(x, y2, t(y2)), sk.at(x, y2, top), sk.at(x, y, top)], sk.way(*toward), "Wall", WHITE)


def handrail(sk: Sketch, f: dict, x: float) -> None:
    (ya, za), (yb, zb) = f["from"], f["to"]
    rise, tread = (zb - za) / RISERS, (yb - ya) / (RISERS - 1)
    m = sk.place(x, 0, 0, (0, 1))
    for k in range(RISERS - 1):
        y, z = ya + tread * (k + 0.5), za + rise * (k + 1)
        sk.rod(m, (0, y, z - 0.02), (0, y, z + 0.86), 0.009, BLACK, sides=6)
    slope = lambda y: za + rise + (zb - za - rise) * (y - ya) / (yb - ya) + 0.84
    sk.rod(m, (0, ya, slope(ya)), (0, yb, slope(yb)), 0.022, RED_BROWN, "Satin")


def stairwell(sk: Sketch, src: dict) -> None:
    ops = src["openings"]
    x0, x1, y0, y1, yb = 5.75, 7.9, 5.0, 6.2, 8.97
    # the hall inside the street door; its end wall is open to the first flight
    shell(sk, [5.6, 1.65, 6.95, y1], (-2.74, -0.25), ops, {"N": [((0.15, 1.15), (-9, 9))]}, "Marble")
    # the porch before it, open to the street, and the steps up to the door
    shell(sk, [5.6, 0.0, 6.95, 1.5], (-3.35, -0.55), [], sides="WE")
    porch = sk.place(6.275, 0, 0, (0, 1))
    for y, top in ((-0.01, -3.232), (0.15, -3.08), (0.575, -2.91), (1.0, -2.74)):
        sk.box(porch, (-0.675, y + 0.012, -3.35), (0.675, 1.56, top - 0.03), "#d8d4c8", "Wall")
        sk.box(porch, (-0.675, y, top - 0.03), (0.675, 1.56, top), FLOORS["Marble"][1], "Satin", 0.004, 1)
    # the front of the door's wall, seen from the entrance
    sk.panel((5.45, 1.5), (7.03, 1.5), -3.25, -0.5, (0, -1), holes_on(ops, (5.45, 1.5), (7.03, 1.5)))
    # the shaft: four storeys of wall, open to the hall and the landings
    shell(sk, [x0, y1, x1, yb], (-2.74, 5.65), [], {"S": [((0, 2.15), (0.0, 3.0)), ((0, 2.15), (3.25, 9)), ((0, 1.0), (-9, -0.25))]}, "Marble")
    # the landings
    shell(sk, [x0, y0, x1, y1], (0.0, 3.0), [o for o in ops if o["id"] != "stair-head-door"], None, "Marble", sides="SEW")
    shell(sk, [x0, y0, x1, y1], (3.25, 5.65), [o for o in ops if o["id"] == "stair-head-door"], None, "Marble", sides="SEW")
    for z, under in ((-1.37, None), (1.625, 0.225)):
        m = sk.place((x0 + x1) / 2, (7.95 + yb) / 2, z, (0, 1))
        sk.box(m, (-(x1 - x0) / 2, -0.53, -0.03), ((x1 - x0) / 2, 0.51, 0), FLOORS["Marble"][1], "Satin")
        if under:
            sk.box(m, (-(x1 - x0) / 2, -0.51, -under), ((x1 - x0) / 2, 0.51, -0.031), WHITE, "Wall")
    for f in src["stairs"]:
        flight(sk, f)
        handrail(sk, f, 6.8)
    # under the second flight: closed off from the first
    sk.face([sk.at(6.84, 6.2, -2.74), sk.at(6.84, 7.95, -2.74), sk.at(6.84, 7.95, -1.45), sk.at(6.84, 6.2, -0.1)], sk.way(-1, 0), "Wall", WHITE)
    # the rail over the open flight at the top
    m = sk.place(6.25, 6.15, 3.25, (0, 1))
    sk.box(m, (-0.5, -0.02, 0.9), (0.5, 0.02, 0.94), RED_BROWN, "Satin")
    for k in range(9):
        sk.rod(m, (-0.48 + k * 0.12, 0, 0), (-0.48 + k * 0.12, 0, 0.9), 0.009, BLACK, sides=6)
    # the neighbours' door, closed
    n = sk.place(7.2, y0, 0, (0, 1))
    casing(sk, n, 0.95, 0, 2.1, 0.012, RED_BROWN)
    sk.box(n, (-0.475, 0, 0), (0.475, 0.02, 2.1), RED_BROWN, "Satin")
    for a, b in ((0.18, 0.95), (1.1, 1.95)):
        sk.box(n, (-0.34, 0.02, a), (0.34, 0.03, b), RED_BROWN, "Satin", 0.005, 1)
    # the stair head from outside: a small white house on the terrace
    r = [5.65, 4.85, 8.0, 9.15]
    head = src["heights"]["stair_head"]
    door_wall = holes_on([o for o in ops if o["id"] == "stair-head-door"], (r[0], r[1]), (r[2], r[1]))
    sk.panel((r[0], r[1]), (r[2], r[1]), 3.2, head, (0, -1), door_wall)
    sk.panel((r[0], r[1]), (r[0], r[3]), 3.2, head, (-1, 0), [])
    sk.panel((r[2], r[1]), (r[2], r[3]), 3.2, head, (1, 0), [])
    sk.panel((r[0], r[3]), (r[2], r[3]), 3.2, head, (0, 1), [])
    sk.level(r, head, True, [], "Wall", "#e4e2da")


# --- furniture -----------------------------------------------------------------------------------


def lamp(sk: Sketch, x: float, y: float, z: float) -> None:
    """A paper-white shade hanging from the ceiling."""
    m = sk.place(x, y, z, (0, 1))
    sk.rod(m, (0, 0, -0.55), (0, 0, 0), 0.006, BLACK, sides=6)
    sk.rod(m, (0, 0, -0.75), (0, 0, -0.55), 0.17, "#f7efdc", "Cloth", 20, 0.1)


def pot(sk: Sketch, m: Matrix, x: float, y: float, z: float, s: float, seed: int) -> None:
    sk.rod(m, (x, y, z), (x, y, z + 0.16 * s), 0.07 * s, TERRACOTTA, "Matte", 14, 0.1 * s)
    rnd = random.Random(seed)
    for k in range(6):
        a = k * 1.05 + seed
        sk.ball(m, (x + 0.07 * s * math.cos(a), y + 0.07 * s * math.sin(a), z + (0.24 + 0.14 * rnd.random()) * s), (0.08 * s, 0.08 * s, 0.11 * s), LEAF, rough=0.35, seed=seed + k)


def picture(sk: Sketch, x: float, y: float, z: float, front: tuple, w: float, h: float, colours: tuple) -> None:
    m = sk.place(x, y, z, front)
    sk.box(m, (-w / 2, 0, -h / 2), (w / 2, 0.02, h / 2), OAK, "Satin")
    sk.box(m, (-w / 2 + 0.03, 0.02, -h / 2 + 0.03), (w / 2 - 0.03, 0.022, h / 2 - 0.03), "#f4efe2")
    # a sea, a sky and a white village: three bands
    lo = -h / 2 + 0.07
    band = (h - 0.14) / len(colours)
    for k, c in enumerate(colours):
        sk.box(m, (-w / 2 + 0.07, 0.022, lo + k * band), (w / 2 - 0.07, 0.024, lo + (k + 1) * band), c)


def bed(sk: Sketch, b: dict) -> None:
    """A white wooden double bed with its head at -x: headboard, mattress, a rumpled duvet turned
    back on the side you got out of, two pillows, a red throw over the foot."""
    x0, y0, x1, y1 = b["rect"]
    top = b["mattress"]
    m = sk.place((x0 + x1) / 2, (y0 + y1) / 2, 0, (1, 0))  # local y towards the foot
    w, d = (y1 - y0) / 2, (x1 - x0) / 2
    for y, h in ((-d, 1.06), (d - 0.06, 0.58)):
        for x in (-w, w - 0.07):
            sk.box(m, (x, y, 0), (x + 0.07, y + 0.06, h), WHITE, "Satin", 0.006, 1)
        for k in range(9):
            x = -w + 0.08 + k * (2 * w - 0.16) / 9
            sk.box(m, (x + 0.004, y + 0.018, 0.22), (x + (2 * w - 0.16) / 9 - 0.004, y + 0.042, h - 0.05), WHITE, "Satin")
        sk.box(m, (-w - 0.02, y - 0.012, h - 0.05), (w + 0.02, y + 0.072, h), WHITE, "Satin", 0.008, 1)
    for x in (-w + 0.01, w - 0.04):
        sk.box(m, (x, -d + 0.06, 0.18), (x + 0.03, d - 0.06, 0.38), WHITE, "Satin")
    sk.box(m, (-w + 0.05, -d + 0.07, 0.24), (w - 0.05, d - 0.07, top - 0.02), LINEN, "Cloth", 0.05, 4)
    for k, x in enumerate((-0.42, 0.42)):
        tilt = m @ Matrix.Translation((x, -d + 0.34, top + 0.07)) @ Matrix.Rotation(0.05 * (1 - 2 * k), 4, "Z") @ Matrix.Rotation(math.radians(9), 4, "X")
        sk.cushion(tilt @ Matrix.Rotation(math.pi / 2, 4, "X"), (0.34, 0.09, 0.23), "#f8f5ee")
    rnd = random.Random(4)
    bumps = [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(3, 7), rnd.uniform(0, 6)) for _ in range(6)]

    def duvet(s, t):
        x, y = (2 * s - 1) * (w + 0.03), -d + 0.62 + t * (2 * d - 0.72)
        fold = sum(math.sin(f * (a * x + c * y) + p) for a, c, f, p in bumps) * 0.007
        over = max(0.0, abs(x) - (w - 0.07)) / 0.1  # hangs over the sides
        thick = 0.055 * min(1.0, t * 14)
        return (x, y, top + thick + fold - min(1.0, over) ** 2 * 0.24)

    sk.sheet(m, 30, 24, duvet, LINEN, outward=(0, 0, 1))

    def throw(s, t):
        x, y = (2 * s - 1) * (w + 0.045), d - 0.62 + t * 0.44
        over = max(0.0, abs(x) - (w - 0.06)) / 0.1
        return (x, y, top + 0.075 + 0.006 * math.sin(9 * x + 5 * y) - min(1.0, over) ** 2 * 0.26)

    sk.sheet(m, 30, 6, throw, "#a5362c", outward=(0, 0, 1))


def cover(sk: Sketch, b: dict) -> None:
    """The bed clothes with someone under them: drawn until the player gets up (render/home.ts), then
    laid flat onto the made bed under it."""
    x0, y0, x1, y1 = b["rect"]
    top = b["mattress"]
    m = sk.place((x0 + x1) / 2, (y0 + y1) / 2, 0, (1, 0))
    w, d = (y1 - y0) / 2, (x1 - x0) / 2
    across = (sk.at(b["lie"][0], b["lie"][1], 0) - sk.at((x0 + x1) / 2, (y0 + y1) / 2, 0)).dot(m.to_3x3().col[0])
    feet = b["lie"][0] - (x0 + x1) / 2
    # how high the body lifts them (above the mattress), from the feet up to the chest (of someone
    # nine tenths of life size, as the rules have people: movement::BODY)
    shape = [(-0.2, 0.12), (-0.07, 0.3), (0.11, 0.33), (0.29, 0.24), (0.81, 0.23), (1.08, 0.25), (1.26, 0.25)]

    def lift(back: float) -> float:
        for (a, ha), (c, hc) in zip(shape, shape[1:]):
            if a <= back <= c:
                k = (back - a) / (c - a)
                return ha + (hc - ha) * k * k * (3 - 2 * k)
        return shape[0][1] if back < shape[0][0] else shape[-1][1]

    y_top, y_foot = feet - 1.18, d - 0.1

    def f(s, t):
        x, y = (2 * s - 1) * (w + 0.055), y_top + t * (y_foot - y_top)
        side = max(0.0, abs(x - across) - 0.27) / 0.16
        body = max(0.0, lift(feet - y) - 0.075) * math.exp(-side * side)
        over = max(0.0, abs(x) - (w - 0.06)) / 0.1
        crease = 0.008 * math.sin(11 * x + 4 * y) + 0.006 * math.sin(7 * y - 9 * x)
        return (x, y, top + 0.085 + body + crease - min(1.0, over) ** 2 * 0.27)

    before = set(sk.bm.verts)
    sk.sheet(m, 44, 40, f, LINEN, outward=(0, 0, 1))
    red = [v for v in sk.bm.verts if v not in before and d - 0.63 < (m.inverted() @ v.co).y < d - 0.17]
    sk.colour(red, "#a5362c")


def put(sk: Sketch, f: dict) -> None:
    x0, y0, x1, y1 = f["rect"]
    fx, fy = {"-x": (-1, 0), "+x": (1, 0), "-y": (0, -1), "+y": (0, 1)}[f["faces"]]
    m = sk.place((x0 + x1) / 2, (y0 + y1) / 2, 0, (fx, fy))
    w, d = ((y1 - y0) / 2, (x1 - x0) / 2) if fx else ((x1 - x0) / 2, (y1 - y0) / 2)
    h = f["height"]
    b = lambda lo, hi, c, mat="Satin", r=0.0, s=1: sk.box(m, lo, hi, c, mat, r, s)

    def legs(c, r, z0, z1, inset=0.03):
        for sx in (-1, 1):
            for sy in (-1, 1):
                x, y = sx * (w - inset), sy * (d - inset)
                b((x - r, y - r, z0), (x + r, y + r, z1), c)

    match f["kind"]:
        case "Nightstand":
            legs(WHITE, 0.018, 0, h - 0.03)
            b((-w, -d, h - 0.03), (w, d, h), WHITE, r=0.005)
            b((-w + 0.02, -d + 0.02, 0.4), (w - 0.02, d - 0.01, h - 0.03), WHITE)
            b((-w + 0.03, -d + 0.03, 0.12), (w - 0.03, d - 0.03, 0.14), WHITE)
            sk.ball(m, (0, d, 0.52), (0.014, 0.014, 0.014), BLACK, "Metal")
            sk.rod(m, (0, -0.02, h), (0, -0.02, h + 0.2), 0.02, TERRACOTTA, "Satin", 12)
            sk.rod(m, (0, -0.02, h + 0.17), (0, -0.02, h + 0.36), 0.13, "#f7efdc", "Cloth", 18, 0.08)
        case "Wardrobe":
            b((-w, -d, 0), (w, d - 0.02, h), WHITE, r=0.004)
            for k in range(3):
                a = -w + k * 2 * w / 3
                b((a + 0.004, d - 0.02, 0.07), (a + 2 * w / 3 - 0.004, d, h - 0.03), WHITE, r=0.004)
                e = a + (2 * w / 3 - 0.05 if k % 2 == 0 else 0.05)
                b((e - 0.006, d, 1.0), (e + 0.006, d + 0.025, 1.16), STEEL, "Metal")
        case "Daybed":
            b((-w, -d, 0), (w, -d + 0.04, h), WHITE)
            for s in (-1, 1):
                b((s * w - 0.02, -d, 0), (s * w + 0.02, d, 0.62), WHITE, r=0.005)
            b((-w, d - 0.05, 0), (w, d, 0.3), WHITE)
            b((-w + 0.03, -d + 0.05, 0.2), (w - 0.03, d - 0.05, 0.46), LINEN, "Cloth", 0.05, 4)
            for x, c in (((-0.72, "#6c3b78"), (-0.25, "#b03a78"), (0.25, "#6c3b78"), (0.72, "#b03a78"))):
                p = m @ Matrix.Translation((x, -d + 0.2, 0.66)) @ Matrix.Rotation(-0.3, 4, "X")
                sk.cushion(p, (0.23, 0.08, 0.21), c)
        case "Desk":
            b((-w, -d, h - 0.03), (w, d, h), WHITE, r=0.004)
            legs(WHITE, 0.022, 0, h - 0.03, 0.05)
            b((-0.2, -0.08, h), (0.14, 0.14, h + 0.015), STEEL, "Metal")
            lid = m @ Matrix.Translation((-0.03, -0.08, h + 0.012)) @ Matrix.Rotation(0.3, 4, "X")
            sk.box(lid, (-0.17, -0.006, 0), (0.17, 0.0, 0.22), STEEL, "Metal")
            sk.box(lid, (-0.16, 0.0, 0.01), (0.16, 0.002, 0.21), BLACK, "Satin")
            sk.rod(m, (0.5, -0.1, h), (0.5, -0.1, h + 0.3), 0.012, "#a5362c", "Satin")
            sk.rod(m, (0.5, -0.1, h + 0.27), (0.42, 0.0, h + 0.36), 0.08, "#a5362c", "Satin", 14, 0.03)
        case "Stool":
            sk.rod(m, (0, 0, 0.05), (0, 0, 0.44), 0.02, STEEL)
            sk.rod(m, (0, 0, 0), (0, 0, 0.05), 0.19, BLACK, "Satin", 18, 0.05)
            sk.rod(m, (0, 0, 0.44), (0, 0, 0.5), 0.19, BLACK, "Cloth", 20)
        case "Sofa":
            b((-w + 0.02, -d, 0.07), (w - 0.02, d - 0.03, 0.26), NAVY, "Cloth", 0.03, 3)
            b((-w + 0.1, -d, 0.07), (w - 0.1, -d + 0.2, h - 0.04), NAVY, "Cloth", 0.05, 4)
            for s in (-1, 1):
                lo, hi = sorted((s * w, s * (w - 0.22)))
                b((lo, -d, 0.07), (hi, d, 0.58), NAVY, "Cloth", 0.05, 4)
                lo, hi = sorted((0.005 * s, s * (w - 0.23)))
                b((lo, -d + 0.2, 0.25), (hi, d - 0.01, 0.45), NAVY, "Cloth", 0.06, 4)
                back = m @ Matrix.Translation(((lo + hi) / 2, -d + 0.26, 0.44)) @ Matrix.Rotation(0.18, 4, "X")
                sk.box(back, (-(hi - lo) / 2, -0.09, 0), ((hi - lo) / 2, 0.09, 0.42), NAVY, "Cloth", 0.07, 4)
            sk.cushion(m @ Matrix.Translation((w - 0.42, -d + 0.42, 0.62)) @ Matrix.Rotation(0.3, 4, "X"), (0.21, 0.08, 0.21), "#d6a24a")
        case "CoffeeTable":
            top = 0.42
            b((-w - 0.35, -d - 0.3, 0.0), (w + 0.25, d + 0.3, 0.012), "#8d5a4a", "Cloth")
            b((-w, -d, top - 0.035), (w, d, top), WHITE, r=0.005)
            legs(WHITE, 0.03, 0, top - 0.03, 0.05)
            b((-w + 0.05, -d + 0.05, top - 0.12), (w - 0.05, d - 0.05, top - 0.03), WHITE)
            sk.rod(m, (0.1, 0, top), (0.1, 0, top + 0.05), 0.08, "#2b6f9e", "Satin", 18, 0.14)
            for k, (x, y, c) in enumerate(((0.06, 0.02, "#d9772b"), (0.14, 0.03, "#d9772b"), (0.1, -0.05, "#c23b2a"))):
                sk.ball(m, (x, y, top + 0.07), (0.037, 0.037, 0.035), c, "Satin")
            b((-0.38, -0.1, top), (-0.18, 0.18, top + 0.015), "#2f6d7a", "Matte")
        case "TvBench":
            b((-w, -d, 0), (w, d, 0.42), WHITE, r=0.004)
            for k in range(3):
                b((-w + 0.01 + k * 2 * w / 3, d, 0.03), (-w - 0.01 + (k + 1) * 2 * w / 3, d + 0.014, 0.39), WHITE, r=0.004)
            b((-0.5, -0.06, 0.48), (0.5, -0.03, 1.07), BLACK, r=0.004)
            b((-0.14, -0.13, 0.42), (0.14, 0.05, 0.435), BLACK)
            b((-0.03, -0.06, 0.43), (0.03, -0.04, 0.5), BLACK)
        case "Cabinet":
            b((-w, -d, 0), (w, d - 0.02, h), WHITE, r=0.004)
            for z0, z1 in ((0.06, 1.0), (1.01, h - 0.04)):
                b((-w + 0.005, d - 0.02, z0), (w - 0.005, d, z1), WHITE, r=0.004)
                b((w - 0.06, d, z1 - 0.25), (w - 0.048, d + 0.02, z1 - 0.12), STEEL, "Metal")
        case "DiningTable":
            b((-w, -d, h - 0.03), (w, d, h), WHITE, r=0.005)
            b((-w + 0.05, -d + 0.05, h - 0.11), (w - 0.05, d - 0.05, h - 0.03), WHITE)
            legs(WHITE, 0.03, 0, h - 0.03, 0.06)
            sk.rod(m, (0, 0, h), (0, 0, h + 0.05), 0.09, "#e9e3d2", "Satin", 18, 0.15)
            for k in range(5):
                a = k * 1.256
                sk.ball(m, (0.07 * math.cos(a), 0.07 * math.sin(a), h + 0.075), (0.037, 0.037, 0.036), ("#c23b2a", "#d9772b", "#9aa83a")[k % 3], "Satin")
        case "Chair":
            b((-w, -d, 0.43), (w, d, 0.455), WHITE, r=0.006)
            for s in (-1, 1):
                b((s * (w - 0.02) - 0.018, d - 0.05, 0), (s * (w - 0.02) + 0.018, d - 0.014, 0.43), WHITE)
                b((s * (w - 0.02) - 0.018, -d + 0.005, 0), (s * (w - 0.02) + 0.018, -d + 0.041, h), WHITE)
            for z in (0.6, 0.73, 0.86):
                b((-w + 0.03, -d + 0.012, z - 0.035), (w - 0.03, -d + 0.032, z + 0.035), WHITE)
        case "HallChest":
            b((-w, -d, 0.04), (w, d, h - 0.03), WHITE, r=0.004)
            b((-w - 0.02, -d, h - 0.03), (w + 0.02, d + 0.02, h), WHITE, r=0.006)
            for k in range(4):
                b((-w + 0.01, d, 0.06 + k * 0.215), (w - 0.01, d + 0.016, 0.265 + k * 0.215), WHITE, r=0.004)
                for s in (-0.18, 0.18):
                    sk.ball(m, (s, d + 0.024, 0.165 + k * 0.215), (0.013, 0.013, 0.013), STEEL, "Metal")
            pot(sk, m, 0.2, 0, h, 0.9, 11)
            sk.rod(m, (-0.18, 0, h), (-0.18, 0, h + 0.07), 0.1, "#b08a55", "Matte", 16, 0.15)
        case "CoatRack":
            b((-w, -d, 1.72), (w, -d + 0.025, 1.8), WHITE)
            for k, c in enumerate(("#6c3b78", "#3f6d9e", "#d8cba8")):
                x = -w + 0.17 + k * 0.28
                sk.rod(m, (x, -d + 0.02, 1.75), (x, d + 0.02, 1.77), 0.007, STEEL)
                hang = m @ Matrix.Translation((x, d + 0.02, 0))
                sk.sheet(hang, 14, 5, lambda s, t, k=k: ((s - 0.5) * (0.16 + 0.16 * (1 - t)), 0.04 + 0.04 * math.sin(6 * s + k) * (1 - 0.5 * t), 0.95 + 0.06 * k + t * (0.8 - 0.06 * k)), c)
        case "KitchenCounter":
            kitchen(sk, m, w, d, h)
        case "Fridge":
            b((-w, -d, 0.03), (w, d - 0.03, h), WHITE, r=0.012, s=2)
            for z0, z1 in ((0.05, 1.18), (1.195, h - 0.01)):
                b((-w, d - 0.03, z0), (w, d + 0.01, z1), WHITE, r=0.012, s=2)
            b((w - 0.07, d + 0.01, 0.72), (w - 0.05, d + 0.035, 1.12), STEEL, "Metal")
            b((w - 0.07, d + 0.01, 1.25), (w - 0.05, d + 0.035, 1.55), STEEL, "Metal")
            for x, z, c in ((-0.05, 1.62, "#c23b2a"), (0.05, 1.55, BLUE), (-0.12, 1.5, "#d9772b")):
                b((x, d + 0.01, z), (x + 0.05, d + 0.015, z + 0.04), c)
        case "Vanity":
            b((-w, -d, 0.44), (w, d - 0.03, h - 0.08), OAK, r=0.004)
            b((-w - 0.01, -d, h - 0.08), (w + 0.01, d, h), "#f5f5f2", r=0.015, s=3)
            b((-w + 0.12, -0.1, h - 0.001), (w - 0.12, d - 0.05, h + 0.002), "#d5d8d8")
            sk.rod(m, (0, -d + 0.06, h), (0, -d + 0.06, h + 0.17), 0.013, STEEL)
            sk.rod(m, (0, -d + 0.06, h + 0.155), (0, -d + 0.19, h + 0.14), 0.01, STEEL)
            b((-0.32, -d - 0.005, 1.05), (0.32, -d + 0.02, 1.75), OAK)
            b((-0.29, -d + 0.02, 1.08), (0.29, -d + 0.024, 1.72), "#c6d2d4", "Metal")
        case "WashingMachine":
            b((-w, -d, 0.01), (w, d, h), "#f5f5f2", r=0.01, s=2)
            sk.rod(m, (0, d, 0.42), (0, d + 0.02, 0.42), 0.17, STEEL, sides=24)
            sk.rod(m, (0, d + 0.01, 0.42), (0, d + 0.026, 0.42), 0.135, BLACK, "Satin", 24)
            b((-w + 0.01, d, 0.71), (w - 0.01, d + 0.006, h - 0.02), "#dfe1e0")
            for k, c in enumerate(("#e6e0cf", "#f8f5ee", TEAL)):
                b((-0.16, -0.12, h + k * 0.06), (0.16, 0.12, h + 0.055 + k * 0.06), c, "Cloth", 0.02, 3)
        case "Toilet":
            y = -d
            b((-w, y, 0.4), (w, y + 0.18, h), "#f7f7f4", r=0.02, s=3)
            sk.rod(m, (0, 0.08, 0), (0, 0.08, 0.38), 0.11, "#f7f7f4", "Satin", 18, 0.17)
            sk.ball(m, (0, 0.08, 0.36), (0.19, 0.25, 0.08), "#f7f7f4", "Satin")
            sk.ball(m, (0, 0.08, 0.41), (0.19, 0.25, 0.03), "#fdfdfb", "Satin")
        case "Shower":
            shower(sk, f["rect"])
        case other:
            raise SystemExit(f"no model for {other}")


def kitchen(sk: Sketch, m: Matrix, w: float, d: float, h: float) -> None:
    """Oak-look cupboards under a dark worktop: sink, cooker with its hood, wall cupboards, tiles.
    Local x runs along the wall; the sign does not matter to anyone but the cook."""
    b = lambda lo, hi, c, mat="Satin", r=0.0: sk.box(m, lo, hi, c, mat, r, 1)
    b((-w, -d, 0.0), (w, d - 0.07, 0.1), BLACK)
    b((-w, -d, 0.1), (w, d - 0.03, h - 0.045), WHITE)
    b((-w, -d, h - 0.04), (w, d + 0.01, h), "#2c2b2c", r=0.004)
    n = 5
    each = 2 * w / n
    cooker = 1
    for k in range(n):
        a = -w + k * each
        if k == cooker:
            b((a + 0.004, d - 0.03, 0.03), (a + each - 0.004, d + 0.005, h), "#f1f1ee")
            b((a + 0.05, d + 0.005, 0.22), (a + each - 0.05, d + 0.012, 0.66), BLACK)
            b((a + 0.06, d + 0.03, 0.71), (a + each - 0.06, d + 0.045, 0.725), STEEL, "Metal")
            b((a + 0.02, -d + 0.05, h), (a + each - 0.02, d - 0.03, h + 0.006), BLACK)
            for x, y, r in ((0.17, -0.12, 0.075), (0.42, -0.12, 0.09), (0.17, 0.12, 0.09), (0.42, 0.12, 0.075)):
                sk.rod(m, (a + x, y, h + 0.006), (a + x, y, h + 0.008), r, "#3a3a3d", "Satin", 20)
            b((a, -d, 1.62), (a + each, -d + 0.42, 1.75), "#f1f1ee", r=0.006)
            pan = (a + 0.17, 0.12)
            sk.rod(m, (*pan, h + 0.008), (*pan, h + 0.13), 0.1, "#b04a2e", "Satin", 20)
            sk.rod(m, (*pan, h + 0.13), (*pan, h + 0.15), 0.1, "#b04a2e", "Satin", 20, 0.02)
        else:
            b((a + 0.004, d - 0.03, 0.105), (a + each - 0.004, d - 0.01, h - 0.05), OAK, r=0.003)
            b((a + 0.05, d - 0.01, 0.62), (a + 0.062, d + 0.015, 0.8), STEEL, "Metal")
        z = 1.76 if k == cooker else 1.45
        b((a + 0.002, -d, z), (a + each - 0.002, -d + 0.29, 2.3), WHITE)
        b((a + 0.004, -d + 0.29, z), (a + each - 0.004, -d + 0.31, 2.3), OAK, r=0.003)
        b((a + each / 2 - 0.02, -d + 0.31, z + 0.03), (a + each / 2 + 0.02, -d + 0.325, z + 0.042), STEEL, "Metal")
    # the sink with its tap, a board, a kettle, oranges
    b((0.12, -d + 0.1, h - 0.001), (0.95, d - 0.1, h + 0.006), STEEL, "Metal")
    b((0.17, -d + 0.14, h + 0.006), (0.52, d - 0.14, h + 0.007), "#5e6365", "Metal")
    sk.rod(m, (0.34, -d + 0.09, h), (0.34, -d + 0.09, h + 0.28), 0.011, STEEL)
    sk.rod(m, (0.34, -d + 0.09, h + 0.28), (0.34, -d + 0.26, h + 0.25), 0.011, STEEL)
    sk.box(m @ Matrix.Translation((1.2, -d + 0.05, h)) @ Matrix.Rotation(0.15, 4, "X"), (-0.13, 0, 0), (0.13, 0.018, 0.34), "#c49a63", "Matte", 0.008, 1)
    sk.rod(m, (-0.2, -0.05, h), (-0.2, -0.05, h + 0.2), 0.08, "#8b1f1c", "Satin", 18, 0.055)
    # tiles behind the worktop
    b((-w, -d, h), (w, -d + 0.008, 1.45), "#aeb0ab", "FloorTile")


def shower(sk: Sketch, rect: list) -> None:
    """A quarter-round tray in the corner by the door, a glass screen, a rail and a shower head."""
    x0, y0, x1, y1 = rect
    r = min(x1 - x0, y1 - y0)
    # the corner is at (x1, y0): the arc bulges towards -x, +y
    arc = lambda rad: [(x1 - rad * math.cos(a), y0 + rad * math.sin(a)) for a in (math.pi / 2 * k / 16 for k in range(17))]
    rim = arc(r)
    centre = sk.at(x1, y0, 0.13)
    for (ax, ay), (bx, by) in zip(rim, rim[1:]):
        out = sk.way((ax + bx) / 2 - x1, (ay + by) / 2 - y0)
        sk.face([centre, sk.at(ax, ay, 0.13), sk.at(bx, by, 0.13)], Vector((0, 0, 1)), "Satin", "#f7f7f4")
        sk.face([sk.at(ax, ay, 0), sk.at(bx, by, 0), sk.at(bx, by, 0.13), sk.at(ax, ay, 0.13)], out, "Satin", "#f7f7f4")
    glass = arc(r - 0.03)
    for (ax, ay), (bx, by) in list(zip(glass, glass[1:]))[6:]:
        out = sk.way((ax + bx) / 2 - x1, (ay + by) / 2 - y0)
        sk.face([sk.at(ax, ay, 0.13), sk.at(bx, by, 0.13), sk.at(bx, by, 1.93), sk.at(ax, ay, 1.93)], out, "Glass", "#ffffff")
    m = sk.place(x1 - 0.04, y0 + 0.3, 0, (-1, 0))
    o = sk.at(0, 0, 0)
    here = Matrix.Translation(o)
    p = lambda x, y, z: tuple(sk.at(x, y, z) - o)
    for (ax, ay), (bx, by) in zip(glass, glass[1:]):
        sk.rod(here, p(ax, ay, 1.94), p(bx, by, 1.94), 0.014, WHITE, "Satin", 6)
    for k in (0, 6, 16):
        sk.rod(here, p(*glass[k], 0.13), p(*glass[k], 1.94), 0.012, WHITE, "Satin", 6)
    sk.rod(m, (0, 0, 0.95), (0, 0, 1.9), 0.01, STEEL)
    sk.rod(m, (0, 0, 1.9), (0, 0.16, 1.88), 0.009, STEEL)
    sk.rod(m, (0, 0.16, 1.83), (0, 0.16, 1.87), 0.06, STEEL, sides=16)


# --- the whole -----------------------------------------------------------------------------------


def build(sk: Sketch, src: dict) -> None:
    ops = {o["id"]: o for o in src["openings"]}
    for r in src["rooms"]:
        if r["id"] != "Stairwell":
            shell(sk, r["rect"], tuple(r["z"]), list(ops.values()), None, r["floor"])
    stairwell(sk, src)
    for o in ops.values():
        if o["kind"] == "Door":
            reveal(sk, o, floor="Marble")
            door(sk, o)
        elif o["kind"] == "Archway":
            reveal(sk, o, floor="GreenTerrazzo" if o["z"][0] == 0 else None)
            if "spring" in o:
                arch(sk, o)
    window(sk, ops["living-window"], (0, -1), True)
    window(sk, ops["kitchen-window"], (0, -1), True)
    window(sk, ops["bathroom-window"], (-1, 0), False)
    window(sk, ops["second-bedroom-window"], (1, 0), False)
    balcony_door(sk, ops["balcony-door"])
    # the kitchen's own balcony door, closed: white glazed leaf before the shutters
    k = sk.place(1.95, 0.2, 0, (0, 1))
    casing(sk, k, 0.8, 0, 2.2, 0.01, WHITE)
    sash(sk, k @ Matrix.Translation((0, 0.03, 0)), -0.4, 0.4, 0.02, 2.2, 0.7)
    sk.box(k, (-0.4, 0.0, 0.02), (0.4, 0.004, 2.2), "#cfd8d8", "Satin")

    # the built-in cupboards between the bedrooms, cream panelled doors on both sides
    for x, front, y0, y1 in ((1.55, (-1, 0), 8.75, 9.4), (2.6, (1, 0), 8.0, 9.05)):
        n = 2
        for i in range(n):
            a, b = y0 + (y1 - y0) * i / n, y0 + (y1 - y0) * (i + 1) / n
            m = sk.place(x, (a + b) / 2, 0, front)
            hw = (b - a) / 2 - 0.004
            for z0, z1 in ((0.07, 2.25), (2.27, 2.95)):
                sk.box(m, (-hw, 0, z0), (hw, 0.022, z1), CREAM, "Satin", 0.004, 1)
                sk.box(m, (-hw + 0.07, 0.022, z0 + 0.09), (hw - 0.07, 0.028, z1 - 0.09), CREAM, "Satin", 0.005, 1)
            sk.ball(m, ((hw - 0.04) * (1 if i else -1), 0.04, 1.1), (0.014, 0.014, 0.014), STEEL, "Metal")

    bed(sk, src["bed"])
    for f in src["furniture"]:
        put(sk, f)

    # the half wall's marble top, with plants on it
    t = sk.place(2.45, 2.05, 1.1, (1, 0))
    sk.box(t, (-1.72, -0.11, 0), (1.72, 0.11, 0.035), MARBLE, "Satin", 0.006, 1)
    pot(sk, t, 1.35, 0, 0.035, 1.3, 3)
    pot(sk, t, -1.3, 0, 0.035, 0.9, 7)

    for x, y in ((-0.3, 8.2), (4.1, 8.2), (4.1, 2.2), (4.1, 5.4), (1.3, 2.0), (2.07, 5.8)):
        lamp(sk, x, y, 3.0)
    sea = ("#2f6f9f", "#5b9bc4", "#bcd6e2")
    picture(sk, -2.24, 8.1, 1.75, (1, 0), 0.9, 0.6, ("#2f6f9f", "#5b9bc4", "#e9d9b8"))
    picture(sk, 5.66, 7.75, 1.6, (-1, 0), 0.6, 0.45, sea)
    picture(sk, 5.65, 4.75, 1.6, (-1, 0), 0.4, 0.55, ("#c98a4b", "#e8d6b2", "#8fb3c4"))
    # sheer curtains at the living-room window
    c = sk.place(4.35, 0.3, 0, (0, 1))
    for a, b in ((-0.95, -0.6), (0.6, 0.95)):
        sk.curtain(c, a, b, 0.95, 2.42, 4, "#f3efe4")
    sk.rod(c, (-1.05, 0, 2.44), (1.05, 0, 2.44), 0.012, WHITE, "Satin")


def unfold(objects: list) -> None:
    """Give every face its own place in one light map (the uv layer `light`), all at one scale."""
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in objects:
        ob.data.uv_layers.new(name="light")
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(50), margin_method="ADD", island_margin=0.0012, correct_aspect=False, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    for ob in objects:  # cloth in one piece each: a seam in soft light shows
        me = ob.data
        sheet, flat, light = me.attributes["sheet"].data, me.attributes["flat"].data, me.uv_layers["light"].data
        for face in me.polygons:
            if sheet[face.index].value:
                for k in face.loop_indices:
                    light[k].uv = flat[me.loops[k].vertex_index].vector[:2]
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, margin_method="ADD", margin=0.0012)
    bpy.ops.object.mode_set(mode="OBJECT")


def exported(ob: bpy.types.Object, path: Path) -> int:
    """Write the triangles as the town's meshes are: in Godot's frame, clockwise from the front."""
    me = ob.data
    me.calc_loop_triangles()
    loops = np.empty(len(me.loop_triangles) * 3, np.int32)
    me.loop_triangles.foreach_get("loops", loops)
    slots = np.empty(len(me.loop_triangles), np.int32)
    me.loop_triangles.foreach_get("material_index", slots)
    vertex = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vertex)

    def read(collection, name: str, width: int) -> np.ndarray:
        a = np.empty(len(collection) * width, np.float32)
        collection.foreach_get(name, a)
        return a.reshape(-1, width)

    place, normal = read(me.vertices, "co", 3), read(me.corner_normals, "vector", 3)
    light, colour = read(me.uv_layers["light"].data, "uv", 2), read(me.attributes["paint"].data, "color", 4)
    colour = np.clip(colour, 0, 1)
    turned = lambda v: np.stack([v[:, 0], v[:, 2], -v[:, 1]], 1)
    parts = {}
    for k, name in enumerate(MATERIALS):
        own = loops.reshape(-1, 3)[slots == k][:, ::-1].ravel()
        if not len(own):
            continue
        rows = np.concatenate([turned(place[vertex[own]]), turned(normal[own]), light[own] * (1, -1) + (0, 1), colour[vertex[own]]], 1).astype(np.float32)
        _, first, at = np.unique(np.round(rows, 5), axis=0, return_index=True, return_inverse=True)
        rows = rows[first]
        parts["Room" + name] = {
            "p": rows[:, 0:3], "n": rows[:, 3:6], "t": rows[:, 0:2] * 0, "c": rows[:, 8:12], "l": rows[:, 6:8],
            "i": at.reshape(-1, 3).astype(np.uint32), "own": np.zeros(len(at) // 3, np.uint8),
        }
    town_mesh.save(path, {m: {k: np.ascontiguousarray(a) for k, a in d.items()} for m, d in parts.items()})
    return len(loops) // 3


def modelled(name: str, sk: Sketch) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    sk.bm.to_mesh(me)
    for material in MATERIALS:
        me.materials.append(bpy.data.materials[material])
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
    for mod in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return ob


def main() -> None:
    src = home_interior.read_source()
    placed = json.loads((ASSETS / "source/home.json").read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in MATERIALS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        # light passes the glass in the bake
        if name == "Glass":
            m.node_tree.nodes["Principled BSDF"].inputs["Alpha"].default_value = 0.0
    models = []
    for name, draw in (("home", lambda sk: build(sk, src)), ("cover", lambda sk: cover(sk, src["bed"]))):
        sk = Sketch(placed["frame"], placed["floor"])
        draw(sk)
        ob = modelled(name, sk)
        models.append(ob)
    unfold(models)
    for ob in models:
        print(f"{ob.name}: {exported(ob, ASSETS / f'cache/town/home_{NAMES[ob.name]}.mesh')} triangles", flush=True)


if __name__ == "__main__":
    main()
