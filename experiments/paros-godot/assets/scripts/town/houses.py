"""Designs and draws the houses: which openings a wall gets, what stands on the roof.

`Town` answers questions about the neighbourhood (ground height, what a wall looks at). A house is
drawn wall by wall: each wall is one plane cut by its openings, with its own chart in the light
atlas. Nearly everything is made up, repeatably from the building's id; the footprint, the height
and the shopfronts come from the map data, and the home from its own description (home.py).
"""

import math

from shapely import STRtree, constrained_delaunay_triangles
from shapely.geometry import LineString, Point, Polygon

from . import parts
from .mesh import Chart, Dice, Frame, Mesh, standing
from .parts import paint

BURY = 0.6
STOREY = 3.05
# Palette of the walls (shared with town.gdshaderinc): index -> what it is.
WALLS = {"white": 0, "warm_white": 1, "grey_white": 2, "cream": 3, "sand": 4, "ochre": 5, "rose": 6, "render": 7, "grey_band": 8, "blue_band": 9, "stone": 10}


class Town:
    def __init__(self, world: dict, height, centre):
        self.height, self.centre = height, centre
        self.buildings = [b for b in world["buildings"] if len(b["footprint"]) >= 3]
        self.shapes = [Polygon(b["footprint"]).buffer(0) for b in self.buildings]
        self.tree = STRtree(self.shapes)
        self.paths = [(p, LineString(p["points"])) for p in world["paths"]]
        self.path_tree = STRtree([l for _, l in self.paths])

    def cover(self, x, y, me) -> float:
        """Height of the tallest other building over a point (minus infinity if none)."""
        p = Point(x, y)
        return max((self.buildings[i]["top"] for i in self.tree.query(p, "intersects") if self.buildings[i]["id"] != me), default=-math.inf)

    def street_ahead(self, p, n) -> float:
        """How far in front of the wall point p (outward direction n) a street runs; 99 if none."""
        ray = LineString([(p[0] + n[0] * 0.2, p[1] + n[1] * 0.2), (p[0] + n[0] * 14, p[1] + n[1] * 14)])
        best = 99.0
        for i in self.path_tree.query(ray, "intersects"):
            hit = self.paths[i][1].intersection(ray)
            best = min(best, hit.distance(Point(p)))
        for i in self.tree.query(ray, "intersects"):
            near = self.shapes[i].intersection(ray)
            if not near.is_empty and near.distance(Point(p)) < best - 0.3:
                return 99.0
        return best


def ccw(ring):
    area = sum(a[0] * c[1] - c[0] * a[1] for a, c in zip(ring, ring[1:] + ring[:1]))
    return ring if area > 0 else ring[::-1]


def clean(ring, least=0.12):
    """Drop repeated and nearly straight corners."""
    out = [p for k, p in enumerate(ring) if math.dist(p, ring[k - 1]) > least]

    def bend(a, b, c):
        return abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) / max(math.dist(a, c), 0.01)

    return [p for k, p in enumerate(out) if bend(out[k - 1], p, out[(k + 1) % len(out)]) > 0.02] if len(out) > 3 else out


def inset(ring, d):
    """The ring moved inwards by d with sharp corners, or nothing if it gets too small."""
    out = []
    n = len(ring)
    for k in range(n):
        a, b, c = ring[k - 1], ring[k], ring[(k + 1) % n]
        u = ((b[0] - a[0]) / math.dist(a, b), (b[1] - a[1]) / math.dist(a, b))
        v = ((c[0] - b[0]) / math.dist(b, c), (c[1] - b[1]) / math.dist(b, c))
        cross = u[0] * v[1] - u[1] * v[0]
        if abs(cross) < 0.05:
            out.append((b[0] - u[1] * d, b[1] + u[0] * d))
        else:
            t = d * (1 - (u[0] * v[0] + u[1] * v[1])) / cross
            out.append((b[0] - u[1] * d - u[0] * t, b[1] + u[0] * d - u[1] * t))
    shape = Polygon(out)
    return out if shape.is_valid and shape.area > 4 and shape.within(Polygon(ring).buffer(0.01)) else None


def flat(m: Mesh, mat, shape, z, chart, col, up=1):
    """A horizontal polygon (shapely, holes allowed) at height z."""
    f = Frame((0, 0, 0))
    for t in constrained_delaunay_triangles(shape).geoms if not shape.is_empty else ():
        m.face(mat, f, [(x, y, z) for x, y in list(t.exterior.coords)[:3]], (0, 0, up), chart, col)


# --- walls --------------------------------------------------------------------------------------


class Wall:
    """One side of a house: a frame (x along, y out, z absolute height) and its chart."""

    def __init__(self, town: Town, b: dict, a, c, top, density):
        self.a, self.c, self.length = a, c, math.dist(a, c)
        self.u = ((c[0] - a[0]) / self.length, (c[1] - a[1]) / self.length)
        self.n = (self.u[1], -self.u[0])
        self.f = Frame((a[0], a[1], 0.0), (*self.u, 0), (*self.n, 0))
        self.ground = [town.height(*a), town.height(*c)]
        self.low = min(self.ground) - BURY
        self.top = top
        # Heights up to which another house stands against this wall, sampled along it.
        steps = max(2, int(self.length / 0.6))
        self.steps = [(k + 0.5) / steps * self.length for k in range(steps)]
        self.hidden = [town.cover(*self.at(s, 0.25), b["id"]) for s in self.steps]
        self.close = [max(town.cover(*self.at(s, q), b["id"]) for q in (0.6, 1.2)) for s in self.steps]
        self.chart = Chart(self.f.p(0, 0, self.low), (*self.u, 0), (0, 0, 1), self.length, top - self.low, density)

    def at(self, s, out):
        return (self.a[0] + self.u[0] * s + self.n[0] * out, self.a[1] + self.u[1] * s + self.n[1] * out)

    def ground_at(self, s):
        return self.ground[0] + (self.ground[1] - self.ground[0]) * s / self.length

    def free(self, s0, s1, z) -> bool:
        """Whether nothing stands within 1.2 m of the wall between s0 and s1 at height z."""
        return all(h < z + 0.2 for s, h in zip(self.steps, self.close) if s0 - 0.3 <= s <= s1 + 0.3)

    def covered(self) -> float:
        return min(self.hidden)


def tone(index, z, ground, top, wear=0.3):
    """Vertex colour of a plastered surface (see parts.py)."""
    return (index / 16.0, min(max((z - ground) / 12.0, 0), 1), min(max((top - z) / 6.0, 0), 1), wear)


def draw_wall(m: Mesh, w: Wall, openings, colour, band=None, mat="TownStucco", bottom=None):
    """The wall's plane on a grid of its openings' edges (no T-junctions), then their reveals.
    `colour(s, z)` gives the vertex colour; `band` = (height, palette index) paints its foot."""
    low = max(w.low, w.covered() - 0.3) if w.covered() > w.low else w.low
    low = low if bottom is None else bottom
    if low > w.top - 0.05:
        return
    ss = sorted({0.0, w.length, *(o["s"][0] for o in openings), *(o["s"][1] for o in openings)})
    # A cut every 2.5 m keeps the vertex data (dirt near the ground) close to the slope.
    ss = sorted({*ss, *(a + (b - a) * k / math.ceil((b - a) / 2.5) for a, b in zip(ss, ss[1:]) for k in range(1, math.ceil((b - a) / 2.5)))})
    zs = {low, w.top, *(z for o in openings for z in o["z"] if low < z < w.top)}
    base = (w.ground[0] + w.ground[1]) / 2
    zs |= {z for z in (base + 0.35, base + 1.3, w.top - 0.5) if low + 0.1 < z < w.top - 0.1}
    if band:
        zs |= {base + band[0]} if low < base + band[0] < w.top else set()
    zs = sorted(zs)
    is_open = lambda s, z: any(o["s"][0] < s < o["s"][1] and o["z"][0] < z < o["z"][1] for o in openings)
    for z0, z1 in zip(zs, zs[1:]):
        if z1 - z0 < 1e-4:
            continue
        for s0, s1 in zip(ss, ss[1:]):
            if s1 - s0 < 1e-4 or is_open((s0 + s1) / 2, (z0 + z1) / 2):
                continue
            painted = band and (z0 + z1) / 2 < base + band[0]
            pts = [(s0, 0, z0), (s1, 0, z0), (s1, 0, z1), (s0, 0, z1)]
            cols = [((band[1] / 16.0, *colour(p[0], p[2])[1:]) if painted else colour(p[0], p[2])) for p in pts]
            m.face(mat, w.f, pts, (0, 1, 0), w.chart, cols)
    for o in openings:
        if o.get("bare"):
            continue
        (s0, s1), (z0, z1), d = o["s"], o["z"], o["depth"]
        for x, n in ((s0, 1), (s1, -1)):
            pts = [(x, 0, z0), (x, -d, z0), (x, -d, z1), (x, 0, z1)]
            m.face(mat, w.f, pts, (n, 0, 0), w.chart, [colour(p[0], p[2]) for p in pts])
        pts = [(s0, 0, z1), (s1, 0, z1), (s1, -d, z1), (s0, -d, z1)]
        m.face(mat, w.f, pts, (0, 0, -1), w.chart, [colour(p[0], p[2]) for p in pts])


# --- the looks of one house ---------------------------------------------------------------------


class Style:
    def __init__(self, b: dict, dice: Dice):
        self.wall = WALLS[dice.pick(["white"] * 9 + ["warm_white"] * 5 + ["grey_white"] * 3 + ["cream"] * 2 + ["sand", "ochre", "rose"])]
        self.band = (dice(0.35, 0.9), WALLS[dice.pick(["grey_band", "grey_band", "blue_band", "sand"])]) if dice.chance(0.22) else None
        self.modern = dice.chance(0.42)
        colours = ["white", "white", "brown", "grey", "blue"] if self.modern else ["blue", "blue", "blue", "sky", "brown", "oak", "green", "turquoise", "navy", "white"]
        self.joinery = dice.pick(colours)
        self.shade = dice(0.8, 1.15)
        self.window_kind = dice.pick(["roller", "roller", "plain"]) if self.modern else dice.pick(["louvre", "louvre", "louvre", "panel"])
        self.rail = dice.pick(["white", "white", "white", "black", "blue", "brown", "grey"])
        self.rail_style = dice.pick(["bars", "bars", "bars", "tubes", "solid"])
        self.wear = dice(0.1, 0.8) ** 1.3
        self.parapet = dice.pick([0.25, 0.3, 0.42, 0.42])
        self.cloth = dice.pick([(0.62, 0.56, 0.44), (0.70, 0.68, 0.62), (0.08, 0.16, 0.30), (0.35, 0.10, 0.06), (0.16, 0.24, 0.16)])

    def paint(self, rough=0.45):
        return paint(self.joinery, rough, self.shade)


def columns(w: Wall, dice: Dice, front: bool):
    """Where along the wall its openings are lined up: (centre, how important) per column."""
    room = w.length - 1.2
    if room < 0.7:
        return []
    pitch = dice(2.5, 3.3) if front else dice(3.2, 4.6)
    n = max(1, int(room / pitch))
    return [0.6 + room * (k + 0.5) / n + dice(-0.12, 0.12) for k in range(n)]


def plan_wall(w: Wall, style: Style, dice: Dice, floors, front: bool, shop):
    """The openings of one wall: dictionaries with `s`, `z`, `depth`, `kind` and what fills them."""
    out = []
    cols = columns(w, dice, front)
    door_col = dice.pick(range(len(cols))) if cols and front else None
    balcony_floor = [front and dice.chance(0.78) for _ in floors]
    for level, (z0, z1) in enumerate(floors):
        for k, s in enumerate(cols):
            deep = 0.14 if style.modern else 0.17
            ground = level == 0
            if ground and k == door_col:
                half, foot, head, kind = dice(0.45, 0.52), z0, z0 + 2.15, "door"
            elif not ground and balcony_floor[level]:
                half, foot, head, kind = dice.pick([0.45, 0.65, 0.8]), z0, z0 + 2.2, "balcony"
            elif not front and dice.chance(0.45):
                half, foot, head, kind = 0.3, z0 + 1.45, z0 + 2.1, "small"
            else:
                half, kind = dice.pick([0.45, 0.5, 0.6, 0.7]), "window"
                foot = z0 + dice.pick([0.9, 0.95, 1.0])
                head = z0 + 2.2
            head = min(head, z1 - 0.28)
            s0, s1 = s - half, s + half
            inside = s0 > 0.32 and s1 < w.length - 0.32
            on_shop = shop and ground and shop[0] - 0.3 < s1 and s0 < shop[1] + 0.3
            if not inside or head - foot < 0.4 or on_shop or not w.free(s0, s1, foot) or foot < w.ground_at(s) + (-0.3 if kind == "door" else 0.35):
                continue
            if not front and dice.chance(0.22):
                continue
            out.append({"s": (s0, s1), "z": (foot, head), "depth": deep, "kind": kind, "level": level, "seed": dice()})
    return out


def neighbours_room(o, all_open, length):
    """Free wall to the left and right of an opening at its height (for folded-back shutters)."""
    left = max([0.0] + [q["s"][1] for q in all_open if q is not o and q["s"][1] <= o["s"][0] and q["z"][0] < o["z"][1] and q["z"][1] > o["z"][0]])
    right = min([length] + [q["s"][0] for q in all_open if q is not o and q["s"][0] >= o["s"][1] and q["z"][0] < o["z"][1] and q["z"][1] > o["z"][0]])
    # Two leaves may meet in the middle between two windows.
    return ((o["s"][0] - left) * (0.5 if left > 0 else 1.0), (right - o["s"][1]) * (0.5 if right < length else 1.0))


def fill_opening(m: Mesh, w: Wall, o, style: Style, dice: Dice, all_open, fine: bool):
    """The window or door in an opening, its sill and its shutters."""
    (s0, s1), (z0, z1), d, f, ch = o["s"], o["z"], o["depth"], w.f, w.chart
    col, wide = style.paint(), s1 - s0
    marble = (0.88, 0.87, 0.84, 1.0)
    if o["kind"] == "door":
        parts.panel_door(m, f, s0, s1, z0 + 0.03, z1, -d + 0.02, ch, col, dice.chance(0.4), o["seed"])
        g = w.ground_at((s0 + s1) / 2)
        steps = max(1, math.ceil((z0 - g) / 0.18))
        for k in range(steps):
            top = z0 - k * (z0 - g) / steps + 0.03
            m.box("TownMarble", f, (s0 - 0.06, -d, g - 0.2), (s1 + 0.06, 0.05 + 0.27 * k, top), ch, marble, "yz") if k or z0 - g < 0.25 else m.box("TownMarble", f, (s0, -d, top - 0.03), (s1, 0.05, top), ch, marble, "y")
        return
    m.box("TownMarble", f, (s0 - 0.05, -d, z0 - 0.03), (s1 + 0.05, 0.045, z0 + 0.004), ch, marble, "y") if o["kind"] != "balcony" else m.box("TownMarble", f, (s0, -d, z0 - 0.02), (s1, 0.01, z0 + 0.012), ch, marble, "yz")
    glazed = paint("white", 0.35) if style.joinery in ("blue", "sky", "green", "turquoise", "navy") and dice.chance(0.5) else col
    curtain = dice.pick([0.0, 0.35, 0.6, 1.0, 1.0])
    leaves = 1 if wide < 0.95 else 2
    parts.casement(m, f, s0, s1, z0 + 0.004, z1, -d + 0.045, ch, glazed, o["seed"], curtain, leaves, 0.38 if o["kind"] == "balcony" and dice.chance(0.3) else None)
    if o["kind"] == "small":
        return
    if style.window_kind == "roller":
        parts.roller(m, f, s0, s1, z0 + 0.004, z1, -0.03, ch, paint("white" if style.joinery != "brown" else "brown", 0.45, 0.95), dice.pick([0.06, 0.2, 0.55, 0.8, 1.0]), fine)
    elif style.window_kind in ("louvre", "panel"):
        parts.shutters(m, f, s0, s1, z0 + 0.01, z1, d, ch, col, dice, fine, style.window_kind == "louvre", neighbours_room(o, all_open, w.length))


def balcony_runs(openings):
    """Balcony doors next to each other on one floor, grouped into shared balconies."""
    runs = []
    for o in sorted((o for o in openings if o["kind"] == "balcony"), key=lambda o: (o["level"], o["s"][0])):
        if runs and runs[-1][-1]["level"] == o["level"] and o["s"][0] - runs[-1][-1]["s"][1] < 1.9:
            runs[-1].append(o)
        else:
            runs.append([o])
    return runs


# --- a whole house --------------------------------------------------------------------------------


def design(town: Town, b: dict):
    """What a house looks like, before it is drawn: ring, style, floors, roof things."""
    ring = clean(ccw([tuple(p) for p in b["footprint"]]))
    dice = Dice(b["id"] % 100003 + 0.37)
    style = Style(b, dice)
    grounds = [town.height(*p) for p in ring]
    foot = max(grounds) + 0.12 if max(grounds) - min(grounds) < 1.2 else sum(grounds) / len(grounds) + 0.3
    n = max(1, round((b["top"] - foot) / STOREY))
    step = (b["top"] - foot) / n
    floors = [(foot + k * step, foot + (k + 1) * step) for k in range(n)]
    return {"ring": ring, "dice": dice, "style": style, "floors": floors, "ground": min(grounds)}


def rooftop(town: Town, b: dict, plan: dict):
    """The stair room some houses have on the roof: a footprint and a height the rules also get
    (so nobody walks through it), or nothing."""
    ring, dice = plan["ring"], Dice(b["id"] % 99991 + 0.11)
    shape = Polygon(ring)
    if b["kind"] != "House" or len(plan["floors"]) < 2 or shape.area < 70 or not dice.chance(0.45):
        return None
    k = max(range(len(ring)), key=lambda k: math.dist(ring[k], ring[(k + 1) % len(ring)]))
    a, c = ring[k], ring[(k + 1) % len(ring)]
    n = math.dist(a, c)
    u, v = ((c[0] - a[0]) / n, (c[1] - a[1]) / n), (-(c[1] - a[1]) / n, (c[0] - a[0]) / n)
    long, deep = dice(3.0, 4.2), dice(2.2, 2.8)
    for s in (n * dice(0.25, 0.5), n * 0.5, n * 0.3):
        for q in (dice(1.2, 2.6), 0.9, 2.5):
            corner = lambda i, j: (a[0] + u[0] * (s + i * long) + v[0] * (q + j * deep), a[1] + u[1] * (s + i * long) + v[1] * (q + j * deep))
            box = [corner(-0.5, 0), corner(0.5, 0), corner(0.5, 1), corner(-0.5, 1)]
            if Polygon(box).buffer(0.55).within(shape):
                return {"footprint": box, "top": b["top"] + dice(2.25, 2.5)}
    return None


def mid_opening(m: Mesh, w: Wall, o, style: Style, dice: Dice):
    """What is left of a window or door from 70 m away: a dark pane or a coloured shutter."""
    (s0, s1), (z0, z1), y, ch = o["s"], o["z"], -o["depth"] * 0.6, w.chart
    quad = lambda a, b, lo, hi, y, col: m.face("TownPaint", w.f, [(a, y, lo), (b, y, lo), (b, y, hi), (a, y, hi)], (0, 1, 0), ch, col)
    col = style.paint()
    if o["kind"] == "door":
        return quad(s0, s1, z0, z1, y, col)
    dark = (0.035, 0.04, 0.045, 0.12)
    if style.window_kind == "roller" and o["kind"] != "small":
        down = z1 - (z1 - z0) * dice.pick([0.1, 0.5, 0.8, 1.0])
        quad(s0, s1, down, z1, y, paint("white", 0.5, 0.9))
        return quad(s0, s1, z0, down, y, dark) if down > z0 + 0.05 else None
    shut = style.window_kind in ("louvre", "panel") and o["kind"] != "small"
    if shut and dice.chance(0.35):
        return quad(s0, s1, z0, z1, y, col)
    quad(s0, s1, z0, z1, y, dark)
    if shut:
        half = (s1 - s0) / 2
        quad(s0 - half, s0, z0, z1, 0.03, col)
        quad(s1, s1 + half, z0, z1, 0.03, col)


def mid_balcony(m: Mesh, w: Wall, s0, s1, z, deep, slab, style: Style):
    f, ch, col = w.f, w.chart, paint(style.rail, 0.4)
    m.box("TownStucco", f, (s0, 0, z - 0.16), (s1, deep, z), ch, slab, "y")
    if style.rail_style == "solid":
        m.box("TownStucco", f, (s0, 0, z), (s1, deep, z + 0.87), ch, slab, "yzZ")
        return
    m.box("TownPaint", f, (s0, deep - 0.05, z + 0.96), (s1, deep, z + 1.0), ch, col)
    n = max(2, round((s1 - s0) / 0.5))
    for k in range(n + 1):
        s = s0 + (s1 - s0) * k / n
        m.face("TownPaint", f, [(s - 0.015, deep - 0.02, z), (s + 0.015, deep - 0.02, z), (s + 0.015, deep - 0.02, z + 0.96), (s - 0.015, deep - 0.02, z + 0.96)], (0, 1, 0), ch, col)


def draw_house(m: Mesh, detail: Mesh | None, mid: Mesh, town: Town, b: dict, density: float, extra=None, skip_walls=(), roof=True):
    """Draw one house into `m` (its body), `detail` (everything small, for near by; nothing for a
    house that is never near) and `mid` (the same from further away)."""
    plan = design(town, b)
    ring, dice, style, floors = plan["ring"], plan["dice"], plan["style"], plan["floors"]
    fine = detail is not None
    ph = style.parapet if roof and b["kind"] == "House" else 0.0
    top = b["top"] + ph
    shops = b.get("shopfronts", [])
    ground = plan["ground"]
    colour = lambda s, z: tone(style.wall, z, ground, top, style.wear)
    walls = [Wall(town, b, a, c, top, density) for a, c in zip(ring, ring[1:] + ring[:1])]
    fronts = []
    for k, w in enumerate(walls):
        if w.length < 0.15 or k in skip_walls:
            continue
        ahead = min(town.street_ahead(w.at(w.length * q, 0), w.n) for q in (0.3, 0.5, 0.7)) if w.length > 1.5 else 99
        front = ahead < 7.5
        shop = next(((sorted(((q["a"][0] - w.a[0]) * w.u[0] + (q["a"][1] - w.a[1]) * w.u[1], (q["b"][0] - w.a[0]) * w.u[0] + (q["b"][1] - w.a[1]) * w.u[1]))) for q in shops if abs((q["a"][0] - w.a[0]) * w.n[0] + (q["a"][1] - w.a[1]) * w.n[1]) < 0.5 and abs((q["b"][0] - w.a[0]) * w.n[0] + (q["b"][1] - w.a[1]) * w.n[1]) < 0.5), None)
        openings = plan_wall(w, style, dice, floors, front, shop) if b["kind"] == "House" else []
        if shop:
            z = max(w.ground_at(max(shop[0], 0)), w.ground_at(min(shop[1], w.length)))
            s0, s1 = max(shop[0] + 0.25, 0.3), min(shop[1] - 0.25, w.length - 0.3)
            openings.append({"s": (s0, s1), "z": (z + 0.02, min(z + 2.75, floors[0][1] - 0.15)), "depth": 0.3, "kind": "shop", "level": 0, "seed": dice()})
        draw_wall(m, w, openings, colour, style.band)
        for o in openings:
            mid_opening(mid, w, o, style, Dice(o["seed"] * 97))
            if fine and o["kind"] == "shop":
                shop_glazing(detail, w, o, style, dice)
            elif fine:
                fill_opening(detail, w, o, style, dice, openings, fine)
        deep = dice(0.95, 1.35)
        for run in balcony_runs(openings):
            s0, s1 = max(0.12, run[0]["s"][0] - dice(0.35, 0.8)), min(w.length - 0.12, run[-1]["s"][1] + dice(0.35, 0.8))
            if ahead < 2.6:
                deep = min(deep, 0.9)
            z = run[0]["z"][0]
            mid_balcony(mid, w, s0, s1, z, deep, colour(0, z), style)
            if fine:
                parts.balcony(detail, w.f, s0, s1, z, deep, w.chart, colour(0, z), paint(style.rail, 0.4), style.rail_style, fine, dice())
            if fine and dice.chance(0.28) and z + 2.35 < w.top:
                parts.awning(detail, w.f, s0 + 0.05, s1 - 0.05, z + 2.38, deep + 0.25, w.chart, (*style.cloth, 1.0), (0.75, 0.73, 0.68, 1.0) if dice.chance(0.4) else None)
        if front or ahead < 14:
            fronts.append((w, openings))
        if fine and b["kind"] == "House":
            wall_clutter(detail, w, openings, style, dice, front, floors)
    if roof:
        draw_roof(m, detail, mid, town, b, plan, walls, ph, top, density, fine, extra)
    return walls, fronts


def shop_glazing(m: Mesh, w: Wall, o, style: Style, dice: Dice):
    """A shopfront: aluminium-framed glass down to a low sill, a glazed door in the middle."""
    (s0, s1), (z0, z1), d = o["s"], o["z"], o["depth"]
    col = paint(dice.pick(["white", "blue", "brown", "dark"]), 0.35)
    n = max(3, round((s1 - s0) / 1.15))
    step = (s1 - s0) / n
    m.box("TownMarble", w.f, (s0, -d, z0 - 0.3), (s1, 0.03, z0 + 0.03), w.chart, (0.85, 0.84, 0.8, 1.0), "yz")
    for k in range(n):
        a, b = s0 + k * step, s0 + (k + 1) * step
        door = k == n // 2
        foot = z0 + (0.03 if door else 0.42)
        if not door:
            m.box("TownStucco", w.f, (a, -d, z0), (b, -d + 0.14, foot), w.chart, tone(style.wall, foot, z0, w.top, style.wear), "yz")
        parts.casement(m, w.f, a, b, foot, z1 - 0.5, -d + 0.1, w.chart, col, o["seed"], 0.0, 1)
        parts.casement(m, w.f, a, b, z1 - 0.5, z1, -d + 0.1, w.chart, col, o["seed"], 0.0, 1)


def wall_clutter(m: Mesh, w: Wall, openings, style: Style, dice: Dice, front, floors):
    """What gets screwed onto a Greek wall over the years: meter, air conditioners, pipes, cables."""
    ch, f = w.chart, w.f
    taken = lambda s, r, z0, z1: any(o["s"][0] - r < s < o["s"][1] + r and o["z"][0] - 0.3 < z1 and o["z"][1] + 0.3 > z0 for o in openings)
    g = w.ground_at(w.length / 2)
    doors = [o for o in openings if o["kind"] == "door"]
    if doors:
        s1 = doors[0]["s"][1]
        s = s1 + 0.38 if s1 + 0.6 < w.length else doors[0]["s"][0] - 0.38
        if 0.2 < s < w.length - 0.2 and not taken(s, 0.17, g + 1.2, g + 1.7):
            parts.meter_box(m, f, s, w.ground_at(s) + 1.25, ch, dice())
        parts.wall_lamp(m, f, (doors[0]["s"][0] + s1) / 2, doors[0]["z"][1] + 0.22, ch)
    if w.length > 2.2 and dice.chance(0.55 if front else 0.4):
        for s in (0.22, w.length - 0.22):
            if w.free(s - 0.1, s + 0.1, w.ground_at(s) + 0.3):
                parts.downpipe(m, f, s, w.ground_at(s), w.top - style.parapet - 0.05, ch, paint("white" if dice.chance(0.6) else "grey", 0.5))
                break
    for z0, z1 in floors[1:] if front else floors:
        if dice.chance(0.33 if front else 0.4) and w.length > 2.5:
            s, z = dice(0.8, w.length - 0.8), z0 + 1.75 if z1 - z0 > 2.8 else z0 + 1.4
            if not taken(s, 0.75, z - 0.3, z + 0.7) and w.free(s - 0.5, s + 0.5, z):
                parts.aircon(m, f.at(s, 0, z), ch, dice())
    if front and w.length > 3 and w.covered() < g:
        z = g + dice(2.75, 3.15) if len(floors) > 1 else w.top - 0.55
        if z < w.top - 0.3 and not any(o["z"][1] > z - 0.1 and o["z"][0] < z + 0.1 for o in openings):
            for k in range(dice.pick([1, 2, 2, 3])):
                n = max(2, int(w.length / 1.4))
                pts = [f.p(0.02 + (w.length - 0.04) * q / (2 * n), 0.03 + 0.008 * k, z + 0.035 * k - (0.025 + 0.01 * k if q % 2 else 0)) for q in range(2 * n + 1)]
                m.tube("TownPaint", pts, 0.006 + 0.003 * (k == 0), 4, ch, paint("dark", 0.7) if k < 2 else paint("white", 0.6))


def draw_roof(m, detail, mid, town, b, plan, walls, ph, top, density, fine, extra):
    ring, dice, style = plan["ring"], Dice(b["id"] % 77773 + 0.77), plan["style"]
    shape = Polygon(ring).buffer(0)
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    chart = Chart((min(xs), min(ys), 0), (1, 0, 0), (0, 1, 0), max(xs) - min(xs), max(ys) - min(ys), density * 0.7)
    inner = inset(ring, 0.18) if ph else None
    colour = lambda z: tone(style.wall, z, plan["ground"], top, style.wear)
    deck = dice.pick([0, 0, 1, 2, 2, 7])
    if inner:
        n = len(ring)
        f = Frame((0, 0, 0))
        for k in range(n):
            j = (k + 1) % n
            a, c, p, q = ring[k], ring[j], inner[k], inner[j]
            m.face("TownStucco", f, [(*a, top), (*c, top), (*q, top), (*p, top)], (0, 0, 1), chart, colour(top))
            nx, ny = -(c[1] - a[1]), c[0] - a[0]
            r = math.hypot(nx, ny)
            m.face("TownStucco", f, [(*p, b["top"]), (*q, b["top"]), (*q, top), (*p, top)], (nx / r, ny / r, 0), chart, [colour(b["top"]), colour(b["top"]), colour(top), colour(top)], [(0, 0), (math.dist(p, q), 0), (math.dist(p, q), ph), (0, ph)])
        flat(m, "TownRoof", Polygon(inner), b["top"], chart, tone(deck, b["top"], plan["ground"], top, style.wear))
    else:
        flat(m, "TownRoof", shape, top, chart, tone(deck, top, plan["ground"], top, style.wear))
    if b["kind"] != "House":
        return
    z = b["top"]
    taken = []
    if extra:
        box = [tuple(p) for p in extra["footprint"]]
        taken.append(Polygon(box).buffer(0.4))
        for a, c in zip(box, box[1:] + box[:1]):
            w = Wall.__new__(Wall)
            n = math.dist(a, c)
            w.a, w.c, w.length, w.u = a, c, n, ((c[0] - a[0]) / n, (c[1] - a[1]) / n)
            w.n = (w.u[1], -w.u[0])
            w.f = Frame((*a, 0.0), (*w.u, 0), (*w.n, 0))
            w.ground, w.low, w.top, w.steps, w.hidden, w.close = [z, z], z, extra["top"], [0.1], [-99], [-99]
            w.chart = Chart((*a, z), (*w.u, 0), (0, 0, 1), n, extra["top"] - z, density * 0.7)
            door = [{"s": (n / 2 - 0.42, n / 2 + 0.42), "z": (z + 0.08, z + 2.02), "depth": 0.1, "kind": "door", "level": 0, "seed": dice()}] if a == box[1] else []
            draw_wall(m, w, door, lambda s, q: tone(style.wall, q, z - 2, extra["top"], style.wear), bottom=z)
            for o in door if fine else ():
                parts.panel_door(detail, w.f, *o["s"], o["z"][0], o["z"][1], -0.06, w.chart, paint("grey" if dice.chance(0.4) else "white", 0.5))
        top_chart = Chart((min(p[0] for p in box) - 0.15, min(p[1] for p in box) - 0.15, 0), (1, 0, 0), (0, 1, 0), max(p[0] for p in box) - min(p[0] for p in box) + 0.3, max(p[1] for p in box) - min(p[1] for p in box) + 0.3, density * 0.4)
        slab = Polygon(box).buffer(0.13, join_style="mitre")
        flat(m, "TownRoof", slab, extra["top"] + 0.12, top_chart, tone(deck, extra["top"], z, extra["top"] + 0.1, style.wear))
        flat(m, "TownStucco", slab, extra["top"], top_chart, tone(style.wall, extra["top"], z, extra["top"], style.wear), -1)
        rim = ccw(list(slab.exterior.coords)[:-1])
        for a, c in zip(rim, rim[1:] + rim[:1]):
            n = math.dist(a, c)
            m.face("TownStucco", Frame((*a, 0), ((c[0] - a[0]) / n, (c[1] - a[1]) / n, 0), ((c[1] - a[1]) / n, -(c[0] - a[0]) / n, 0)), [(0, 0, extra["top"]), (n, 0, extra["top"]), (n, 0, extra["top"] + 0.12), (0, 0, extra["top"] + 0.12)], (0, 1, 0), top_chart, tone(style.wall, extra["top"], z, extra["top"], style.wear))

    def spot(r):
        """A free place on the roof for something of radius r."""
        x0, y0, x1, y1 = shape.bounds
        for _ in range(12):
            p = Point(dice(x0, x1), dice(y0, y1))
            if p.buffer(r + 0.25).within(shape) and not any(q.intersects(p.buffer(r)) for q in taken):
                taken.append(p.buffer(r))
                return p.x, p.y
        return None

    def put(chance, r, draw):
        if dice.chance(chance):
            p = spot(r)
            if p:
                draw(standing(p[0], p[1], z))

    detail_chart = chart
    def heater(f):
        f, seed = f.turned(dice(-0.25, 0.25)), dice()
        w = 0.5 if seed < 0.45 else 1.02
        mid.face("TownPaint", f, [(-w, -1.0, 0.18), (w, -1.0, 0.18), (w, 0.55, 1.42), (-w, 0.55, 1.42)], (0, -0.6, 0.8), detail_chart, (0.012, 0.016, 0.032, 0.12))
        mid.box("TownPaint", f, (-w, 0.4, 1.2), (w, 0.86, 1.66), detail_chart, paint("white", 0.4))
        if fine:
            parts.solar_heater(detail, f, detail_chart, seed)

    put(0.55, 1.25, heater)
    if not fine:
        return
    put(0.6, 0.35, lambda f: parts.antenna(detail, f, dice(1.8, 3.2), detail_chart, dice()))
    put(0.35, 0.5, lambda f: parts.dish(detail, f, detail_chart, dice()))
    put(0.16, 0.6, lambda f: parts.water_tank(detail, f, detail_chart, dice()))
    put(0.3, 0.4, lambda f: parts.chimney(detail, f, dice(0.7, 1.2), detail_chart, colour(z + 1)))
    put(0.3, 0.6, lambda f: parts.aircon(detail, f.turned(dice(0, 6.28)), detail_chart, dice()))
    if dice.chance(0.14):
        for p in inner or ():
            parts.rebar(detail, standing(p[0], p[1], top - 0.02), detail_chart, dice())
