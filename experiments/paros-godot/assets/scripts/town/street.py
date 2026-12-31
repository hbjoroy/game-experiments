"""What stands in the streets: garden walls, poles and their cables, lamps, bins, the quay's
planters and bollards, the tavernas' canopies, tables and chairs, the kiosk and the signs."""

import math

from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon

from . import parts
from .ground import BED, PLANTERS
from .houses import WALLS, flat, tone
from .mesh import Chart, Dice, Frame, Mesh, standing
from .parts import paint

OLD_WOOD = (0.50, 0.46, 0.41, 1.0)


# --- single things, each at the origin of its frame ------------------------------------------------


def chair(m: Mesh, f: Frame, chart, col, seat=(0.62, 0.47, 0.26, 1.0)):
    """A taverna chair: painted ladder back, woven seat; it faces +x."""
    leg = lambda x, y, z0, z1, lean=0.0: m.tube("TownPaint", [f.p(x, y, z0), f.p(x - lean, y, z1)], 0.016, 5, chart, col, caps=True)
    for y in (-0.19, 0.19):
        leg(0.19, y, 0, 0.46)
        leg(-0.19, y, 0, 0.46)
        leg(-0.19, y, 0.46, 0.90, 0.07)
        for z in (0.16, 0.30):
            m.tube("TownPaint", [f.p(-0.19, y, z), f.p(0.19, y, z)], 0.010, 4, chart, col)
    for x in (-0.19, 0.19):
        m.tube("TownPaint", [f.p(x, -0.19, 0.22), f.p(x, 0.19, 0.22)], 0.010, 4, chart, col)
    for z in (0.60, 0.72, 0.84):
        x = -0.19 - 0.07 * (z - 0.46) / 0.44
        m.box("TownPaint", f, (x - 0.008, -0.19, z - 0.028), (x + 0.008, 0.19, z + 0.028), chart, col, "yY")
    m.box("TownReed", f, (-0.205, -0.205, 0.435), (0.205, 0.205, 0.470), chart, seat)


def table(m: Mesh, f: Frame, chart, col, cloth=None, size=0.72):
    h = size / 2
    for x in (-h + 0.05, h - 0.05):
        for y in (-h + 0.05, h - 0.05):
            m.box("TownPaint", f, (x - 0.022, y - 0.022, 0), (x + 0.022, y + 0.022, 0.70), chart, col, "zZ")
    m.box("TownPaint", f, (-h + 0.03, -h + 0.03, 0.62), (h - 0.03, h - 0.03, 0.70), chart, col, "Z")
    m.box("TownPaint", f, (-h, -h, 0.70), (h, h, 0.73), chart, col)
    if cloth:
        q = h + 0.012
        m.box("TownFabric", f, (-q, -q, 0.60), (q, q, 0.738), chart, (*cloth, 1.0), "z")
    m.cylinder("TownPaint", f.at(0.08, 0.1, 0.735), 0.024, 0, 0.09, 8, chart, (0.55, 0.54, 0.5, 0.15))


def parasol(m: Mesh, f: Frame, chart, col, reach=1.45, high=2.5):
    wood = paint("oak", 0.5)
    m.tube("TownPaint", [f.p(0, 0, 0), f.p(0, 0, high)], 0.024, 8, chart, wood)
    m.box("TownConcrete", f, (-0.25, -0.25, 0), (0.25, 0.25, 0.09), chart, (0.9, 0.0, 0.2, 0.5))
    n = 8
    rim = [(reach * math.cos(2 * math.pi * k / n), reach * math.sin(2 * math.pi * k / n)) for k in range(n + 1)]
    for a, b in zip(rim, rim[1:]):
        for up in (1, -1):
            d = 0.003 * up
            half = lambda p: (p[0] * 0.5, p[1] * 0.5, high - 0.24 + d)
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            nrm = (mid[0] * 0.35 * up, mid[1] * 0.35 * up, up)
            m.face("TownFabric", f, [half(a), half(b), (0, 0, high + d)], nrm, chart, (*col, 1))
            m.face("TownFabric", f, [(*a, high - 0.55 + d), (*b, high - 0.55 + d), half(b), half(a)], nrm, chart, (*col, 1))
        for out in (1, -1):
            m.face("TownFabric", f, [(*a, high - 0.55), (*b, high - 0.55), (b[0], b[1], high - 0.75), (a[0], a[1], high - 0.75)], ((a[0] + b[0]) * out, (a[1] + b[1]) * out, 0), chart, (*col, 1))


def lounger(m: Mesh, f: Frame, chart):
    white = paint("white", 0.5)
    m.box("TownPaint", f, (-0.95, -0.31, 0.27), (0.95, -0.27, 0.32), chart, white)
    m.box("TownPaint", f, (-0.95, 0.27, 0.27), (0.95, 0.31, 0.32), chart, white)
    for x in (-0.8, 0.45):
        for y in (-0.29, 0.29):
            m.tube("TownPaint", [f.p(x, y, 0), f.p(x, y, 0.27)], 0.018, 6, chart, white)
    cloth = (0.72, 0.70, 0.63, 1)
    m.box("TownFabric", f, (-0.95, -0.27, 0.31), (0.35, 0.27, 0.36), chart, cloth)
    back = f.at(0.35, 0, 0.33).turned(-0.65, "y")
    m.box("TownFabric", back, (0, -0.27, -0.02), (0.68, 0.27, 0.03), chart, cloth)


def wheelie_bin(m: Mesh, f: Frame, chart, col, big=True):
    """A communal bin on wheels (1100 litres) or a small one; its front is +x."""
    w, d, h = (0.66, 0.50, 1.15) if big else (0.28, 0.28, 0.92)
    lo, hi = 0.18, h
    a = [(-d * 0.86, -w * 0.93), (d * 0.86, -w * 0.93), (d * 0.86, w * 0.93), (-d * 0.86, w * 0.93)]
    b = [(-d, -w), (d, -w), (d, w), (-d, w)]
    for k in range(4):
        j = (k + 1) % 4
        n = ((a[k][1] - a[j][1]) * -1, (a[k][0] - a[j][0]), -0.08)
        m.face("TownPaint", f, [(*a[k], lo), (*a[j], lo), (*b[j], hi), (*b[k], hi)], n, chart, col)
    m.box("TownPaint", f, (-d - 0.04, -w - 0.04, h - 0.07), (d + 0.04, w + 0.04, h), chart, col, "Z")
    dark = (col[0] * 0.8, col[1] * 0.8, col[2] * 0.8, 0.5)
    arc = [(-d - 0.03 + (2 * d + 0.06) * k / 8, h + 0.02 + (0.22 if big else 0.06) * math.sin(math.pi * k / 8) ** 0.7) for k in range(9)]
    for (x0, z0), (x1, z1) in zip(arc, arc[1:]):
        m.face("TownPaint", f, [(x0, -w - 0.03, z0), (x1, -w - 0.03, z1), (x1, w + 0.03, z1), (x0, w + 0.03, z0)], (z0 - z1, 0, x1 - x0), chart, dark)
        for s in (-1, 1):
            m.face("TownPaint", f, [(x0, s * (w + 0.03), h - 0.02), (x1, s * (w + 0.03), h - 0.02), (x1, s * (w + 0.03), z1), (x0, s * (w + 0.03), z0)], (0, s, 0), chart, dark)
    black = paint("dark", 0.8)
    for x in (-d * 0.7, d * 0.7):
        for y in (-w * 0.75, w * 0.75):
            m.tube("TownPaint", [f.p(x, y - 0.025, 0.09), f.p(x, y + 0.025, 0.09)], 0.09, 10, chart, black, caps=True)
    if big:
        for s in (-1, 1):
            m.tube("TownPaint", [f.p(-0.12, s * (w + 0.02), h - 0.12), f.p(-0.12, s * (w + 0.1), h - 0.12), f.p(0.12, s * (w + 0.1), h - 0.12), f.p(0.12, s * (w + 0.02), h - 0.12)], 0.018, 5, chart, black)


def pole(m: Mesh, f: Frame, chart, high=8.2, arm=None, lamp=None):
    """A wooden pole: tarred foot, insulators near the top, maybe a street lamp on an arm along +x."""
    m.tube("TownWood", [f.p(0, 0, -0.3), f.p(0.02, 0, high * 0.5), f.p(0.0, 0.03, high)], [0.135, 0.115, 0.085], 10, chart, (0.42, 0.36, 0.30, 1), caps=True)
    zinc = paint("zinc", 0.5)
    for k in range(4):
        z = high - 0.25 - 0.22 * k
        m.tube("TownPaint", [f.p(0.0, 0.08, z), f.p(0.0, 0.17, z)], 0.008, 4, chart, zinc)
        m.tube("TownPaint", [f.p(0, 0.17, z - 0.03), f.p(0, 0.17, z), f.p(0, 0.17, z + 0.045)], [0.03, 0.035, 0.022], 7, chart, (0.62, 0.60, 0.55, 0.2))
    m.box("TownPaint", f, (-0.12, -0.2, high * 0.33), (0.12, -0.08, high * 0.33 + 0.32), chart, paint("grey", 0.6))
    if lamp:
        z = high - 1.5
        m.tube("TownPaint", [f.p(0.08, 0, z - 0.35), f.p(0.6, 0, z + 0.02), f.p(1.25, 0, z + 0.12)], 0.024, 6, chart, zinc)
        m.tube("TownPaint", [f.p(1.2, 0, z + 0.12), f.p(1.35, 0, z + 0.12), f.p(1.7, 0, z + 0.13), f.p(1.85, 0, z + 0.12)], [0.03, 0.085, 0.085, 0.03], 8, chart, paint("grey", 0.4, 1.3))


def quay_lamp(m: Mesh, f: Frame, chart):
    """A lamp of the promenade: dark metal post with two lantern globes."""
    dark = paint("dark", 0.45)
    m.tube("TownPaint", [f.p(0, 0, 0), f.p(0, 0, 0.12), f.p(0, 0, 0.6), f.p(0, 0, 3.6)], [0.13, 0.11, 0.055, 0.04], 10, chart, dark)
    for s in (-1, 1):
        m.tube("TownPaint", [f.p(0, 0, 3.35), f.p(0, s * 0.25, 3.62), f.p(0, s * 0.48, 3.56)], 0.018, 6, chart, dark)
        g = f.at(0, s * 0.48, 3.35)
        ring = [(0.02, -0.16), (0.12, -0.11), (0.165, 0.0), (0.12, 0.11), (0.03, 0.16)]
        m.tube("TownPaint", [g.p(0, 0, z) for _, z in ring], [r for r, _ in ring], 14, chart, (0.80, 0.79, 0.74, 0.22))
        m.cylinder("TownPaint", g, 0.06, 0.15, 0.20, 10, chart, dark)


def cable(m: Mesh, a, b, chart, sag=0.35, r=0.009, n=9):
    pts = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t - sag * 4 * t * (1 - t)) for t in (k / n for k in range(n + 1))]
    m.tube("TownPaint", pts, r, 3, chart, paint("black", 0.7))


def bollard(m: Mesh, f: Frame, chart):
    iron = (0.035, 0.036, 0.04, 0.5)
    m.tube("TownPaint", [f.p(0, 0, 0), f.p(0, 0, 0.05), f.p(0, 0, 0.3), f.p(0, 0, 0.38), f.p(0, 0, 0.46), f.p(0, 0, 0.5)], [0.17, 0.13, 0.10, 0.17, 0.17, 0.09], 12, chart, iron, caps=True)


def crate(m: Mesh, f: Frame, chart, col, fill=None):
    """An open plastic crate, perhaps with fruit."""
    x, y, z = 0.30, 0.20, 0.24
    for lo, hi in (((-x, -y, 0), (x, -y + 0.015, z)), ((-x, y - 0.015, 0), (x, y, z)), ((-x, -y + 0.015, 0), (-x + 0.015, y - 0.015, z)), ((x - 0.015, -y + 0.015, 0), (x, y - 0.015, z))):
        m.box("TownPaint", f, lo, hi, chart, col)
    m.face("TownPaint", f, [(-x, -y, 0.03), (x, -y, 0.03), (x, y, 0.03), (-x, y, 0.03)], (0, 0, 1), chart, col)
    if fill:
        dice = Dice(f.o[0] * 3.1 + f.o[1])
        for i in range(6):
            for j in range(4):
                r = 0.042
                g = f.at(-x + 0.05 + i * 0.1 + dice(-0.012, 0.012), -y + 0.05 + j * 0.1 + dice(-0.012, 0.012), 0.20 + dice(0, 0.03))
                ring = [(0.3 * r, -0.95 * r), (0.87 * r, -0.5 * r), (r, 0), (0.87 * r, 0.5 * r), (0.35 * r, 0.93 * r), (0.02 * r, r)]
                m.tube("TownPaint", [g.p(0, 0, q) for _, q in ring], [p for p, _ in ring], 7, chart, tuple(v * dice(0.75, 1.2) for v in fill) + (0.35,))


def bench(m: Mesh, f: Frame, chart):
    wood, iron = (0.75, 0.6, 0.42, 1), paint("dark", 0.5)
    for y in (-0.7, 0.7):
        m.box("TownPaint", f, (-0.2, y - 0.025, 0), (0.22, y + 0.025, 0.42), chart, iron)
        m.tube("TownPaint", [f.p(-0.2, y, 0.4), f.p(-0.32, y, 0.88)], 0.02, 5, chart, iron)
    for k in range(4):
        m.box("TownWood", f, (-0.19 + k * 0.105, -0.9, 0.42), (-0.10 + k * 0.105, 0.9, 0.455), chart, wood)
    for k in range(3):
        x = -0.235 - k * 0.032
        m.box("TownWood", f, (x - 0.015, -0.9, 0.52 + k * 0.13), (x + 0.015, 0.9, 0.61 + k * 0.13), chart, wood)


# --- things along lines -----------------------------------------------------------------------------


def garden_wall(m: Mesh, town, line, high, density, dice, thick=0.2):
    """A plastered wall on both sides of a line, stepping with the ground every few metres."""
    colour_index = WALLS[dice.pick(["white", "white", "white", "warm_white", "grey_white", "render", "stone"])]
    mat = "TownStone" if colour_index == WALLS["stone"] else "TownRender" if colour_index == WALLS["render"] else "TownStucco"
    wear = dice(0.3, 0.95)
    for a, c in zip(line, line[1:]):
        n = math.dist(a, c)
        if n < 0.1:
            continue
        u = ((c[0] - a[0]) / n, (c[1] - a[1]) / n, 0)
        steps = max(1, round(n / 4))
        for k in range(steps):
            s0, s1 = n * k / steps, n * (k + 1) / steps
            p0, p1 = (a[0] + u[0] * s0, a[1] + u[1] * s0), (a[0] + u[0] * s1, a[1] + u[1] * s1)
            g = max(town.height(*p0), town.height(*p1))
            low, top, h = min(town.height(*p0), town.height(*p1)) - 0.4, g + high, thick / 2
            f = Frame((*p0, 0), u, (u[1], -u[0], 0))
            long = s1 - s0
            for side in (1, -1):
                chart = Chart(f.p(0, side * h, low), u, (0, 0, 1), long, top - low, density)
                zs = [low, g + 0.02, g + 0.4, top]
                for z0, z1 in zip(zs, zs[1:]):
                    m.face(mat, f, [(0, side * h, z0), (long, side * h, z0), (long, side * h, z1), (0, side * h, z1)], (0, side, 0), chart, [tone(colour_index, z, g, top, wear) for z in (z0, z0, z1, z1)], [(s0, z0), (s1, z0), (s1, z1), (s0, z1)])
            cap = Chart(f.p(0, -h - 0.03, top), u, (u[1], -u[0], 0), long, thick + 0.06, density)
            m.box("TownStucco", f, (-0.0 if k else -h, -h - 0.03, top), (long if k < steps - 1 else long + h, h + 0.03, top + 0.05), cap, tone(colour_index, top, g, top, wear))


def poles_along(town, world, avoid, limit, centre):
    """Where the poles stand: (x, y, towards the street) runs, each a list strung together."""
    runs = []
    dice = Dice(8.8)
    for p in world["paths"]:
        line = LineString(p["points"])
        if line.distance(Point(centre)) > limit or p["kind"] not in ("Street", "Road") or line.length < 24:
            continue
        side = 1 if dice.chance(0.5) else -1
        run, s = [], dice(5, 12)
        while s < line.length:
            best = None
            for ds in (0, 2, -2, 4, -4, 6):
                q, r = line.interpolate(s + ds), line.interpolate(s + ds + 0.5)
                n = math.dist((q.x, q.y), (r.x, r.y))
                if n < 0.3 or not 0 <= s + ds < line.length:
                    continue
                u = ((r.x - q.x) / n, (r.y - q.y) / n)
                for flip in (side, -side):
                    off = (p["width"] / 2 - 0.12) if p["kind"] == "Street" else p["width"] / 2 + 1.6
                    at = (q.x - u[1] * off * flip, q.y + u[0] * off * flip)
                    if math.dist(at, centre) < limit and not avoid(at, 0.32) and town.cover(*at, None) == -math.inf:
                        best = (at[0], at[1], math.atan2(-u[0] * flip, u[1] * flip))
                        break
                if best:
                    break
            if best:
                run.append(best)
            s += dice(26, 34)
        if run:
            runs.append(run)
    return runs


def string_up(m: Mesh, detail: Mesh, town, runs, chart_of, dice, shapes, buildings):
    """Draw the poles, the cables between them, and a drop to a few houses by each."""
    tree = STRtree(shapes)
    tops = {}
    for run in runs:
        for k, (x, y, turn) in enumerate(run):
            z = town.height(x, y)
            high = dice(7.6, 8.8)
            pole(m, standing(x, y, z, turn), chart_of(x, y), high, lamp=(k % 2 == 0))
            tops[(x, y)] = z + high
        for a, b in zip(run, run[1:]):
            if math.dist(a[:2], b[:2]) > 48:
                continue
            ta, tb = tops[a[:2]], tops[b[:2]]
            for q in range(4):
                off = 0.17
                pa = (a[0] - math.sin(a[2]) * off, a[1] + math.cos(a[2]) * off, ta - 0.22 - 0.22 * q)
                pb = (b[0] - math.sin(b[2]) * off, b[1] + math.cos(b[2]) * off, tb - 0.22 - 0.22 * q)
                cable(detail, pa, pb, chart_of(*a[:2]), dice(0.25, 0.6), 0.006 if q < 3 else 0.014)
        for x, y, _ in run:
            here = Point(x, y)
            near = sorted(tree.query(here.buffer(17)), key=lambda i: shapes[i].distance(here))[:4]
            for i in near:
                if not dice.chance(0.8):
                    continue
                q = shapes[i].exterior.interpolate(shapes[i].exterior.project(here) + dice(-2, 2))
                if LineString([(x, y), (q.x, q.y)]).crosses(shapes[i].buffer(-0.3)):
                    continue
                cable(detail, (x, y, tops[(x, y)] - 1.1 - dice(0, 0.3)), (q.x, q.y, min(buildings[i]["top"] - 0.25, tops[(x, y)] - 0.6)), chart_of(x, y), dice(0.15, 0.5), 0.007, 7)
    # Runs that end near each other are joined, as real ones are.
    ends = [e[:2] for r in runs for e in (r[0], r[-1])]
    for i, a in enumerate(ends):
        for b in ends[i + 1 :]:
            if 4 < math.dist(a, b) < 26:
                cable(detail, (*a, tops[a] - 0.5), (*b, tops[b] - 0.5), chart_of(*a), 0.4, 0.012)


# --- the seafront -------------------------------------------------------------------------------------


def planter(m: Mesh, town, x, y, long, turn, density):
    """A low concrete trough with a hedge in it, along the quay."""
    z = town.height(x, y)
    f = standing(x, y, z, turn)
    w = 1.7
    col = lambda h: tone(WALLS["grey_white"], z + h, z, z + 0.55, 0.7)
    for lo, hi in (((-long / 2, -w / 2), (long / 2, -w / 2 + 0.14)), ((-long / 2, w / 2 - 0.14), (long / 2, w / 2)), ((-long / 2, -w / 2 + 0.14), (-long / 2 + 0.14, w / 2 - 0.14)), ((long / 2 - 0.14, -w / 2 + 0.14), (long / 2, w / 2 - 0.14))):
        chart = Chart(f.p(*lo, 0), f.v(1, 0, 0), (0, 0, 1), hi[0] - lo[0], 0.5, density)
        m.box("TownRender", f, (*lo, -0.2), (*hi, 0.48), chart, col(0.3), "z")
    chart = Chart(f.p(-long / 2, -w / 2, 0), f.v(1, 0, 0), f.v(0, 1, 0), long, w, density)
    m.face("TownSoil", f, [(-long / 2 + 0.1, -w / 2 + 0.1, 0.4), (long / 2 - 0.1, -w / 2 + 0.1, 0.4), (long / 2 - 0.1, w / 2 - 0.1, 0.4), (-long / 2 + 0.1, w / 2 - 0.1, 0.4)], (0, 0, 1), chart)


def canopy(m: Mesh, detail: Mesh, ring, z, high, style, density):
    """A pergola over a terrace: posts, beams and a roof of reeds, canvas or (left open) vine."""
    shape = Polygon(ring)
    rect = shape.minimum_rotated_rectangle
    c = list(rect.exterior.coords)[:4]
    n, k = math.dist(c[0], c[1]), math.dist(c[1], c[2])
    o, u, v = c[0], ((c[1][0] - c[0][0]) / n, (c[1][1] - c[0][1]) / n, 0), ((c[2][0] - c[1][0]) / k, (c[2][1] - c[1][1]) / k, 0)
    f = Frame((*o, z), u, v)
    chart = Chart((*o, z + high), u, v, n, k, density)
    under = Chart((*o, z + high), u, v, n, k, density * 0.7)
    inside = shape.buffer(0.3)
    has = lambda a, b: inside.contains(Point(f.p(a, b, 0)[:2]))
    white = paint("white", 0.5) if style != "Vine" else paint("blue", 0.5)
    na, nb = max(1, round(n / 3.4)), max(1, round(k / 3.2))
    for i in range(na + 1):
        for j in range(nb + 1):
            a, b = n * i / na, k * j / nb
            if has(min(max(a, 0.1), n - 0.1), min(max(b, 0.1), k - 0.1)):
                detail.box("TownPaint", f, (a - 0.045, b - 0.045, 0), (a + 0.045, b + 0.045, high - 0.1), under, white, "zZ")
    for i in range(na + 1):
        a = n * i / na
        detail.box("TownPaint", f, (a - 0.04, 0, high - 0.12), (a + 0.04, k, high), under, white)
    for j in range(max(2, round(k / 0.6)) + 1):
        b = k * j / max(2, round(k / 0.6))
        detail.box("TownWood", f, (0, b - 0.025, high), (n, b + 0.025, high + 0.06), under, OLD_WOOD)
    if style == "Vine":
        return
    mat = "TownReed" if style == "Reeds" else "TownFabric"
    tint = (1, 1, 1, 1) if style == "Reeds" else (0.75, 0.73, 0.68, 1)
    for up, h, ch in ((1, 0.10, chart), (-1, 0.065, under)):
        step = 3.0
        for i in range(math.ceil(n / step)):
            for j in range(math.ceil(k / step)):
                a0, a1, b0, b1 = i * step, min(n, (i + 1) * step), j * step, min(k, (j + 1) * step)
                m.face(mat, f, [(a0, b0, high + h), (a1, b0, high + h), (a1, b1, high + h), (a0, b1, high + h)], (0, 0, up), ch, tint)


def dining(m: Mesh, town, ring, avoid, dice, chart_of, chair_col, table_col, cloth, spacing=1.95, z=None):
    """Tables with chairs on a grid inside a terrace, with room to walk."""
    shape = Polygon(ring).buffer(-0.75)
    if shape.is_empty:
        return
    c = list(shape.minimum_rotated_rectangle.exterior.coords)[:4]
    n, k = math.dist(c[0], c[1]), math.dist(c[1], c[2])
    if min(n, k) < 0.2:
        return
    u, v = ((c[1][0] - c[0][0]) / n, (c[1][1] - c[0][1]) / n), ((c[2][0] - c[1][0]) / k, (c[2][1] - c[1][1]) / k)
    na, nb = int(n / spacing) + 1, int(k / spacing) + 1
    turn = math.atan2(u[1], u[0])
    spots = []
    for i in range(na):
        for j in range(nb):
            a, b = (n - (na - 1) * spacing) / 2 + i * spacing, (k - (nb - 1) * spacing) / 2 + j * spacing
            x, y = c[0][0] + u[0] * a + v[0] * b, c[0][1] + u[1] * a + v[1] * b
            if not shape.contains(Point(x, y)) or avoid((x, y), 1.0) or not dice.chance(0.9):
                continue
            g, t = z if z is not None else town.height(x, y), turn + dice(-0.06, 0.06)
            f = standing(x, y, g, t)
            table(m, f, chart_of(x, y), table_col, cloth)
            for q in range(4):
                if dice.chance(0.88):
                    a2 = t + q * math.pi / 2
                    d = dice(0.44, 0.62)
                    chair(m, standing(x + math.cos(a2) * d, y + math.sin(a2) * d, g, a2 + math.pi + dice(-0.12, 0.12)), chart_of(x, y), chair_col)
            spots.append((x, y))
    return spots


def sign(m: Mesh, f: Frame, x0, x1, z0, z1, y, chart, cell, sheet=(2048, 2048)):
    """A board with a picture from the sign atlas; `cell` is its rectangle in pixels."""
    u0, v0, u1, v1 = cell[0] / sheet[0], cell[1] / sheet[1], cell[2] / sheet[0], cell[3] / sheet[1]
    m.face("TownSign", f, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], (0, 1, 0), chart, (1, 1, 1, 1), [(u1, v1), (u0, v1), (u0, v0), (u1, v0)])
    m.box("TownPaint", f, (x0 - 0.02, y - 0.05, z0 - 0.02), (x1 + 0.02, y - 0.004, z1 + 0.02), chart, paint("dark", 0.5))


def water_machine(m: Mesh, f: Frame, density, cell):
    """The filtered-water machine: a blue steel cabinet with a lit niche for the bottle, a coin
    panel and a sign; its front is +x."""
    w, d, h = 0.55, 0.40, 2.10
    blue, steel = (0.02, 0.13, 0.36, 0.32), paint("steel", 0.25)
    for g, half, deep in ((f, w, d), (f.turned(math.pi / 2), d, w), (f.turned(math.pi), w, d), (f.turned(-math.pi / 2), d, w)):
        chart = Chart(g.p(deep, -half, 0), g.v(0, 1, 0), (0, 0, 1), 2 * half, h, density)
        if g is not f:
            m.face("TownPaint", g, [(deep, -half, 0.06), (deep, half, 0.06), (deep, half, h), (deep, -half, h)], (1, 0, 0), chart, blue)
            continue
        front = chart
        for y0, y1, z0, z1 in ((-w, w, 0.06, 0.72), (-w, -0.32, 0.72, 1.28), (0.12, w, 0.72, 1.28), (-w, w, 1.28, h)):
            m.face("TownPaint", f, [(d, y0, z0), (d, y1, z0), (d, y1, z1), (d, y0, z1)], (1, 0, 0), chart, blue)
        # The niche, its spout and its grating.
        for pts, n in (([(d - 0.26, -0.32, 0.72), (d - 0.26, 0.12, 0.72), (d - 0.26, 0.12, 1.28), (d - 0.26, -0.32, 1.28)], (1, 0, 0)), ([(d, -0.32, 0.72), (d - 0.26, -0.32, 0.72), (d - 0.26, -0.32, 1.28), (d, -0.32, 1.28)], (0, 1, 0)), ([(d, 0.12, 0.72), (d - 0.26, 0.12, 0.72), (d - 0.26, 0.12, 1.28), (d, 0.12, 1.28)], (0, -1, 0)), ([(d, -0.32, 0.72), (d, 0.12, 0.72), (d - 0.26, 0.12, 0.72), (d - 0.26, -0.32, 0.72)], (0, 0, 1)), ([(d, -0.32, 1.28), (d, 0.12, 1.28), (d - 0.26, 0.12, 1.28), (d - 0.26, -0.32, 1.28)], (0, 0, -1))):
            m.face("TownPaint", f, pts, n, chart, steel)
        m.tube("TownPaint", [f.p(d - 0.13, -0.1, 1.28), f.p(d - 0.13, -0.1, 1.16)], 0.018, 8, chart, paint("dark", 0.3), caps=True)
        m.box("TownPaint", f, (d - 0.24, -0.3, 0.72), (d - 0.02, 0.1, 0.735), chart, paint("dark", 0.5))
        m.box("TownPaint", f, (d, 0.20, 0.86), (d + 0.012, 0.46, 1.24), chart, steel, "x")
        for k in range(3):
            m.cylinder("TownPaint", Frame(f.p(d + 0.012, 0.27, 1.16 - 0.09 * k), f.y, f.z, f.x), 0.018, 0, 0.01, 10, chart, [paint("green", 0.4, 3.0), paint("yellow", 0.4), paint("red", 0.4, 2.0)][k])
        m.box("TownPaint", f, (d + 0.012, 0.37, 1.02), (d + 0.016, 0.43, 1.12), chart, paint("black", 0.3), "x")
    sign(m, Frame(f.p(d, 0, 0), f.v(0, -1, 0), f.v(1, 0, 0)), -0.5, 0.5, 1.56, 1.56 + 160 / 1024, 0.056, front, cell)
    lid = Chart(f.p(-d, -w, h), f.v(1, 0, 0), f.v(0, 1, 0), 2 * d, 2 * w, density)
    m.box("TownPaint", f, (-d - 0.03, -w - 0.03, h), (d + 0.06, w + 0.03, h + 0.05), lid, paint("white", 0.4))
    m.box("TownPaint", f, (-d, -w, 0), (d, w, 0.06), lid, paint("dark", 0.7), "zZ")


SIGN_FONTS = {"plain": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "serif": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"}


def paint_signs(names, path):
    """The sign atlas: one row per name; returns name -> pixel rectangle."""
    from PIL import Image, ImageDraw, ImageFont

    sheet = Image.new("RGB", (2048, 2048), (240, 238, 230))
    d = ImageDraw.Draw(sheet)
    cells, y = {}, 0
    for k, (name, back, ink, style) in enumerate(names):
        h, w = 160, 1024
        x = (k % 2) * 1024
        d.rectangle([x, y, x + w, y + h], fill=back)
        d.rectangle([x + 8, y + 8, x + w - 9, y + h - 9], outline=ink, width=4)
        size = 96
        while True:
            font = ImageFont.truetype(SIGN_FONTS[style], size)
            box = d.textbbox((0, 0), name, font=font)
            if box[2] - box[0] < w - 80:
                break
            size -= 4
        d.text((x + w / 2, y + h / 2), name, font=font, fill=ink, anchor="mm")
        cells[name] = (x, y, x + w, y + h)
        y += h if k % 2 else 0
    sheet.save(path, quality=92)
    return cells
