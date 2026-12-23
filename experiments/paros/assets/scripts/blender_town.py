"""Parikia's houses as Blender-built models, one file per streamed tile (docs/streaming.md).

Run headless (Blender 4.2 LTS), after `chunk_world.py split`:

  blender -b -P assets/scripts/blender_town.py -- assets/export/stream <out dir> [<i>_<j> ...]

Naming tiles builds only their c_<i>_<j>.glb (all neighbours still count): for working on one house.

Reads the chunker's base.json (elevation, bounds) and c_<i>_<j>.json tile files (footprints, base
and roof heights), so a house's model is always in the chunk that holds its data, and writes:

- c_<i>_<j>.glb for every tile with a modelled (non-windmill) building: one mesh node
  `houses_<i>_<j>` of house bodies: walls from just below the street up to the roof, with a
  slightly darker band at the foot (splashed, re-limed plinth), a low rounded parapet lip above
  the roof, a few chimneys, and every hard edge bevelled so corners read as hand-plastered, not
  cut. Wall quads that are buried against a neighbouring building (units cut from one block share
  walls exactly) are left out: they can never be seen;
- far.glb: the low-detail town, one mesh node `far_<i>_<j>` per tile: plain extruded footprints
  with a flat roof (materials Plaster and Roof only, no bevel, AO or UVs), shown for tiles whose
  detailed chunk is not loaded;
- props.glb: one window (frame, two-leaf shutters, marble sill) and one door (frame, leaf, marble
  step), which the client instances at every slot (thousands of them: one model each keeps the
  download small). Origins: the window's centre on the wall face, the door's threshold; outward
  is -Y here, +Z in the client.

Ambient occlusion is baked with Cycles into the vertex colour (COLOR_0) against the buildings of all
tiles (all are in the scene during the bake, so houses at a tile edge are shaded by their
neighbours in the next tile) and a temporary ground made from the elevation grid, so corners, the foot of walls, recesses under the
parapet and around windows darken softly. The web client multiplies its own plaster, stone and
shutter materials (looked up by the material names here) by that colour.

Coordinates: core's x east, y north, z up are Blender's axes; the glTF exporter's +Y-up conversion
then gives exactly the client's (x, z, -y). Vertices are in world coordinates (not relative to the
tile), so every chunk is placed at the origin.
"""

from __future__ import annotations

import base64
import json
import math
import re
import struct
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

TILE = 128.0
LEVEL = 3.1
WALL_STEP = 3.0  # max wall segment length, for vertex AO resolution
LIP = 0.28  # parapet lip above the roof (the rules stand you on the roof at `top`)
PARAPET_WIDTH = 0.2
BURY = 0.6  # walls start this far below the street so slopes never show a gap
PLINTH = 0.35
BEVEL = 0.07
AO_DISTANCE = 1.6
AO_SAMPLES = 24
AO_STRENGTH = 0.6  # how much of the baked occlusion survives
PROBE = 0.15  # how far outside a wall to look for a building that hides it
OCCLUDER_CELL = 16.0  # spatial grid for that lookup
EPS = 1e-3

# Material slots, in order. Names are what the web client looks up.
MATERIALS = ["Plaster", "PlasterBase", "Roof", "Stone", "Trim", "Marble", "Reveal"] + [f"Shutter{i}" for i in range(6)]
# A hand-described house (a building with `detail`, the home): its terrace tiles and screed, rough
# unpainted render, timber, painted shutters, cream canvas, terracotta pots, glass.
MATERIALS += ["Tile", "Screed", "Render", "Wood", "Paint", "Fabric", "Terracotta", "Glass", "Leaf"]
# Painted white metal and concrete that must stay white (balcony slabs and bar railings, roof
# railings: thin bars would bake nearly black AO), a flat shade (no longer used by the home since its
# entrance became a real opening, 2026-12-20; kept so the slot names stay put), and the front door's
# dark red-brown wood.
MATERIALS += ["Rail", "Shade", "DoorWood"]
# The home's broken roller blind (a beige exterior persienne hanging askew over a balcony door).
MATERIALS += ["Blind"]
# The corrugated sheet roof of the lean-to over the outside space at the home's SE end.
MATERIALS += ["Sheet"]
SLOT = {name: i for i, name in enumerate(MATERIALS)}
SHUTTER_COUNT = 6


def frac_hash(n: float) -> float:
    """The client's `hash` (town.ts): keeps shutter colours where they were."""
    h = math.sin(n * 12.9898) * 43758.5453
    return h - math.floor(h)


# --- input -----------------------------------------------------------------------------------


def height_field(e: dict):
    raw = base64.b64decode(e["data"])
    values = struct.unpack(f"<{e['cols'] * e['rows']}H", raw)
    heights = [e["offset"] + e["scale"] * v for v in values]
    cols, rows, cell, (ox, oy) = e["cols"], e["rows"], e["cell"], e["origin"]

    def node(c: int, r: int) -> float:
        return heights[r * cols + c]

    def height(x: float, y: float) -> float:
        fx = max(0.0, (x - ox) / cell)
        fy = max(0.0, (y - oy) / cell)
        col = min(int(math.floor(fx)), cols - 2)
        row = min(int(math.floor(fy)), rows - 2)
        tx = min(1.0, max(0.0, fx - col))
        ty = min(1.0, max(0.0, fy - row))
        south = node(col, row) + (node(col + 1, row) - node(col, row)) * tx
        north = node(col, row + 1) + (node(col + 1, row + 1) - node(col, row + 1)) * tx
        return south + (north - south) * ty

    return height


# --- geometry helpers ------------------------------------------------------------------------


def densify(fp: list) -> list:
    """Footprint ring with extra points so no wall segment is longer than WALL_STEP. Each point
    carries its distance along the ring."""
    out, along = [], 0.0
    for i, a in enumerate(fp):
        b = fp[(i + 1) % len(fp)]
        n = max(1, math.ceil(math.dist(a, b) / WALL_STEP))
        for k in range(n):
            t = k / n
            out.append(((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), along + math.dist(a, b) * t))
        along += math.dist(a, b)
    return out


def box(bm: bmesh.types.BMesh, matrix: Matrix, size: tuple, slot: int) -> None:
    """An axis box of `size` (x along the wall, y out of it, z up) placed by `matrix`."""
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix @ Matrix.Diagonal((*size, 1.0)), calc_uvs=True)
    faces = {f for v in geom["verts"] for f in v.link_faces}
    for f in faces:
        f.material_index = slot


def wall_frame(a, c, t: float, z: float, out: float) -> Matrix:
    """Local frame on the wall a→c at fraction t: x along the wall, y outward, z up."""
    dx, dy = c[0] - a[0], c[1] - a[1]
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    ox, oy = uy, -ux  # outward for a CCW footprint
    px, py = a[0] + dx * t + ox * out, a[1] + dy * t + oy * out
    return Matrix(((ux, ox, 0, px), (uy, oy, 0, py), (0, 0, 1, z), (0, 0, 0, 1)))


def inside(poly: list, q: tuple) -> bool:
    """Even-odd point-in-polygon test."""
    edges = zip(poly, poly[1:] + poly[:1])
    return sum(1 for a, c in edges if (a[1] <= q[1]) != (c[1] <= q[1]) and q[0] < a[0] + (q[1] - a[1]) * (c[0] - a[0]) / (c[1] - a[1])) % 2 == 1


def boundary_distance(poly: list, q: tuple) -> float:
    def to_segment(a, c) -> float:
        dx, dy = c[0] - a[0], c[1] - a[1]
        t = max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1.0)))
        return math.hypot(q[0] - a[0] - dx * t, q[1] - a[1] - dy * t)

    return min(to_segment(a, c) for a, c in zip(poly, poly[1:] + poly[:1]))


def has_lip(b: dict) -> bool:
    return b["kind"] != "Castle" and "detail" not in b and abs(signed_area(b["footprint"])) > 12.0


def occlusion(buildings: list, height):
    """A test `hidden(owner, a, c, bottom, top, lips) -> bool` for the wall quad over segment a→c
    of building `owner` (CCW footprint, so outward is to the right) between heights bottom and top.

    The quad is hidden when, just outside it (PROBE along the outward normal, at its middle and
    near both ends, so a neighbour covering only part of the segment does not open a hole),
    another building's solid reaches from at most the visible ground up to at least `top`. With
    `lips`, a neighbour's solid includes its parapet where the probe is within the parapet's
    width of its edge (equal-height units then hide each other's top storey too). All buildings
    passed count, whatever tile they are in; windmills are modelled by the client, not here, so
    callers leave them out."""
    cell = lambda x, y: (math.floor(x / OCCLUDER_CELL), math.floor(y / OCCLUDER_CELL))

    def cells(fp: list):
        (i0, j0), (i1, j1) = cell(min(p[0] for p in fp), min(p[1] for p in fp)), cell(max(p[0] for p in fp), max(p[1] for p in fp))
        return ((i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1))

    grid: dict = {}
    for b in buildings:  # build the index (local mutation only)
        for c in cells(b["footprint"]):
            grid.setdefault(c, []).append(b)

    def solid(b: dict, q: tuple, bottom: float, top: float, lips: bool) -> bool:
        if not inside(b["footprint"], q) or b["base"] - BURY > max(bottom, height(*q)) + EPS:
            return False
        lip = LIP if lips and has_lip(b) and boundary_distance(b["footprint"], q) <= PARAPET_WIDTH else 0.0
        return b["top"] + lip >= top - EPS

    def hidden(owner: dict, a: tuple, c: tuple, bottom: float, top: float, lips: bool) -> bool:
        length = math.dist(a, c)
        if length < EPS:
            return False
        ux, uy = (c[0] - a[0]) / length, (c[1] - a[1]) / length
        end = min(0.5, 0.1 / length)

        def probe(t: float) -> tuple:
            return (a[0] + (c[0] - a[0]) * t + uy * PROBE, a[1] + (c[1] - a[1]) * t - ux * PROBE)

        return all(
            any(b is not owner and solid(b, q, bottom, top, lips) for b in grid.get(cell(*q), ()))
            for q in (probe(t) for t in (0.5, end, 1.0 - end))
        )

    return hidden


# --- houses ----------------------------------------------------------------------------------


CUT_KINDS = ("Entrance", "Veranda")


def cuts_of(b: dict) -> list:
    """The openings through the home's outer walls: the entrance and the arched opening onto the
    ground-floor veranda (survey `detail`; from below the street up to their tops), and the windows
    and the balcony door you see into the rooms through (home-interior.json). Each is its two ends
    on the wall and the heights it is open between."""
    detail = b.get("detail", {})
    low = b["base"] - BURY
    return [
        *({"ends": opening_ends(o), "z": (low, o["z"] + o["height"])} for o in detail.get("openings", []) if o["kind"] in CUT_KINDS),
        *({"ends": tuple(tuple(e) for e in c["ends"]), "z": tuple(c["z"])} for c in detail.get("cuts", [])),
    ]


def opening_ends(o: dict) -> tuple:
    ox, oy = math.cos(o["facing"]), math.sin(o["facing"])
    ux, uy = -oy, ox  # along the wall, in the CCW footprint's direction
    (px, py), r = o["pos"], o["width"] / 2
    return ((px - ux * r, py - uy * r), (px + ux * r, py + uy * r))


def with_cuts(fp: list, cuts: list) -> list:
    """The footprint with each opening's two edges inserted on its wall (the outline is unchanged),
    so that no wall segment is partly open."""
    def edge_of(o) -> int:
        (ax, ay), (cx, cy) = o["ends"]
        return min(range(len(fp)), key=lambda i: point_segment(((ax + cx) / 2, (ay + cy) / 2), fp[i], fp[(i + 1) % len(fp)]))

    def along(i: int, q) -> float:
        a, c = fp[i], fp[(i + 1) % len(fp)]
        return (q[0] - a[0]) * (c[0] - a[0]) + (q[1] - a[1]) * (c[1] - a[1])

    inserts = {i: sorted((q for o in cuts if edge_of(o) == i for q in o["ends"]), key=lambda q: along(i, q)) for i in range(len(fp))}
    return [q for i, a in enumerate(fp) for q in [a] + inserts[i]]


def point_segment(q, a, c) -> float:
    dx, dy = c[0] - a[0], c[1] - a[1]
    t = max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1.0)))
    return math.hypot(q[0] - a[0] - dx * t, q[1] - a[1] - dy * t)


def add_body(bm: bmesh.types.BMesh, b: dict, height, hidden) -> tuple:
    """Adds one house body; returns (wall quads kept, wall quads culled as hidden)."""
    cuts = cuts_of(b)
    fp = with_cuts([tuple(p) for p in b["footprint"]], cuts)
    ring = densify(fp)
    base, top = b["base"], b["top"]
    stone = b["kind"] == "Castle"
    ground = [min(max(height(*p), base), top - 1.2) for p, _ in ring]
    low = min(ground)
    upper = max(1, math.ceil((top - (low + 1.0)) / 3.5))
    lip = has_lip(b)
    roof_z = top + (LIP if lip else 0.0)

    # the home's walls also have a level at every opening's foot and head
    sills = sorted({z for o in cuts for z in o["z"]})

    def levels(g: float) -> list:
        plain = [base - BURY, g + PLINTH, g + 1.0] + [g + 1.0 + (roof_z - g - 1.0) * k / upper for k in range(1, upper + 1)]
        return sorted([z for z in plain if all(abs(z - s) > 0.05 for s in sills)] + sills) if cuts else plain

    columns = [[bm.verts.new((p[0], p[1], z)) for z in levels(g)] for (p, _), g in zip(ring, ground)]
    n = len(ring)
    quads = [(i, (i + 1) % n, k) for i in range(n) for k in range(len(columns[i]) - 1)]
    culled = {
        (i, j, k)
        for i, j, k in quads
        if hidden(b, ring[i][0], ring[j][0], min(columns[i][k].co.z, columns[j][k].co.z), max(columns[i][k + 1].co.z, columns[j][k + 1].co.z), True)
    }
    # The openings through the walls: no wall in the quads they cover; their insides are drawn by
    # add_detail and by the home's own model (blender_home.py).
    def is_open(i: int, j: int, k: int) -> bool:
        mid = ((ring[i][0][0] + ring[j][0][0]) / 2, (ring[i][0][1] + ring[j][0][1]) / 2)
        z = (columns[i][k].co.z + columns[i][k + 1].co.z) / 2
        return any(o["z"][0] < z < o["z"][1] and point_segment(mid, *o["ends"]) < 0.03 for o in cuts)

    cut = {(i, j, k) for i, j, k in quads if is_open(i, j, k)}
    for i, j, k in quads:
        if (i, j, k) in culled or (i, j, k) in cut:
            continue
        f = bm.faces.new((columns[i][k], columns[j][k], columns[j][k + 1], columns[i][k + 1]))
        foot = k == 0 or columns[i][k + 1].co.z < ground[i] + PLINTH + EPS
        f.material_index = SLOT["Stone"] if stone else SLOT["PlasterBase"] if foot else SLOT["Plaster"]

    top_face = bm.faces.new([col[-1] for col in columns])
    roof_faces = [top_face]
    if "detail" in b:
        # The home's roof is its terrace finishes (add_detail), open over the stairs.
        bmesh.ops.delete(bm, geom=[top_face], context="FACES_ONLY")
        roof_faces = []
    if lip:
        # A flat-topped lip PARAPET_WIDTH wide, then the roof deck LIP lower, at `top`.
        ring_faces = bmesh.ops.inset_region(bm, faces=[top_face], thickness=PARAPET_WIDTH, depth=0.0)["faces"]
        inner = bmesh.ops.inset_region(bm, faces=[top_face], thickness=0.015, depth=0.0)["faces"]
        for v in top_face.verts:
            v.co.z = top
        for f in ring_faces + inner:
            f.material_index = SLOT["Stone"] if stone else SLOT["Plaster"]
    for f in roof_faces:
        f.material_index = SLOT["Stone"] if stone else SLOT["Roof"]

    # Chimneys on some houses: a small boxy stack near a roof corner (Cycladic chimneys are plain
    # plastered boxes with a slab on top).
    if b["kind"] == "House" and frac_hash(b["id"] * 3.7) < 0.35 and abs(signed_area(fp)) > 25.0:
        cx, cy = centroid(fp)
        corner = fp[int(frac_hash(b["id"] * 5.1) * len(fp)) % len(fp)]
        px, py = cx + (corner[0] - cx) * 0.6, cy + (corner[1] - cy) * 0.6
        m = Matrix.Translation((px, py, top + 0.45))
        box(bm, m, (0.55, 0.45, 0.9), SLOT["Plaster"])
        box(bm, Matrix.Translation((px, py, top + 0.95)), (0.75, 0.65, 0.08), SLOT["Plaster"])

    # Solar water heaters: aerial photos of the town show the dark panel and its tank on roof after
    # roof. A panel tilted to the south on a low frame, the tank lying along its upper edge.
    if b["kind"] == "House" and frac_hash(b["id"] * 7.3) < 0.4 and abs(signed_area(fp)) > 30.0:
        cx, cy = centroid(fp)
        corner = fp[int(frac_hash(b["id"] * 9.7) * len(fp)) % len(fp)]
        px, py = cx + (corner[0] - cx) * 0.45, cy + (corner[1] - cy) * 0.45
        if within(fp, (px, py), 1.3):
            tilt = Matrix.Rotation(0.6, 4, "X")
            box(bm, Matrix.Translation((px, py, top + 0.55)) @ tilt, (1.1, 1.9, 0.07), SLOT["Reveal"])
            box(bm, Matrix.Translation((px, py + 0.95, top + 1.15)), (1.3, 0.42, 0.42), SLOT["Marble"])
            box(bm, Matrix.Translation((px, py + 0.75, top + 0.5)), (1.0, 0.08, 0.95), SLOT["Trim"])

    if b.get("roof_edge") == "Railing":
        add_roof_railing(bm, fp, roof_z)
    if "detail" in b:
        add_detail(bm, b)
    return (len(quads) - len(culled), len(culled))


RAIL_HEIGHT = 1.0
RAIL_BAR_STEP = 0.12


def rail_run(bm: bmesh.types.BMesh, a: tuple, c: tuple, z: float) -> None:
    """A white bar railing from a to c standing on z: top and bottom rails, round bars."""
    n = math.dist(a, c)
    if n < 0.2:
        return
    f = Matrix.Translation(((a[0] + c[0]) / 2, (a[1] + c[1]) / 2, z)) @ Matrix.Rotation(math.atan2(c[1] - a[1], c[0] - a[0]), 4, "Z")
    box(bm, f @ Matrix.Translation((0, 0, RAIL_HEIGHT)), (n, 0.05, 0.05), SLOT["Rail"])
    box(bm, f @ Matrix.Translation((0, 0, 0.1)), (n, 0.035, 0.035), SLOT["Rail"])
    bars = max(1, round(n / RAIL_BAR_STEP))
    for k in range(bars + 1):
        box(bm, f @ Matrix.Translation((-n / 2 + k * n / bars, 0, RAIL_HEIGHT / 2)), (0.022, 0.022, RAIL_HEIGHT), SLOT["Rail"])


def add_roof_railing(bm: bmesh.types.BMesh, fp: list, z: float) -> None:
    """A white bar railing round a flat roof, just inside its edge (start-and-seafront.json
    `roof_edge: Railing`: the stub next to the home)."""
    cx, cy = centroid(fp)
    inset = [(x + (cx - x) * 0.03, y + (cy - y) * 0.03) for x, y in fp]
    for a, c in zip(inset, inset[1:] + inset[:1]):
        rail_run(bm, a, c, z)


def prism(bm: bmesh.types.BMesh, ring: list, bottom: float, top: float, side: int, cap: int) -> None:
    """Walls round a CCW ring from bottom to top and a flat cap."""
    low = [bm.verts.new((x, y, bottom)) for x, y in ring]
    high = [bm.verts.new((x, y, top)) for x, y in ring]
    n = len(ring)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((low[i], low[j], high[j], high[i])).material_index = side
    bm.faces.new(high).material_index = cap


def flat(bm: bmesh.types.BMesh, ring: list, z: float, slot: int) -> None:
    bm.faces.new([bm.verts.new((x, y, z)) for x, y in ring]).material_index = slot


def item_frame(pos, z: float, turn: float) -> Matrix:
    return Matrix.Translation((pos[0], pos[1], z)) @ Matrix.Rotation(turn, 4, "Z")


def cylinder(bm: bmesh.types.BMesh, matrix: Matrix, radius: float, depth: float, slot: int, sides: int = 12, scale=(1.0, 1.0)) -> None:
    geom = bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=depth, matrix=matrix @ Matrix.Diagonal((scale[0], scale[1], 1.0, 1.0)))
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = slot


def oriented_face(bm: bmesh.types.BMesh, f: Matrix, pts: list, toward: tuple, slot: int) -> None:
    """A face through the local points `pts` of frame f, turned to face the local direction `toward`."""
    face = bm.faces.new([bm.verts.new(f @ Vector(q)) for q in pts])
    face.normal_update()
    if face.normal.dot(f.to_3x3() @ Vector(toward)) < 0:
        face.normal_flip()
    face.material_index = slot


def add_entrance(bm: bmesh.types.BMesh, f: Matrix, o: dict, bottom: float) -> None:
    """The home's entrance (owner, on site 2026-12-20): a square opening in the street wall (add_body
    leaves the hole), a passage `depth` deep with plastered sides and ceiling, `steps` marble steps
    and then a landing `landing` deep at the hallway's floor; the door at its back and the hall
    behind it are the home's own model. Frame f: x along the wall, y out, z up from the street."""
    w, h, d = o["width"], o["height"], o["depth"]
    x0, x1 = -w / 2, w / 2
    plaster = SLOT["Plaster"]
    oriented_face(bm, f, [(x0, 0, 0), (x0, -d, 0), (x0, -d, h), (x0, 0, h)], (1, 0, 0), plaster)
    oriented_face(bm, f, [(x1, 0, 0), (x1, -d, 0), (x1, -d, h), (x1, 0, h)], (-1, 0, 0), plaster)
    oriented_face(bm, f, [(x0, 0, h), (x1, 0, h), (x1, -d, h), (x0, -d, h)], (0, 0, -1), plaster)
    # (its back wall and the door in it are the home's own model: blender_home.py)
    # the passage floor at street level, and its front down to the wall's foot
    oriented_face(bm, f, [(x0, 0, 0.02), (x1, 0, 0.02), (x1, -d, 0.02), (x0, -d, 0.02)], (0, 0, 1), SLOT["Marble"])
    oriented_face(bm, f, [(x0, 0, bottom), (x1, 0, bottom), (x1, 0, 0.02), (x0, 0, 0.02)], (0, 1, 0), SLOT["PlasterBase"])
    # the steps (the first riser a little way in), then the landing: each a rendered riser under a
    # marble tread with a small nosing, reaching to the back
    n, rise, landing = o["steps"], o["rise"], o["landing"]
    lead = 0.15
    tread = (d - lead - landing) / max(1, n)
    for k in range(n + 1):
        y_front = -lead - k * tread
        top = (k + 1) * rise
        box(bm, f @ Matrix.Translation((0, (y_front - d) / 2, (top - 0.04) / 2)), (w - 0.002, -d - y_front, top - 0.04), SLOT["PlasterBase"])
        box(bm, f @ Matrix.Translation((0, (y_front + 0.03 - d) / 2, top - 0.02)), (w - 0.004, -d - y_front + 0.03, 0.04), SLOT["Marble"])
    # a lamp on the passage's ceiling
    box(bm, f @ Matrix.Translation((0, -d / 2, h - 0.06)), (0.16, 0.16, 0.1), SLOT["Trim"])


WALL_THICKNESS = 0.25


def arc(r: float, spring: float, a0: float, a1: float, n: int) -> list:
    """Points (x, z) on a round arch of radius r springing at `spring`, from angle a0 to a1."""
    return [(r * math.cos(a0 + (a1 - a0) * k / n), spring + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]


def add_veranda(bm: bmesh.types.BMesh, f: Matrix, o: dict, bottom: float) -> None:
    """The arched opening onto the ground-floor veranda (owner, 2026-12-20): an open round-headed
    arch over a low wall, the veranda `depth` deep behind the street wall with its floor raised, a
    glazed terrace door at its back, and a part hidden behind the wall to one side, where the
    washing hangs. add_body leaves the hole up to the arch's crown. Frame f: x along the wall (-u),
    y out, z up from the street."""
    w, h, d, sill, fl = o["width"], o["height"], o["depth"], o["sill"], o["floor"]
    r = w / 2
    spring = h - r
    t = WALL_THICKNESS
    ceil = h + 0.25
    xi0, xi1 = -o["inner"][1], -o["inner"][0]  # the frame's x runs along -u
    plaster = SLOT["Plaster"]
    for y, toward in ((0.0, 1), (-t, -1)):
        # the spandrels each side of the arch, in both faces of the wall
        for sgn in (-1, 1):
            pts = arc(r, spring, 0.0, math.pi / 2, 8) if sgn > 0 else arc(r, spring, math.pi / 2, math.pi, 8)
            corner = [(sgn * r, h)]
            oriented_face(bm, f, [(x, y, z) for x, z in pts + corner], (0, toward, 0), plaster)
    # the wall's inside face round the opening, seen from the veranda
    oriented_face(bm, f, [(xi0, -t, fl), (-r, -t, fl), (-r, -t, ceil), (xi0, -t, ceil)], (0, -1, 0), plaster)
    oriented_face(bm, f, [(r, -t, fl), (xi1, -t, fl), (xi1, -t, ceil), (r, -t, ceil)], (0, -1, 0), plaster)
    oriented_face(bm, f, [(-r, -t, h), (r, -t, h), (r, -t, ceil), (-r, -t, ceil)], (0, -1, 0), plaster)
    # the low wall under the opening and its marble coping
    oriented_face(bm, f, [(-r, 0, bottom), (r, 0, bottom), (r, 0, sill), (-r, 0, sill)], (0, 1, 0), plaster)
    oriented_face(bm, f, [(-r, -t, fl), (r, -t, fl), (r, -t, sill), (-r, -t, sill)], (0, -1, 0), plaster)
    box(bm, f @ Matrix.Translation((0, -t / 2 + 0.02, sill + 0.025)), (w, t + 0.04, 0.05), SLOT["Marble"])
    # the opening's reveals: jambs to the springing, the soffit round the arch
    for sgn in (-1, 1):
        oriented_face(bm, f, [(sgn * r, 0, sill), (sgn * r, -t, sill), (sgn * r, -t, spring), (sgn * r, 0, spring)], (-sgn, 0, 0), plaster)
    pts = arc(r, spring, 0.0, math.pi, 16)
    for (xa, za), (xb, zb) in zip(pts, pts[1:]):
        mx, mz = (xa + xb) / 2, (za + zb) / 2
        oriented_face(bm, f, [(xa, 0, za), (xb, 0, zb), (xb, -t, zb), (xa, -t, za)], (-mx, 0, spring - mz), plaster)
    # the veranda: tiled floor, plastered sides, back and ceiling
    oriented_face(bm, f, [(xi0, -t, fl), (xi1, -t, fl), (xi1, -d, fl), (xi0, -d, fl)], (0, 0, 1), SLOT["Tile"])
    oriented_face(bm, f, [(xi0, -t, ceil), (xi1, -t, ceil), (xi1, -d, ceil), (xi0, -d, ceil)], (0, 0, -1), plaster)
    oriented_face(bm, f, [(xi0, -t, fl), (xi0, -d, fl), (xi0, -d, ceil), (xi0, -t, ceil)], (1, 0, 0), plaster)
    oriented_face(bm, f, [(xi1, -t, fl), (xi1, -d, fl), (xi1, -d, ceil), (xi1, -t, ceil)], (-1, 0, 0), plaster)
    oriented_face(bm, f, [(xi0, -d, fl), (xi1, -d, fl), (xi1, -d, ceil), (xi0, -d, ceil)], (0, 1, 0), plaster)
    # the glazed terrace door at the back, behind the arch, its blue shutters folded back
    dw, dh = 0.9, 2.1
    box(bm, f @ Matrix.Translation((0, -d + 0.02, fl + dh / 2)), (dw + 0.1, 0.04, dh + 0.05), SLOT["Trim"])
    box(bm, f @ Matrix.Translation((0, -d + 0.035, fl + dh / 2)), (dw - 0.08, 0.03, dh - 0.08), SLOT["Glass"])
    box(bm, f @ Matrix.Translation((0, -d + 0.055, fl + dh / 2)), (0.04, 0.02, dh - 0.08), SLOT["Trim"])
    for sgn in (-1, 1):
        box(bm, f @ Matrix.Translation((sgn * (dw / 2 + 0.3), -d + 0.04, fl + dh / 2)), (0.4, 0.03, dh - 0.05), SLOT["Paint"])
    if o["laundry"]:
        # a clothes line across the veranda, the washing mostly in its hidden part
        zl = fl + 1.65
        box(bm, f @ Matrix.Translation(((xi0 + xi1) / 2, -0.62, zl)), (xi1 - xi0 - 0.05, 0.012, 0.012), SLOT["Trim"])
        cloths = ((1.05, 0.4, 0.55, "Fabric"), (1.42, 0.3, 0.4, "Paint"), (1.72, 0.3, 0.62, "Rail"))
        for x, cw, ch, slot in cloths:
            if xi0 + cw / 2 < x < xi1 - cw / 2:
                box(bm, f @ Matrix.Translation((x, -0.62, zl - ch / 2)) @ Matrix.Rotation(0.05 * x, 4, "Z"), (cw, 0.012, ch), SLOT[slot])


def add_lean_to(bm: bmesh.types.BMesh, lt: dict) -> None:
    """The lean-to over the outside space at the home's SE end (the owner's photo from the street:
    a low roof with a dark corrugated edge): a corrugated sheet falling towards the street, on
    rafters that rest on the house walls, a dark fascia along its free edges, posts where it does
    not meet a wall. Inside the building line: nothing stands in the street."""
    ring = [tuple(q) for q in lt["ring"]]
    cx = sum(q[0] for q in ring) / len(ring)
    cy = sum(q[1] for q in ring) / len(ring)
    sheet = [(x + (cx - x) * 0.01, y + (cy - y) * 0.01, z + 0.06) for x, y, z in ring]
    # the sheet as a thin sloping slab: top, underside and edges, normals made consistent outward
    high = [bm.verts.new(q) for q in sheet]
    low = [bm.verts.new((x, y, z - 0.035)) for x, y, z in sheet]
    n = len(sheet)
    faces = [bm.faces.new(high), bm.faces.new(low[::-1])] + [bm.faces.new((low[i], low[(i + 1) % n], high[(i + 1) % n], high[i])) for i in range(n)]
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for face_ in faces:
        face_.material_index = SLOT["Sheet"]

    def beam(a, c, size: tuple, slot: int) -> None:
        n = math.dist(a[:2], c[:2])
        pitch = math.atan2(c[2] - a[2], n)
        m = Matrix.Translation(((a[0] + c[0]) / 2, (a[1] + c[1]) / 2, (a[2] + c[2]) / 2)) @ Matrix.Rotation(math.atan2(c[1] - a[1], c[0] - a[0]), 4, "Z") @ Matrix.Rotation(-pitch, 4, "Y")
        box(bm, m, (math.hypot(n, c[2] - a[2]) + size[0], size[1], size[2]), slot)

    posts = [tuple(q) for q in lt["posts"]]

    def free(a, c) -> bool:
        return any(math.dist(a[:2], q[:2]) < 0.05 for q in posts) or any(math.dist(c[:2], q[:2]) < 0.05 for q in posts)

    for a, c in zip(sheet, sheet[1:] + sheet[:1]):
        if free(a, c):
            beam((a[0], a[1], a[2] - 0.02), (c[0], c[1], c[2] - 0.02), (0.04, 0.05, 0.16), SLOT["DoorWood"])
    for a, c in lt["rafters"]:
        beam((a[0], a[1], a[2] - 0.04), (c[0], c[1], c[2] - 0.04), (0.0, 0.06, 0.1), SLOT["Wood"])
    for x, y, z in posts:
        px, py = x + (cx - x) * 0.04, y + (cy - y) * 0.04
        box(bm, Matrix.Translation((px, py, (lt["z"] - 0.2 + z) / 2)), (0.1, 0.1, z - lt["z"] + 0.2), SLOT["Wood"])


FURNITURE_TEAK = "Wood"


def add_table(bm: bmesh.types.BMesh, f: Matrix) -> None:
    """An oval teak garden table, 1.8 x 1.0 m and 0.74 m high: a slatted top on an apron, four
    square legs set in from the ends, a hole for the parasol's pole."""
    cylinder(bm, f @ Matrix.Translation((0, 0, 0.72)), 0.5, 0.035, SLOT[FURNITURE_TEAK], 24, (1.8, 1.0))
    for k in range(-4, 5):
        box(bm, f @ Matrix.Translation((k * 0.19, 0, 0.7395)), (0.008, 0.92 * math.sqrt(max(0.0, 1 - (k * 0.19 / 0.9) ** 2)), 0.002), SLOT["Reveal"])
    box(bm, f @ Matrix.Translation((0, 0, 0.66)), (1.2, 0.62, 0.08), SLOT[FURNITURE_TEAK])
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, f @ Matrix.Translation((sx * 0.55, sy * 0.28, 0.33)), (0.055, 0.055, 0.66), SLOT[FURNITURE_TEAK])
    for sx in (-1, 1):
        box(bm, f @ Matrix.Translation((sx * 0.55, 0, 0.12)), (0.04, 0.56, 0.04), SLOT[FURNITURE_TEAK])


def add_chair(bm: bmesh.types.BMesh, f: Matrix) -> None:
    """A teak garden armchair facing +x: seat 0.45 m up with a cream cushion, a raked slatted back
    with its cushion, arms, four legs."""
    teak = SLOT[FURNITURE_TEAK]
    for sx in (-1, 1):
        for sy in (-1, 1):
            box(bm, f @ Matrix.Translation((sx * 0.22, sy * 0.24, 0.21)), (0.04, 0.04, 0.42), teak)
    box(bm, f @ Matrix.Translation((0, 0, 0.42)), (0.5, 0.52, 0.03), teak)
    box(bm, f @ Matrix.Translation((0.02, 0, 0.465)), (0.44, 0.46, 0.06), SLOT["Fabric"])
    for sy in (-1, 1):
        box(bm, f @ Matrix.Translation((0, sy * 0.26, 0.64)), (0.52, 0.05, 0.03), teak)
        box(bm, f @ Matrix.Translation((0.2, sy * 0.26, 0.53)), (0.035, 0.035, 0.2), teak)
    back = f @ Matrix.Translation((-0.25, 0, 0.44)) @ Matrix.Rotation(-0.28, 4, "Y")
    for sy in (-1, 1):
        box(bm, back @ Matrix.Translation((0, sy * 0.24, 0.26)), (0.04, 0.04, 0.52), teak)
    for k in range(3):
        box(bm, back @ Matrix.Translation((0, 0, 0.2 + k * 0.13)), (0.02, 0.46, 0.07), teak)
    box(bm, back @ Matrix.Translation((0.05, 0, 0.3)), (0.06, 0.42, 0.42), SLOT["Fabric"])


def add_lounger(bm: bmesh.types.BMesh, f: Matrix) -> None:
    """A teak sun lounger, 1.95 x 0.65 m, feet towards +x: a slatted bed 0.32 m up on four legs (two
    small wheels at the head), the back raised at -x, a thin cream cushion."""
    teak = SLOT[FURNITURE_TEAK]
    for sy in (-1, 1):
        box(bm, f @ Matrix.Translation((0.1, sy * 0.3, 0.29)), (1.75, 0.04, 0.08), teak)
        for x in (-0.7, 0.9):
            box(bm, f @ Matrix.Translation((x, sy * 0.28, 0.13)), (0.05, 0.05, 0.26), teak)
        cylinder(bm, f @ Matrix.Translation((-0.78, sy * 0.33, 0.08)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.08, 0.03, SLOT["Reveal"], 10)
    for k in range(9):
        box(bm, f @ Matrix.Translation((0.05 + k * 0.11, 0, 0.32)), (0.07, 0.6, 0.02), teak)
    box(bm, f @ Matrix.Translation((0.45, 0, 0.35)), (1.15, 0.58, 0.04), SLOT["Fabric"])
    back = f @ Matrix.Translation((-0.15, 0, 0.33)) @ Matrix.Rotation(0.75, 4, "Y")
    box(bm, back @ Matrix.Translation((-0.36, 0, 0)), (0.72, 0.6, 0.03), teak)
    box(bm, back @ Matrix.Translation((-0.36, 0, 0.035)), (0.7, 0.58, 0.04), SLOT["Fabric"])
    box(bm, f @ Matrix.Translation((-0.42, 0, 0.42)) @ Matrix.Rotation(-0.6, 4, "Y"), (0.03, 0.5, 0.3), teak)


def add_parasol(bm: bmesh.types.BMesh, f: Matrix) -> None:
    """A centre-pole market parasol through the table: a square weighted base on the tiles, a teak
    pole, eight ribs and a 3 m octagonal cream canopy with a short valance and a finial."""
    box(bm, f @ Matrix.Translation((0, 0, 0.04)), (0.48, 0.48, 0.08), SLOT["Render"])
    cylinder(bm, f @ Matrix.Translation((0, 0, 1.25)), 0.024, 2.5, SLOT[FURNITURE_TEAK], 10)
    z0, rad, rise = 2.25, 1.55, 0.5
    canopy = bmesh.ops.create_cone(bm, cap_ends=False, segments=8, radius1=rad, radius2=0.05, depth=rise, matrix=f @ Matrix.Translation((0, 0, z0 + rise / 2)) @ Matrix.Rotation(math.pi / 8, 4, "Z"))
    for face_ in {g for v in canopy["verts"] for g in v.link_faces}:
        face_.material_index = SLOT["Fabric"]
    for k in range(8):
        a = math.pi / 8 + k * math.pi / 4
        box(bm, f @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((rad / 2, 0, z0 + rise / 2 - 0.03)) @ Matrix.Rotation(math.atan2(rise, rad), 4, "Y"), (math.hypot(rad, rise), 0.02, 0.02), SLOT[FURNITURE_TEAK])
        # the stretchers from the runner up to each rib
        box(bm, f @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((0.3, 0, z0 + 0.05)) @ Matrix.Rotation(-0.75, 4, "Y"), (0.7, 0.015, 0.015), SLOT[FURNITURE_TEAK])
        edge = 2 * rad * math.sin(math.pi / 8)
        box(bm, f @ Matrix.Rotation(k * math.pi / 4, 4, "Z") @ Matrix.Translation((rad * math.cos(math.pi / 8) - 0.005, 0, z0 - 0.06)), (0.01, edge, 0.12), SLOT["Fabric"])
    cylinder(bm, f @ Matrix.Translation((0, 0, z0 + rise + 0.06)), 0.04, 0.12, SLOT[FURNITURE_TEAK], 8)


def add_pot(bm: bmesh.types.BMesh, f: Matrix, size: float, seed: float) -> None:
    """A terracotta pot (wider at the rim, with a lip) with a leafy plant of a few clumps; the
    biggest pots hold a small tree."""
    h, r_top, r_bot = 0.42 * size, 0.22 * size, 0.15 * size
    geom = bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=r_bot, radius2=r_top, depth=h, matrix=f @ Matrix.Translation((0, 0, h / 2)))
    for face_ in {g for v in geom["verts"] for g in v.link_faces}:
        face_.material_index = SLOT["Terracotta"]
    cylinder(bm, f @ Matrix.Translation((0, 0, h - 0.02)), r_top + 0.02, 0.05, SLOT["Terracotta"], 14)
    if size >= 1.1:
        cylinder(bm, f @ Matrix.Translation((0, 0, h + 0.5)), 0.03, 1.0, SLOT[FURNITURE_TEAK], 6)
        clumps = [(0.0, 0.0, h + 1.15, 0.42), (0.2, 0.1, h + 1.0, 0.3), (-0.18, -0.12, h + 1.3, 0.3)]
    else:
        clumps = [(0.0, 0.0, h + 0.18 * size, 0.26 * size), (0.12 * size, 0.08 * size, h + 0.3 * size, 0.18 * size), (-0.1 * size, -0.1 * size, h + 0.34 * size, 0.17 * size)]
    for k, (x, y, z, r) in enumerate(clumps):
        g = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=r, matrix=f @ Matrix.Translation((x, y, z)) @ Matrix.Rotation(seed + k, 4, "Z") @ Matrix.Diagonal((1.0, 0.9, 0.8, 1.0)))
        for face_ in {q for v in g["verts"] for q in v.link_faces}:
            face_.material_index = SLOT["Leaf"]


def add_detail(bm: bmesh.types.BMesh, b: dict) -> None:
    """The home (osm_to_world.py survey_details, docs/spawn-area.md): its own parapet (smooth white
    by the tiles, rough render by the screed), the terrace finishes, the rooftop studio and block,
    chimneys and antennas, the street front (the veranda behind its arch, the entrance passage,
    windows, balconies, the broken blind), the lean-to over the outside space at the SE end, the
    back wing's balcony, and the terrace furniture."""
    d = b["detail"]
    roof = d["roof"]
    (sx0, sy0), (sx1, sy1) = d["parapet"]["split"]
    bare_c = centroid(d["bare"])

    def side(p) -> float:
        return (sx1 - sx0) * (p[1] - sy0) - (sy1 - sy0) * (p[0] - sx0)

    bare_sign = side(bare_c) > 0
    flat(bm, d["tiled"], roof + 0.012, SLOT["Tile"])
    flat(bm, d["bare"], roof + 0.012, SLOT["Screed"])
    for part in b.get("parts", []):
        ring = [tuple(q) for q in part["footprint"]]
        if signed_area(ring) < 0:
            ring = ring[::-1]
        if part["kind"] == "Parapet":
            rough = (side(centroid(ring)) > 0) == bare_sign
            # the bitumen upturn at the foot of the bare zone's parapet is the dark Reveal band
            prism(bm, ring, roof - 0.05, part["top"], SLOT["Render" if rough else "Plaster"], SLOT["Render" if rough else "Trim"])
            if rough:
                cx, cy = centroid(ring)
                prism(bm, [(x + (cx - x) * 0.02, y + (cy - y) * 0.02) for x, y in ring], roof, roof + 0.15, SLOT["Reveal"], SLOT["Reveal"])
        else:
            small = abs(signed_area(ring)) < 1.0
            prism(bm, ring, roof - 0.05, part["top"], SLOT["Render" if small and part["top"] - roof < 3.0 else "Plaster"], SLOT["Roof"] if not small else SLOT["Trim"])
            if small:
                cx, cy = centroid(ring)
                box(bm, Matrix.Translation((cx, cy, part["top"] + 0.1)), (0.75, 0.75, 0.06), SLOT["Trim"])
                for k in (-1, 1):
                    box(bm, Matrix.Translation((cx + 0.22 * k, cy, part["top"] + 0.04)), (0.08, 0.5, 0.08), SLOT["Trim"])

    for o in d["openings"]:
        f = item_frame(o["pos"], o["z"], o["facing"] - math.pi / 2)  # local y outward
        w, h = o["width"], o["height"]
        if o["kind"] == "Door":
            box(bm, f @ Matrix.Translation((0, 0.02, h / 2)), (w + 0.12, 0.05, h + 0.06), SLOT["Marble"])
            box(bm, f @ Matrix.Translation((0, 0.04, h / 2)), (w, 0.05, h), SLOT["Reveal"])
            box(bm, f @ Matrix.Translation((0, 0.06, h / 2)), (w - 0.12, 0.04, h - 0.1), SLOT["Glass"])
        elif o["kind"] == "Window":
            sill = 0.9 if o["z"] >= roof - 0.01 else 0.0
            box(bm, f @ Matrix.Translation((0, 0.03, sill + h / 2)), (w, 0.05, h), SLOT["Reveal"])
            box(bm, f @ Matrix.Translation((0, 0.09, sill - 0.04)), (w + 0.2, 0.18, 0.05), SLOT["Marble"])
            if "shutters" in o:
                slot = SLOT["Paint" if o["shutters"] == "Blue" else "Wood"]
                for k in (-1, 1):
                    box(bm, f @ Matrix.Translation((k * w * 0.27, 0.08, sill + h / 2)), (w * 0.46, 0.04, h - 0.04), slot)
            else:
                # a small glazed window in a white frame (the bathroom's)
                box(bm, f @ Matrix.Translation((0, 0.05, sill + h / 2)), (w - 0.1, 0.02, h - 0.1), SLOT["Glass"])
                for k in (-1, 1):
                    box(bm, f @ Matrix.Translation((k * (w / 2 - 0.025), 0.06, sill + h / 2)), (0.05, 0.03, h), SLOT["Trim"])
                    box(bm, f @ Matrix.Translation((0, 0.06, sill + h / 2 + k * (h / 2 - 0.025))), (w, 0.03, 0.05), SLOT["Trim"])
        elif o["kind"] == "Veranda":
            add_veranda(bm, f, o, b["base"] - BURY - o["z"])
        elif o["kind"] == "Entrance":
            add_entrance(bm, f, o, b["base"] - BURY - o["z"])
    for bal in d["balconies"]:
        f = item_frame(bal["pos"], bal["z"], bal["facing"] - math.pi / 2)
        w, dep = bal["width"], bal["depth"]
        # Cantilevered white concrete slabs with a deep edge, a white bar railing and white louvred
        # doors under a small flat hood.
        box(bm, f @ Matrix.Translation((0, dep / 2, -0.11)), (w, dep, 0.22), SLOT["Rail"])
        door_y = 0.03
        dx = bal.get("door", 0.0)
        if not bal["open"]:  # an open one is drawn with the room behind it (blender_home.py)
            box(bm, f @ Matrix.Translation((dx, door_y, 1.1)), (1.3, 0.06, 2.2), SLOT["Rail"])
            for k in range(-5, 6):
                box(bm, f @ Matrix.Translation((dx, door_y + 0.035, 1.1 + k * 0.17)), (1.2, 0.012, 0.05), SLOT["Trim"])
            box(bm, f @ Matrix.Translation((dx, door_y + 0.04, 1.1)), (0.03, 0.03, 2.2), SLOT["Reveal"])
        front = dep - 0.04
        fx = lambda x, y: (f @ Matrix.Translation((x, y, 0))).to_translation()
        a, c = fx(-w / 2 + 0.03, front), fx(w / 2 - 0.03, front)
        rail_run(bm, (a.x, a.y), (c.x, c.y), bal["z"])
        for sgn in (-1, 1):
            p0, p1 = fx(sgn * (w / 2 - 0.03), 0.04), fx(sgn * (w / 2 - 0.03), front)
            rail_run(bm, (p0.x, p0.y), (p1.x, p1.y), bal["z"])
        if bal["canopy"]:
            box(bm, f @ Matrix.Translation((dx, 0.3, 2.55)), (1.7, 0.6, 0.12), SLOT["Rail"])
        if bal["awning"]:
            # a cream canvas awning from above the door to past the railing
            box(bm, f @ Matrix.Translation((0, (dep + 0.2) / 2, 2.4)) @ Matrix.Rotation(-0.32, 4, "X"), (w + 0.1, dep + 0.3, 0.03), SLOT["Fabric"])
            box(bm, f @ Matrix.Translation((0, dep + 0.17, 2.12)), (w + 0.1, 0.03, 0.22), SLOT["Fabric"])
            # its front flap ends in scallops (the owner's photo from the street)
            count = round((w + 0.1) / 0.2)
            for k in range(count):
                x = -(w + 0.1) / 2 + (k + 0.5) * (w + 0.1) / count
                cylinder(bm, f @ Matrix.Translation((x, dep + 0.17, 2.01)) @ Matrix.Rotation(math.pi / 2, 4, "X"), 0.09, 0.03, SLOT["Fabric"], 10)
        if bal["blind"] == "Broken":
            # A beige exterior roller blind (persienne) over the door, broken: its box above the
            # door, the slatted curtain hanging part way down and askew, one end lower, bellied out.
            box(bm, f @ Matrix.Translation((dx, 0.12, 2.3)), (1.5, 0.18, 0.18), SLOT["Blind"])
            hang = f @ Matrix.Translation((dx, 0.16, 2.22)) @ Matrix.Rotation(0.16, 4, "Y") @ Matrix.Rotation(-0.08, 4, "X")
            box(bm, hang @ Matrix.Translation((0, 0, -0.55)), (1.42, 0.02, 1.1), SLOT["Blind"])
            for k in range(1, 6):
                box(bm, hang @ Matrix.Translation((0, 0.012, -0.2 * k + 0.05)), (1.42, 0.006, 0.01), SLOT["Wood"])
            box(bm, hang @ Matrix.Translation((0, 0, -1.12)), (1.44, 0.04, 0.04), SLOT["Blind"])
    add_lean_to(bm, d["lean_to"])
    cz = d["street"]
    for pipe in d["downpipes"]:
        px, py = pipe["pos"]
        box(bm, Matrix.Translation((px, py, (cz + d["roof"]) / 2)) @ Matrix.Rotation(pipe["facing"], 4, "Z") @ Matrix.Translation((0.06, 0, 0)), (0.1, 0.1, d["roof"] - cz), SLOT["Trim"])

    for it in d["items"]:
        f = item_frame(it["pos"], it["z"], it.get("turn", 0.0))
        kind = it["kind"]
        if kind == "Table":
            add_table(bm, f)
        elif kind == "Chair":
            add_chair(bm, f)
        elif kind == "Lounger":
            add_lounger(bm, f)
        elif kind == "Parasol":
            add_parasol(bm, f)
        elif kind == "Pot":
            add_pot(bm, f, it.get("size", 1.0), it.get("turn", 0.0))
        elif kind == "AirCon":
            box(bm, f @ Matrix.Translation((-0.25, 0, 0.3)), (0.32, 0.8, 0.6), SLOT["Trim"])
        elif kind == "Lamp":
            box(bm, f @ Matrix.Translation((0, 0.08, 0)), (0.18, 0.18, 0.18), SLOT["Trim"])
        elif kind == "Antenna":
            box(bm, f @ Matrix.Translation((0, 0, it["height"] / 2)), (0.04, 0.04, it["height"]), SLOT["Reveal"])
            for k in range(3):
                box(bm, f @ Matrix.Translation((0, 0, it["height"] - 0.15 - 0.3 * k)), (0.9 - 0.15 * k, 0.03, 0.03), SLOT["Reveal"])


def add_far_body(bm: bmesh.types.BMesh, b: dict, hidden) -> tuple:
    """Low-detail body: one quad per footprint edge from base - BURY to top (Plaster, slot 0) and
    the flat roof (Roof, slot 1). Returns (wall quads kept, culled)."""
    fp = [tuple(p) for p in b["footprint"]]
    bottom, top = b["base"] - BURY, b["top"]
    low = [bm.verts.new((x, y, bottom)) for x, y in fp]
    high = [bm.verts.new((x, y, top)) for x, y in fp]
    n = len(fp)
    kept = [i for i in range(n) if not hidden(b, fp[i], fp[(i + 1) % n], bottom, top, False)]
    for i in kept:
        j = (i + 1) % n
        bm.faces.new((low[i], low[j], high[j], high[i])).material_index = 0
    bm.faces.new(high).material_index = 1
    return (len(kept), n - len(kept))


def drop_loose(bm: bmesh.types.BMesh) -> None:
    """Culled walls leave some ring vertices without faces; nothing should ship unused."""
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")


def window_model(bm: bmesh.types.BMesh) -> None:
    """Centred on the opening, wall face at y = 0, outward -y."""
    out = Matrix.Diagonal((1.0, -1.0, 1.0, 1.0))  # build facing +y, mirror to face -y
    for x in (-0.47, 0.47):
        box(bm, out @ Matrix.Translation((x, 0.03, 0)), (0.08, 0.08, 1.3), SLOT["Trim"])
    box(bm, out @ Matrix.Translation((0, 0.03, 0.63)), (1.02, 0.08, 0.1), SLOT["Trim"])
    box(bm, out @ Matrix.Translation((0, 0.07, -0.66)), (1.12, 0.16, 0.06), SLOT["Marble"])
    box(bm, out @ Matrix.Translation((0, 0.005, 0)), (0.9, 0.01, 1.2), SLOT["Reveal"])  # dark reveal behind
    for x in (-0.215, 0.215):
        box(bm, out @ Matrix.Translation((x, 0.03, 0)), (0.41, 0.05, 1.12), SLOT["Shutter0"])
        # Three planks' worth of grooves: thin raised battens across each leaf.
        for z in (-0.4, 0.0, 0.4):
            box(bm, out @ Matrix.Translation((x, 0.058, z)), (0.37, 0.012, 0.06), SLOT["Shutter0"])


def door_model(bm: bmesh.types.BMesh) -> None:
    """Origin at the threshold on the wall face, outward -y."""
    out = Matrix.Diagonal((1.0, -1.0, 1.0, 1.0))
    for x in (-0.56, 0.56):
        box(bm, out @ Matrix.Translation((x, 0.03, 1.12)), (0.1, 0.08, 2.24), SLOT["Trim"])
    box(bm, out @ Matrix.Translation((0, 0.03, 2.26)), (1.22, 0.08, 0.12), SLOT["Trim"])
    box(bm, out @ Matrix.Translation((0, 0.02, 1.05)), (1.0, 0.05, 2.1), SLOT["Shutter0"])
    for z in (0.5, 1.6):
        box(bm, out @ Matrix.Translation((0, 0.05, z)), (0.86, 0.012, 0.6), SLOT["Shutter0"])
    box(bm, out @ Matrix.Translation((0, 0.2, 0.06)), (1.3, 0.42, 0.14), SLOT["Marble"])


def signed_area(poly: list) -> float:
    return sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1])) / 2.0


def within(poly: list, p: tuple, margin: float) -> bool:
    """Whether p and the four points `margin` around it lie inside the footprint (even-odd rule)."""
    return all(inside(poly, (p[0] + dx, p[1] + dy)) for dx, dy in ((0, 0), (margin, 0), (-margin, 0), (0, margin), (0, -margin)))


def centroid(poly: list) -> tuple:
    return (sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))


# --- scene -----------------------------------------------------------------------------------


def materials() -> list:
    def make(name: str) -> bpy.types.Material:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        return m

    return [make(n) for n in MATERIALS]


def mesh_object(name: str, bm: bmesh.types.BMesh, mats: list) -> bpy.types.Object:
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    return ob


def finish(ob: bpy.types.Object, bevel: bool) -> None:
    """Bevel hard edges, shade smooth by angle, and apply, so the AO bake sees the final mesh."""
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    if bevel:
        mod = ob.modifiers.new("bevel", "BEVEL")
        mod.width = BEVEL
        mod.segments = 1
        mod.limit_method = "ANGLE"
        mod.angle_limit = math.radians(35)
        mod.use_clamp_overlap = True
        mod.harden_normals = False
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(40))
    for mod in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def ground_object(height, bounds: dict) -> bpy.types.Object:
    """The street surface from the elevation grid, only as an occluder for the AO bake."""
    bm = bmesh.new()
    (x0, y0), (x1, y1) = bounds["min"], bounds["max"]
    step = 4.0
    nx, ny = int((x1 - x0) / step), int((y1 - y0) / step)
    verts = [[bm.verts.new((x0 + i * step, y0 + j * step, height(x0 + i * step, y0 + j * step))) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            bm.faces.new((verts[j][i], verts[j][i + 1], verts[j + 1][i + 1], verts[j + 1][i]))
    return mesh_object("ground-occluder", bm, [])


def soften(attr) -> None:
    """Keep the contact shadow but lift the rest: vertices sit only at corners, the wall foot and
    the roof's edge, so raw per-vertex AO paints whole faces darker than the eye sees them."""
    raw = [0.0] * (len(attr.data) * 4)
    attr.data.foreach_get("color", raw)
    lifted = [v if i % 4 == 3 else 1.0 - AO_STRENGTH * (1.0 - v) for i, v in enumerate(raw)]
    attr.data.foreach_set("color", lifted)


def bake_ao(objects: list) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = AO_SAMPLES
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.light_settings.distance = AO_DISTANCE
    for ob in objects:
        # Float colours are stored linear and exported as they are; byte colours are sRGB and the
        # exporter would darken them a second time on the way to glTF's linear COLOR_0.
        attr = ob.data.color_attributes.new("ao", "FLOAT_COLOR", "POINT")
        ob.data.color_attributes.active_color = attr
        for o in bpy.context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.bake(type="AO", target="VERTEX_COLORS")
        soften(attr)
        print(f"baked {ob.name}: {len(ob.data.vertices)} verts", flush=True)


def export(path: Path, objects: list, texcoords: bool) -> None:
    """Writes the given objects (and only them) to a .glb. Objects without a colour attribute
    (far town, props) get no COLOR_0."""
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_vertex_color="ACTIVE",
        export_normals=True,
        export_texcoords=texcoords,
        export_materials="EXPORT",
    )
    print(f"wrote {path}: {len(objects)} meshes, {sum(len(o.data.vertices) for o in objects)} vertices", flush=True)


def read_tiles(stream: Path) -> dict:
    """(i, j) -> the tile's buildings, from the chunker's c_<i>_<j>.json files."""
    pattern = re.compile(r"^c_(-?\d+)_(-?\d+)\.json$")
    found = ((pattern.match(f.name), f) for f in stream.iterdir())
    return {
        (int(m.group(1)), int(m.group(2))): json.loads(f.read_text(encoding="utf-8")).get("buildings", [])
        for m, f in found
        if m
    }


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :]
    stream, out, only = Path(args[0]), Path(args[1]), set(args[2:])
    out.mkdir(parents=True, exist_ok=True)
    base = json.loads((stream / "base.json").read_text(encoding="utf-8"))

    bpy.ops.wm.read_factory_settings(use_empty=True)
    height = height_field(base["elevation"])
    mats = materials()

    modelled = {tile: [b for b in group if b["kind"] != "Windmill"] for tile, group in sorted(read_tiles(stream).items())}
    tiles = {tile: group for tile, group in modelled.items() if group}
    hidden = occlusion([b for group in tiles.values() for b in group], height)

    def tile_mesh(name: str, group: list, add, mesh_mats: list) -> tuple:
        bm = bmesh.new()
        counts = [add(bm, b) for b in group]
        drop_loose(bm)
        return mesh_object(name, bm, mesh_mats), tuple(map(sum, zip(*counts)))

    houses, far, stats = [], [], {"detail": (0, 0), "far": (0, 0)}
    for (i, j), group in tiles.items():
        if only and f"{i}_{j}" not in only:
            # still there to shade its neighbours
            tile_mesh(f"far_{i}_{j}", group, lambda bm, b: add_far_body(bm, b, hidden), [mats[SLOT["Plaster"]], mats[SLOT["Roof"]]])
            continue
        body, counts = tile_mesh(f"houses_{i}_{j}", group, lambda bm, b: add_body(bm, b, height, hidden), mats)
        finish(body, bevel=True)
        houses.append(((i, j), body))
        low, far_counts = tile_mesh(f"far_{i}_{j}", group, lambda bm, b: add_far_body(bm, b, hidden), [mats[SLOT["Plaster"]], mats[SLOT["Roof"]]])
        far.append(low)
        stats = {"detail": tuple(map(sum, zip(stats["detail"], counts))), "far": tuple(map(sum, zip(stats["far"], far_counts)))}
    for name, (kept, culled) in stats.items():
        print(f"{name} wall quads: {kept} kept, {culled} culled as hidden ({100 * culled / max(1, kept + culled):.1f} %)", flush=True)

    props = []
    for name, build in (("Window", window_model), ("Door", door_model)):
        bm = bmesh.new()
        bm.loops.layers.uv.new("UVMap")
        build(bm)
        ob = mesh_object(name, bm, mats)
        finish(ob, bevel=False)
        props.append(ob)

    # Every tile's houses are in the scene while each is baked, so neighbours occlude across tile
    # edges; the far meshes are hidden from the bake (they would double every wall).
    for ob in far:
        ob.hide_render = True
    ground = ground_object(height, base["bounds"])
    bake_ao([ob for _, ob in houses])
    bpy.data.objects.remove(ground)
    # Windows and doors are small overlapping boxes: per-vertex AO would only blacken the faces
    # that touch; their dark reveal does the shading instead.

    for (i, j), ob in houses:
        export(out / f"c_{i}_{j}.glb", [ob], texcoords=False)
    if only:
        return
    export(out / "far.glb", far, texcoords=False)
    export(out / "props.glb", props, texcoords=True)


if __name__ == "__main__":
    main()
