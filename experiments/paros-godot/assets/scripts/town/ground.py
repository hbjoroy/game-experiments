"""The ground of the focus area: land and quay geometry, and the maps that say what lies where.

The land follows the rules' elevation grid exactly enough to walk on (a 2 m grid of the same
bilinear surface), ends on the surveyed quay lines and leaves out what stands under the houses.
What it is made of is painted into two control maps over the whole window (see `LAYERS`), whose
soft edges the ground shader sharpens with the height of the scanned surfaces.
"""

import base64
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely import constrained_delaunay_triangles
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

from .mesh import Chart, Dice, Frame, Mesh

WINDOW = (225.0, -15.0, 575.0, 335.0)  # west, south, east, north
PIXELS = 2048
SEA = 0.0
BED = -2.6
# Channel order of ground_a.webp and ground_b.webp; where all are 0 it is old concrete.
LAYERS = ["asphalt", "concrete", "quay", "crazy", "tiles", "dirt", "gravel", "grass"]
RASTER = {1: None, 2: "quay", 3: "grass", 4: "grass", 5: "gravel", 6: "wood", 7: "gravel", 8: "dirt", 9: None, 10: "dirt"}


class Land:
    """Elevation and the 2 m terrain raster of world.json."""

    def __init__(self, world: dict):
        e, t = world["elevation"], world["terrain"]
        raw = np.frombuffer(base64.b64decode(e["data"]), "<u2").astype(float)
        self.h = (raw * e["scale"] + e["offset"]).reshape(e["rows"], e["cols"])
        self.o, self.cell = e["origin"], e["cell"]
        self.codes = np.array([[c for code, n in zip(r[::2], r[1::2]) for c in [code] * n] for r in t["runs"]], np.uint8)
        self.ro, self.rc = t["origin"], t["cell"]

    def height(self, x: float, y: float) -> float:
        cx, cy = max((x - self.o[0]) / self.cell, 0), max((y - self.o[1]) / self.cell, 0)
        c, r = min(int(cx), self.h.shape[1] - 2), min(int(cy), self.h.shape[0] - 2)
        fx, fy = min(cx - c, 1), min(cy - r, 1)
        a = self.h[r, c] + (self.h[r, c + 1] - self.h[r, c]) * fx
        b = self.h[r + 1, c] + (self.h[r + 1, c + 1] - self.h[r + 1, c]) * fx
        return float(a + (b - a) * fy)

    def code(self, x, y) -> int:
        c, r = int((x - self.ro[0]) / self.rc), int((y - self.ro[1]) / self.rc)
        return int(self.codes[r, c]) if 0 <= r < self.codes.shape[0] and 0 <= c < self.codes.shape[1] else 0

    def mask(self, codes, window) -> Polygon:
        """The cells of these kinds inside the window as one shape."""
        west, south, east, north = window
        rows = []
        for r in range(int((south - self.ro[1]) / 2) - 1, int((north - self.ro[1]) / 2) + 2):
            if not 0 <= r < self.codes.shape[0]:
                continue
            y, start = self.ro[1] + r * 2, None
            c0, c1 = max(0, int((west - self.ro[0]) / 2) - 1), min(self.codes.shape[1], int((east - self.ro[0]) / 2) + 2)
            for c in range(c0, c1 + 1):
                inside = c < c1 and self.codes[r, c] in codes
                if inside and start is None:
                    start = c
                if not inside and start is not None:
                    rows.append(box(self.ro[0] + start * 2, y, self.ro[0] + c * 2, y + 2))
                    start = None
        return unary_union(rows)


def polygons(shape):
    if shape.is_empty:
        return []
    return [g for g in (shape.geoms if hasattr(shape, "geoms") else [shape]) if g.geom_type == "Polygon" and g.area > 1e-4]


def coast(world: dict, land: Land):
    """The land inside the window (without piers) and the piers, as shapes."""
    raster = land.mask([k for k in RASTER if k != 2], WINDOW).buffer(1.6).buffer(-3.0).buffer(1.4).simplify(0.5)
    for line in world["seawalls"]:
        q = LineString(line)
        if q.distance(box(*WINDOW)) > 5:
            continue
        raster = raster.union(q.buffer(9, single_sided=True, join_style="mitre")).difference(q.buffer(-14, single_sided=True, join_style="mitre"))
    piers = unary_union([Polygon(p["shape"]["polygon"]) for p in world["piers"] if p["shape"]["kind"] == "Area" and Polygon(p["shape"]["polygon"]).intersects(box(*WINDOW))])
    shape = raster.intersection(box(*WINDOW))
    return unary_union([p for p in polygons(shape) if p.area > 60]), piers


# --- what lies where --------------------------------------------------------------------------


# Read off recent aerial images and re-drawn here; nothing of an image is stored.
PLANTERS = [(357.6, 241.6, 6.0), (369.1, 250.4, 6.0), (380.2, 259.2, 6.0), (419.5, 288.8, 7.0), (427.6, 296.6, 5.0), (331.4, 224.2, 4.5), (292.8, 202.6, 5.0), (308.5, 211.0, 5.0)]
LOT_EAST = [(403.5, 191.5), (424.0, 191.0), (450.0, 218.0), (442.5, 231.5)]
LOT_SOUTH = [(303, 146), (316, 152), (327, 157), (335, 147), (331, 131), (322, 125), (309, 124), (302, 139)]
SQUARE = [(318, 187.5), (326, 180.5), (341, 187.5), (353, 193), (362, 203), (357, 206), (344, 199), (331, 193.5)]


def zones(world: dict, land: Land, shore, piers):
    """The layers as shapes, later ones on top of earlier ones."""
    win = box(*WINDOW)
    of = lambda name: land.mask([k for k, v in RASTER.items() if v == name], WINDOW).buffer(2.5).buffer(-4.5).buffer(2.2)
    paths = [(p, LineString(p["points"])) for p in world["paths"]]
    near = [(p, l) for p, l in paths if l.distance(win) < 5]
    road = next(l for p, l in near if p["id"] == 30773333)
    quays = [LineString(q) for q in world["seawalls"] if LineString(q).distance(win) < 5]
    street = lambda surface: unary_union([l.buffer(p["width"] / 2 + 0.35, cap_style="round") for p, l in near if p["surface"] == surface])
    seafront = unary_union([q.buffer(26, single_sided=True) for q in quays]).intersection(road.buffer(60)).difference(road.buffer(4.0))
    # Which side of the road is the sea's: the one nearer to a quay.
    here = road.interpolate(road.project(Point(380, 230)))
    ahead = road.interpolate(road.project(here) + 1)
    to_left = Point(here.x - 8 * (ahead.y - here.y), here.y + 8 * (ahead.x - here.x))
    left = min(q.distance(to_left) for q in quays) < min(q.distance(here) for q in quays)
    north = road.buffer(34 if left else -34, single_sided=True)
    side = lambda d: road.buffer(d if left else -d, single_sided=True)
    stretch = box(280, 165, 420, 285)
    seaward, landward = side(8.8).intersection(stretch), side(-8.4).intersection(stretch)
    parking = seaward.union(landward)
    walk = side(-5.0).difference(side(-3.15)).difference(parking.buffer(0.2)).difference(street("Concrete").buffer(1.0)).difference(Polygon(SQUARE).buffer(1))
    quay_band = seafront.intersection(north).difference(parking)
    layers = [
        ("grass", of("grass")), ("gravel", of("gravel")), ("dirt", of("dirt")),
        ("gravel", Polygon(LOT_SOUTH)), ("dirt", Polygon(LOT_EAST).buffer(1.5)),
        ("quay", quay_band.union(piers)),
        ("concrete", street("Concrete")), ("tiles", walk), ("concrete", seaward), ("asphalt", landward.union(street("Asphalt")).union(road.buffer(3.6))),
        ("crazy", Polygon(SQUARE)),
    ]
    return {"layers": [(n, s.intersection(win)) for n, s in layers], "walk": walk.intersection(win), "road": road, "parking": parking, "quays": quays}


def to_pixels(ring):
    west, south, east, north = WINDOW
    k = PIXELS / (east - west)
    return [((x - west) * k, (north - y) * k) for x, y in ring]


def draw(image: Image.Image, shape, value):
    """Fills the shape; big polygons first, so one that lies in another's hole is not erased."""
    d = ImageDraw.Draw(image)
    for p in sorted(polygons(shape), key=lambda p: -Polygon(p.exterior).area):
        d.polygon(to_pixels(p.exterior.coords), fill=value)
        for hole in p.interiors:
            d.polygon(to_pixels(hole.coords), fill=0)


def noise(size, cells, seed, octaves=4):
    rng = np.random.default_rng(seed)
    out, weight = np.zeros((size, size)), 0
    for o in range(octaves):
        n = min(size, cells * 2**o)
        tile = Image.fromarray((rng.random((n, n)) * 255).astype(np.uint8)).resize((size, size), Image.BICUBIC)
        out += np.asarray(tile, float) / 255 / 2**o
        weight += 1 / 2**o
    out /= weight
    return (out - out.min()) / (out.max() - out.min())


def paint_maps(world: dict, z: dict, built, folder):
    """Writes ground_a, ground_b (layer weights) and ground_wear."""
    maps = {n: np.zeros((PIXELS, PIXELS), np.float32) for n in LAYERS}
    for name, shape in z["layers"]:
        m = Image.new("L", (PIXELS, PIXELS))
        draw(m, shape, 255)
        w = np.asarray(m.filter(ImageFilter.GaussianBlur(1.6)), np.float32) / 255
        for n in LAYERS:
            maps[n] *= 1 - w
        maps[name] += w
    to8 = lambda a: np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)
    for k, file in enumerate(("ground_a", "ground_b")):
        Image.fromarray(np.stack([to8(maps[n]) for n in LAYERS[k * 4 : k * 4 + 4]], 2), "RGBA").save(folder / f"{file}.png")

    wear = 0.6 * noise(PIXELS, 24, 1) + 0.4 * noise(PIXELS, 160, 2, 3)
    # Repairs: rectangles of newer asphalt or concrete where pipes were laid.
    dice = Dice(5.3)
    patch = Image.new("L", (PIXELS, PIXELS), 128)
    d = ImageDraw.Draw(patch)
    for p in world["paths"]:
        line = LineString(p["points"])
        if line.distance(box(*WINDOW)) > 1:
            continue
        s = 0.0
        while s < line.length:
            s += dice(6, 26)
            long, wide = dice(0.8, 9) if dice.chance(0.6) else dice(8, 22), dice(0.5, 1.4)
            a, b = line.interpolate(s), line.interpolate(s + 0.5)
            n = math.dist((a.x, a.y), (b.x, b.y)) or 1
            u, off = ((b.x - a.x) / n, (b.y - a.y) / n), dice(-1, 1) * (p["width"] / 2 - 0.7)
            if dice.chance(0.3):
                long, wide = wide, long * 0.4 + 1
            o = (a.x - u[1] * off, a.y + u[0] * off)
            quad = [(o[0] + u[0] * i * long / 2 - u[1] * j * wide / 2, o[1] + u[1] * i * long / 2 + u[0] * j * wide / 2) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            d.polygon(to_pixels(quad), fill=int(dice.pick([dice(40, 90), dice(160, 220)])))
    # Dirt gathers along walls and kerbs.
    walls = Image.new("L", (PIXELS, PIXELS))
    draw(walls, built, 255)
    edge = np.asarray(walls.filter(ImageFilter.GaussianBlur(4)), float) / 255
    stains = Image.new("L", (PIXELS, PIXELS))
    d = ImageDraw.Draw(stains)
    for v in world["vehicles"]:
        for _ in range(3):
            x, y = v["pos"][0] + dice(-1.4, 1.4), v["pos"][1] + dice(-1.4, 1.4)
            if WINDOW[0] < x < WINDOW[2] and WINDOW[1] < y < WINDOW[3]:
                r = dice(0.06, 0.4)
                d.ellipse([*to_pixels([(x - r, y + r)])[0], *to_pixels([(x + r, y - r * dice(0.6, 1))])[0]], fill=int(dice(90, 230)))
    wet = Image.new("L", (PIXELS, PIXELS))
    for q in z["quays"]:
        draw(wet, q.buffer(0.9), 255)
    out = np.stack([to8(wear), np.asarray(patch.filter(ImageFilter.GaussianBlur(0.5))), to8(np.clip(edge * 2.2, 0, 1)), np.maximum(np.asarray(stains.filter(ImageFilter.GaussianBlur(1.2))), (np.asarray(wet.filter(ImageFilter.GaussianBlur(3))) * 0.0).astype(np.uint8))], 2)
    Image.fromarray(out, "RGBA").save(folder / "ground_wear.webp", quality=92, exact=True)


# --- geometry ---------------------------------------------------------------------------------


def smooth_normal(land: Land, x, y, d=1.5):
    gx = (land.height(x + d, y) - land.height(x - d, y)) / (2 * d)
    gy = (land.height(x, y + d) - land.height(x, y - d)) / (2 * d)
    n = math.sqrt(gx * gx + gy * gy + 1)
    return (-gx / n, -gy / n, 1 / n)


def grid_mesh(m: Mesh, mat, shape, height, chart, cell=2.0, col=(1, 1, 1, 1), normal=None):
    """A shape draped over height(x, y), cut on a square grid; UVs are metres from the window's corner."""
    west, south = WINDOW[0], WINDOW[1]
    ready = prep(shape)
    flat = lambda x, y: (0.0, 0.0, 1.0)
    normal = normal or flat
    x0, y0, x1, y1 = shape.bounds
    f = lambda v, o: math.floor((v - o) / cell)

    def put(ring):
        pts = [(x, y, height(x, y)) for x, y in ring]
        m.poly(mat, pts, [normal(x, y) for x, y in ring], [(x - west, y - south) for x, y in ring], chart, col)

    for i in range(f(x0, west), f(x1, west) + 1):
        for j in range(f(y0, south), f(y1, south) + 1):
            a, b = west + i * cell, south + j * cell
            tile = box(a, b, a + cell, b + cell)
            if ready.contains(tile):
                put([(a, b), (a + cell, b), (a + cell, b + cell), (a, b + cell)])
            elif ready.intersects(tile):
                for p in polygons(shape.intersection(tile)):
                    for t in constrained_delaunay_triangles(p).geoms:
                        ring = list(t.exterior.coords)[:3]
                        area = (ring[1][0] - ring[0][0]) * (ring[2][1] - ring[0][1]) - (ring[1][1] - ring[0][1]) * (ring[2][0] - ring[0][0])
                        put(ring if area > 0 else ring[::-1])


def drop(m: Mesh, mat, line, top, bottom, density, col=(1, 1, 1, 1), closed=False):
    """A vertical wall along a line, facing right of its direction, from top(x, y) down to bottom."""
    pts = [tuple(p) for p in line]
    along = 0.0
    for a, c in zip(pts, pts[1:] + (pts[:1] if closed else [])):
        n = math.dist(a, c)
        if n < 0.02:
            continue
        u = ((c[0] - a[0]) / n, (c[1] - a[1]) / n, 0)
        f = Frame((a[0], a[1], 0), u, (u[1], -u[0], 0))
        chart = Chart((a[0], a[1], bottom), u, (0, 0, 1), n, max(top(*a), top(*c)) - bottom, density)
        k = max(1, round(n / 3))
        for q in range(k):
            s0, s1 = n * q / k, n * (q + 1) / k
            z0, z1 = top(a[0] + u[0] * s0, a[1] + u[1] * s0), top(a[0] + u[0] * s1, a[1] + u[1] * s1)
            m.face(mat, f, [(s0, 0, bottom), (s1, 0, bottom), (s1, 0, z1), (s0, 0, z0)], (0, 1, 0), chart, col, [(along + s0, bottom), (along + s1, bottom), (along + s1, z1), (along + s0, z0)])
        along += n


def strip(m: Mesh, mat, a, c, width, height, chart, col=(1, 1, 1, 1), lift=0.006):
    """A painted line on the ground from a to c."""
    n = math.dist(a, c)
    if n < 0.05:
        return
    u = ((c[0] - a[0]) / n, (c[1] - a[1]) / n)
    v = (-u[1] * width / 2, u[0] * width / 2)
    k = max(1, round(n / 2))
    for q in range(k):
        s0, s1 = n * q / k, n * (q + 1) / k
        pts = [(a[0] + u[0] * s0 - v[0], a[1] + u[1] * s0 - v[1]), (a[0] + u[0] * s1 - v[0], a[1] + u[1] * s1 - v[1]), (a[0] + u[0] * s1 + v[0], a[1] + u[1] * s1 + v[1]), (a[0] + u[0] * s0 + v[0], a[1] + u[1] * s0 + v[1])]
        m.poly(mat, [(*p, height(*p) + lift) for p in pts], (0.0, 0.0, 1.0), [(s0, 0), (s1, 0), (s1, width), (s0, width)], chart, col)


def bays(world: dict):
    """Lines between parked cars: where two cars in a row stand side by side."""
    cars = [v for v in world["vehicles"] if v["kind"] in ("Car", "Van")]
    out = []
    for a, b in zip(cars, cars[1:]):
        gap = math.dist(a["pos"], b["pos"])
        if a["heading"] != b["heading"] or not 2.0 < gap < 4.4:
            continue
        x, y = (a["pos"][0] + b["pos"][0]) / 2, (a["pos"][1] + b["pos"][1]) / 2
        u = (math.cos(a["heading"]), math.sin(a["heading"]))
        out.append(((x - u[0] * 2.5, y - u[1] * 2.5), (x + u[0] * 2.5, y + u[1] * 2.5)))
    return out


KERB = 0.11


def build(world: dict, land: Land, built, charts, density=4.0):
    """All ground geometry: returns {'ground': Mesh, 'quay': Mesh}, the zones and the shapes."""
    shore, piers = coast(world, land)
    z = zones(world, land, shore, piers)
    ground, quay = Mesh(charts), Mesh(charts)
    west, south, east, north = WINDOW
    chart = Chart((west, south, 0), (1, 0, 0), (0, 1, 0), east - west, north - south, density)
    normal = lambda x, y: smooth_normal(land, x, y)
    walk = z["walk"].difference(built)
    open_land = shore.difference(built)
    grid_mesh(ground, "TownGround", open_land.difference(walk), land.height, chart, 2.0, normal=normal)
    raised = lambda x, y: land.height(x, y) + KERB
    grid_mesh(ground, "TownGround", walk, raised, chart, 2.0, normal=normal)
    # Kerbs: pale stone edges round the pavement, a hand's breadth wide.
    for p in polygons(walk):
        for ring in [p.exterior, *p.interiors]:
            pts = list(ring.coords)
            drop(ground, "TownKerb", pts if ring.is_ccw else pts[::-1], raised, -0.4, 1.0)
    rim = walk.difference(walk.buffer(-0.16))
    grid_mesh(ground, "TownKerb", rim, lambda x, y: raised(x, y) + 0.004, chart, 2.0, normal=normal)
    # Everything beyond the window's own shore falls to the sea bed.
    for p in polygons(shore):
        for ring in [p.exterior, *p.interiors]:
            pts = list(ring.coords)
            drop(quay, "TownQuayWall", pts if ring.is_ccw else pts[::-1], land.height, BED - 0.5, 3.0)
    deck = lambda x, y: land.height(x, y)
    for p in polygons(piers):
        grid_mesh(ground, "TownGround", p.difference(shore), deck, chart, 2.0, normal=normal)
        pts = list(p.exterior.coords)
        drop(quay, "TownQuayWall", pts if p.exterior.is_ccw else pts[::-1], deck, BED - 0.5, 3.0)
    # A pale coping along the quays.
    edges = [q.buffer(0.45, single_sided=True, join_style="mitre") for q in z["quays"]] + [p.difference(p.buffer(-0.45)) for p in polygons(piers)]
    for e in edges:
        grid_mesh(ground, "TownKerb", e.intersection(shore.union(piers)), lambda x, y: land.height(x, y) + 0.03, chart, 2.0, normal=normal)
    # Lines: the road's edges and middle, and the parking bays.
    road = z["road"].intersection(box(*WINDOW))
    lines = road.geoms if hasattr(road, "geoms") else [road]
    for l in lines:
        for offset, dash, width in ((2.85, None, 0.12), (-2.85, None, 0.12)):
            o = l.offset_curve(offset).simplify(0.02)
            for part in o.geoms if hasattr(o, "geoms") else [o]:
                pts = list(part.coords)
                for a, c in zip(pts, pts[1:]):
                    strip(ground, "TownLine", a, c, width, land.height, chart)
        s = 0.0
        while s < l.length:
            a, c = l.interpolate(s), l.interpolate(min(s + 2.5, l.length))
            strip(ground, "TownLine", (a.x, a.y), (c.x, c.y), 0.12, land.height, chart)
            s += 6.0
    for a, c in bays(world):
        if box(*WINDOW).contains(Point(a)) and land.code(*a) and not Polygon(LOT_EAST).buffer(4).contains(Point(a)) and not Polygon(LOT_SOUTH).buffer(4).contains(Point(a)):
            strip(ground, "TownLine", a, c, 0.1, land.height, chart)
    return {"ground": ground, "quay": quay}, z, {"shore": shore, "piers": piers, "chart": chart, "walk": walk}


# --- beyond the window --------------------------------------------------------------------------

# Linear colours of the land seen from afar, by raster code.
FAR_COLOURS = {1: (0.30, 0.28, 0.25), 2: (0.36, 0.34, 0.30), 3: (0.27, 0.22, 0.13), 4: (0.25, 0.205, 0.115), 5: (0.45, 0.37, 0.26), 6: (0.10, 0.105, 0.048), 7: (0.32, 0.28, 0.23), 8: (0.255, 0.20, 0.14), 9: (0.34, 0.31, 0.27), 10: (0.155, 0.145, 0.075)}


def surroundings(m: Mesh, land: Land, sky: Chart, cell=8.0):
    """The rest of the mapped town's ground, coarse, coloured by what the map says lies there."""
    x0, y0 = land.ro
    x1, y1 = x0 + land.codes.shape[1] * 2, y0 + land.codes.shape[0] * 2
    west, south, east, north = WINDOW
    colour = lambda x, y: (*FAR_COLOURS.get(land.code(x, y), (0.3, 0.28, 0.25)), 1.0)
    for i in range(int((x1 - x0) / cell)):
        for j in range(int((y1 - y0) / cell)):
            a, b = x0 + i * cell, y0 + j * cell
            if a + cell > west and a < east and b + cell > south and b < north:
                continue
            ring = [(a, b), (a + cell, b), (a + cell, b + cell), (a, b + cell)]
            wet = [land.code(x, y) == 0 for x, y in ring]
            if all(wet):
                continue
            pts = [(x, y, -1.2 if w else land.height(x, y) - 0.05) for (x, y), w in zip(ring, wet)]
            dry = next(p for p, w in zip(ring, wet) if not w)
            m.poly("TownLand", pts, [smooth_normal(land, x, y, 6) for x, y in ring], [(x - x0, y - y0) for x, y in ring], sky, [colour(*(dry if w else p)) for p, w in zip(ring, wet)])
    # The strip between the window's edge and the first whole cells.
    k0, k1 = math.floor((west - x0) / cell) * cell + x0, math.ceil((east - x0) / cell) * cell + x0
    r0, r1 = math.floor((south - y0) / cell) * cell + y0, math.ceil((north - y0) / cell) * cell + y0
    for lo, hi, la, lb in ((k0, west, r0, r1), (east, min(k1, x1), r0, r1)):
        for j in range(int((lb - la) / cell)):
            b = la + j * cell
            ring = [(lo, b), (hi, b), (hi, b + cell), (lo, b + cell)]
            if hi > lo and any(land.code(x, y) for x, y in ring):
                m.poly("TownLand", [(x, y, land.height(x, y) - 0.02 if land.code(x, y) else -1.2) for x, y in ring], (0.0, 0.0, 1.0), [(x - x0, y - y0) for x, y in ring], sky, [colour(x, y) for x, y in ring])
    for lo, hi in ((r0, south), (north, min(r1, y1))):
        for i in range(int((k1 - k0) / cell)):
            a = k0 + i * cell
            ring = [(a, lo), (a + cell, lo), (a + cell, hi), (a, hi)]
            if hi > lo and any(land.code(x, y) for x, y in ring):
                m.poly("TownLand", [(x, y, land.height(x, y) - 0.02 if land.code(x, y) else -1.2) for x, y in ring], (0.0, 0.0, 1.0), [(x - x0, y - y0) for x, y in ring], sky, [colour(x, y) for x, y in ring])


def hills(m: Mesh, land: Land, sky: Chart, folder):
    """The island round the town out to 6 km from the 64 m elevation grid (assets/source/dem)."""
    import json

    info = json.loads((folder / "backdrop.json").read_text())
    rgb = np.asarray(Image.open(folder / "backdrop.png").convert("RGB")).astype(float)
    h = rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768
    if info.get("rows_from", "north") == "north":
        h = h[::-1]
    cell, (x0, y0) = info["cell"], info["origin"]
    lx0, ly0 = land.ro
    lx1, ly1 = lx0 + land.codes.shape[1] * 2, ly0 + land.codes.shape[0] * 2
    rows, cols = h.shape
    gx, gy = np.gradient(h, cell, axis=1), np.gradient(h, cell, axis=0)
    rng = np.random.default_rng(3)
    speck = rng.random(h.shape)
    low, scrub, rock, ochre, dark = (np.array(c) for c in ((0.225, 0.185, 0.095), (0.235, 0.190, 0.115), (0.255, 0.225, 0.180), (0.36, 0.25, 0.14), (0.095, 0.095, 0.045)))

    def colour(r, c):
        z, steep = h[r, c], math.hypot(gx[r, c], gy[r, c])
        t = low + (scrub - low) * min(max((z - 30) / 60, 0), 1) if z < 110 else scrub + (rock - scrub) * min((z - 110) / 260, 1)
        t = t + ((ochre if z < 60 else rock) - t) * min(max((steep - 0.4) / 0.4, 0), 1) * 0.8
        t = t + (dark - t) * (0.5 if speck[r, c] < 0.3 and z < 300 else 0.0)
        return (*(t * (0.85 + 0.3 * speck[r, c])), 1.0)

    def normal(r, c):
        n = math.sqrt(gx[r, c] ** 2 + gy[r, c] ** 2 + 1)
        return (-gx[r, c] / n, -gy[r, c] / n, 1 / n)

    covered = lambda x, y: lx0 + 4 < x < lx1 - 4 and ly0 + 4 < y < ly1 - 4
    for r in range(rows - 1):
        for c in range(cols - 1):
            q = [(r, c), (r, c + 1), (r + 1, c + 1), (r + 1, c)]
            at = [(x0 + b * cell, y0 + a * cell) for a, b in q]
            if max(h[a, b] for a, b in q) < 0.8 or all(covered(*p) for p in at):
                continue
            pts = [(x, y, -6.0 if h[a, b] < 0.8 else h[a, b] - (5.0 if covered(x, y) else 0.6)) for (x, y), (a, b) in zip(at, q)]
            m.poly("TownLand", pts, [normal(a, b) for a, b in q], at, sky, [colour(a, b) for a, b in q])


# --- the breakwater ---------------------------------------------------------------------------------

# The mole's seaward edge and on past its head, where the stones go on without it (aerial photo, 2024).
BANK = [(236.0, 217.2), (249.05, 225.98), (319.69, 274.63), (329.0, 283.5), (337.0, 294.0)]


def _ball(times: int):
    """An icosahedron with its faces split: 162 directions and 320 triangles after two times."""
    g = (1 + 5**0.5) / 2
    v = [(-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g), (0, -1, -g), (0, 1, -g), (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1)]
    v = [np.array(p) / np.linalg.norm(p) for p in v]
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    for _ in range(times):
        middle, cut = {}, []

        def mid(a, b):
            key = (min(a, b), max(a, b))
            if key not in middle:
                q = v[a] + v[b]
                middle[key] = len(v)
                v.append(q / np.linalg.norm(q))
            return middle[key]

        for a, b, c in f:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            cut += [(a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca)]
        f = cut
    return np.array(v), f


def boulders(m: Mesh, sky: Chart):
    """Quarried blocks heaped against the mole: each is a ball cut flat by a dozen planes."""
    rng = np.random.default_rng(7)
    fine, coarse = _ball(2), _ball(1)
    line = LineString(BANK)
    placed = []
    for _ in range(9000):
        s, out = rng.uniform(0, line.length), rng.beta(1.1, 1.3) * 8.0 - 0.3
        r = rng.uniform(0.55, 1.05) * (1.0 + 0.25 * (out > 3))
        a, b = line.interpolate(s), line.interpolate(min(s + 0.5, line.length))
        d = math.hypot(b.x - a.x, b.y - a.y) or 1.0
        nx, ny = -(b.y - a.y) / d, (b.x - a.x) / d  # to the left of the line: the open sea
        past = max(0.0, s - 101.5)  # beyond the head the heap has two sides
        x, y = a.x + nx * (out - min(past, 9) * 0.32), a.y + ny * (out - min(past, 9) * 0.32)
        crest = 1.05 - 0.03 * past
        z = crest - abs(out - 0.8 - (0.3 * min(past, 9))) * 0.36 + rng.uniform(-0.15, 0.25)
        if z > -1.3 and all((x - q[0]) ** 2 + (y - q[1]) ** 2 > (0.62 * (r + q[3])) ** 2 for q in placed):
            placed.append((x, y, z - 0.35 * r, r))
    for x, y, z, r in placed:
        # Those along the mole are walked past, those behind them only seen.
        ball, faces = fine if line.distance(Point(x, y)) < 2.6 else coarse
        n = rng.normal(size=(13, 3))
        n /= np.linalg.norm(n, axis=1, keepdims=True)
        d = rng.uniform(0.62, 1.0, 13)
        along = np.maximum(ball @ n.T, 1e-3)
        reach = np.minimum((d / along).min(1), 1.15)
        flat = n[(d / along).argmin(1)]
        stretch = np.array([rng.uniform(0.85, 1.35), rng.uniform(0.75, 1.1), rng.uniform(0.7, 0.95)])
        q = ball * reach[:, None] * stretch * r
        bend = flat / stretch
        bend = bend / np.linalg.norm(bend, axis=1, keepdims=True) * 0.8 + ball * 0.2
        t = rng.uniform(0, 2 * math.pi)
        c, w = math.cos(t), math.sin(t)
        turn = np.array([[c, -w, 0], [w, c, 0], [0, 0, 1]])
        q, bend = q @ turn.T + (x, y, z), bend @ turn.T
        bend /= np.linalg.norm(bend, axis=1, keepdims=True)
        tone = rng.uniform(0.80, 1.12) * np.array([1.0, rng.uniform(0.95, 0.99), rng.uniform(0.86, 0.95)])
        # Deep in the heap it is dark: alpha tells the shader how open each point lies.
        open_ = np.clip((q[:, 2] - z) / r * 0.45 + 0.62, 0.15, 1.0)
        points, normals, shade = [tuple(p) for p in q], [tuple(p) for p in bend], [(*tone, o) for o in open_]
        for f in faces:
            if min(points[k][2] for k in f) < -1.6:
                continue
            m.poly("TownRock", [points[k] for k in f], [normals[k] for k in f], [(points[k][0], points[k][1]) for k in f], sky, [shade[k] for k in f])
    return len(placed)
