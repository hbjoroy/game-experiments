"""Triangles by material, in frames, with a place in the light atlas for every point.

A `Frame` is a local coordinate system. A `Chart` is a flat piece of a building or of the ground
that gets its own rectangle in the light atlas; small things (a railing, a shutter) take their
light from the chart they are fixed to, so only big surfaces cost atlas space. A `Mesh` collects
triangles per material and knows nothing about files.
"""

import json
import math
from array import array

import numpy as np


def frac(n: float) -> float:
    """A repeatable pseudo-random number in 0..1 for the seed n."""
    s = math.sin(n * 12.9898 + 4.1414) * 43758.5453
    return s - math.floor(s)


class Dice:
    """A repeatable stream of random numbers from a seed."""

    def __init__(self, seed: float):
        self.seed, self.n = seed, 0

    def __call__(self, low: float = 0.0, high: float = 1.0) -> float:
        self.n += 1
        return low + (high - low) * frac(self.seed * 0.7531 + self.n * 1.6180339)

    def chance(self, p: float) -> bool:
        return self() < p

    def pick(self, items):
        return items[min(len(items) - 1, int(self() * len(items)))]


class Frame:
    """Origin and three axes; `at` moves, `turned` rotates about the local z, x or y."""

    __slots__ = ("o", "x", "y", "z", "mirrored")

    def __init__(self, o, x=(1, 0, 0), y=(0, 1, 0), z=(0, 0, 1)):
        self.o, self.x, self.y, self.z = o, x, y, z
        cross = (x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0])
        self.mirrored = cross[0] * z[0] + cross[1] * z[1] + cross[2] * z[2] < 0

    def p(self, a, b, c):
        o, x, y, z = self.o, self.x, self.y, self.z
        return (o[0] + a * x[0] + b * y[0] + c * z[0], o[1] + a * x[1] + b * y[1] + c * z[1], o[2] + a * x[2] + b * y[2] + c * z[2])

    def v(self, a, b, c):
        x, y, z = self.x, self.y, self.z
        return (a * x[0] + b * y[0] + c * z[0], a * x[1] + b * y[1] + c * z[1], a * x[2] + b * y[2] + c * z[2])

    def at(self, a, b, c):
        return Frame(self.p(a, b, c), self.x, self.y, self.z)

    def turned(self, angle, axis="z"):
        s, c = math.sin(angle), math.cos(angle)
        if axis == "z":
            return Frame(self.o, self.v(c, s, 0), self.v(-s, c, 0), self.z)
        if axis == "x":
            return Frame(self.o, self.x, self.v(0, c, s), self.v(0, -s, c))
        return Frame(self.o, self.v(c, 0, -s), self.y, self.v(s, 0, c))


def standing(x, y, z, turn=0.0) -> Frame:
    return Frame((x, y, z)).turned(turn)


class Chart:
    """A rectangle `w` × `h` metres of the light atlas on the plane through `o` along `u` and `v`."""

    __slots__ = ("o", "u", "v", "w", "h", "density", "rect", "number")

    def __init__(self, o, u, v, w, h, density):
        self.o, self.u, self.v, self.w, self.h, self.density = o, u, v, max(w, 0.05), max(h, 0.05), density
        self.rect = self.number = None

    def st(self, p):
        d = (p[0] - self.o[0], p[1] - self.o[1], p[2] - self.o[2])
        s = d[0] * self.u[0] + d[1] * self.u[1] + d[2] * self.u[2]
        t = d[0] * self.v[0] + d[1] * self.v[1] + d[2] * self.v[2]
        return min(max(s, 0.0), self.w), min(max(t, 0.0), self.h)


class Bucket:
    __slots__ = ("p", "n", "t", "l", "c", "i", "count")

    def __init__(self):
        self.p, self.n, self.t, self.l, self.c = (array("f") for _ in range(5))
        self.i = array("I")
        self.count = 0


WHITE = (1.0, 1.0, 1.0, 1.0)


class Mesh:
    def __init__(self, charts: list):
        self.parts, self.charts = {}, charts

    def chart_id(self, chart: Chart) -> int:
        if chart.number is None:
            chart.number = len(self.charts)
            self.charts.append(chart)
        return chart.number

    def poly(self, mat, pts, normals, uvs, chart, col=WHITE):
        """A convex polygon of world points; `normals` and `col` are one for all or one per point."""
        b = self.parts.setdefault(mat, Bucket())
        k = float(self.chart_id(chart))
        many_n = isinstance(normals, list)
        many_c = isinstance(col, list)
        for j, p in enumerate(pts):
            b.p.extend(p)
            b.n.extend(normals[j] if many_n else normals)
            b.t.extend(uvs[j])
            s, t = chart.st(p)
            b.l.extend((k, s, t))
            b.c.extend(col[j] if many_c else col)
        c = b.count
        for j in range(1, len(pts) - 1):
            b.i.extend((c, c + j, c + j + 1))
        b.count += len(pts)

    # --- shapes in a frame ------------------------------------------------------------------

    def face(self, mat, f: Frame, pts, n, chart, col=WHITE, uv=None):
        """A flat polygon of local points facing the local direction n (its winding is fixed up).
        UVs are metres on the face's own plane unless given."""
        a, b, c = pts[0], pts[1], pts[2]
        e1, e2 = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        g = (e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0])
        if (g[0] * n[0] + g[1] * n[1] + g[2] * n[2] < 0) != f.mirrored:
            pts = pts[::-1]
            uv = uv[::-1] if uv else None
            col = col[::-1] if isinstance(col, list) else col
        if uv is None:
            ax = max(range(3), key=lambda i: abs(n[i]))
            uv = [((p[1], p[2]) if ax == 0 else (p[0], p[2]) if ax == 1 else (p[0], p[1])) for p in pts]
        self.poly(mat, [f.p(*p) for p in pts], f.v(*n), uv, chart, col)

    def box(self, mat, f: Frame, lo, hi, chart, col=WHITE, skip=""):
        """An axis-aligned box in f from lo to hi; `skip` names faces to leave out (x X y Y z Z)."""
        (x0, y0, z0), (x1, y1, z1) = lo, hi
        if "x" not in skip:
            self.face(mat, f, [(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], (-1, 0, 0), chart, col)
        if "X" not in skip:
            self.face(mat, f, [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], (1, 0, 0), chart, col)
        if "y" not in skip:
            self.face(mat, f, [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0), chart, col)
        if "Y" not in skip:
            self.face(mat, f, [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)], (0, 1, 0), chart, col)
        if "z" not in skip:
            self.face(mat, f, [(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], (0, 0, -1), chart, col)
        if "Z" not in skip:
            self.face(mat, f, [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1), chart, col)

    def tube(self, mat, path, radius, sides, chart, col=WHITE, caps=False):
        """A round tube along world points; `radius` is one number or one per point."""
        pts = [np.array(p, float) for p in path]
        radii = radius if isinstance(radius, (list, tuple)) else [radius] * len(pts)
        rings, length = [], 0.0
        side = None
        for k, p in enumerate(pts):
            d = pts[min(k + 1, len(pts) - 1)] - pts[max(k - 1, 0)]
            d /= np.linalg.norm(d) or 1.0
            if side is None:
                side = np.cross(d, (0, 0, 1)) if abs(d[2]) < 0.9 else np.cross(d, (1, 0, 0))
            side = side - d * side.dot(d)
            side /= np.linalg.norm(side) or 1.0
            up = np.cross(side, d)
            length += float(np.linalg.norm(p - pts[k - 1])) if k else 0.0
            ring = []
            for s in range(sides + 1):
                a = 2 * math.pi * s / sides
                n = side * math.cos(a) + up * math.sin(a)
                ring.append((tuple(p + n * radii[k]), tuple(n), (s / sides * 2 * math.pi * max(radii[k], 0.01), length)))
            rings.append(ring)
        for r0, r1 in zip(rings, rings[1:]):
            for s in range(sides):
                q = [r0[s], r1[s], r1[s + 1], r0[s + 1]]
                self.poly(mat, [v[0] for v in q], [v[1] for v in q], [v[2] for v in q], chart, col)
        if caps:
            for ring, other in ((rings[0], pts[1]), (rings[-1], pts[-2])):
                rim = [v[0] for v in ring[:-1]]
                centre = np.mean(rim, axis=0)
                n = np.cross(np.subtract(rim[1], rim[0]), np.subtract(rim[2], rim[0]))
                n /= np.linalg.norm(n) or 1.0
                outward = n.dot(centre - other) > 0
                self.poly(mat, rim if outward else rim[::-1], tuple(n if outward else -n), [(0.0, 0.0)] * sides, chart, col)

    def cylinder(self, mat, f: Frame, radius, z0, z1, sides, chart, col=WHITE):
        self.tube(mat, [f.p(0, 0, z0), f.p(0, 0, z1)], radius, sides, chart, col, caps=True)

    def triangles(self) -> int:
        return sum(len(b.i) // 3 for b in self.parts.values())


# --- the light atlas ------------------------------------------------------------------------


def pack(charts: list, size: int, scale: float, margin: int = 2) -> float:
    """Give every chart its pixel rectangle (`rect` = x, y, pixels per metre) in a square atlas:
    shelves, tallest first, beside the tallest chart of all (the ground) and then below it. Returns
    the scale that fitted (densities are multiplied by it)."""
    order = sorted(charts, key=lambda c: -c.h * c.density)
    while not _pack(order, size, scale, margin):
        scale *= 0.97
    return scale


def _pack(order, size, scale, margin) -> bool:
    left = x = y = shelf = 0
    bottom = size
    for n, c in enumerate(order):
        w = math.ceil(c.w * c.density * scale) + 1 + 2 * margin
        h = math.ceil(c.h * c.density * scale) + 1 + 2 * margin
        if n and x + w > size:
            x, y, shelf = left, y + shelf, 0
        if n and left and y + h > bottom:  # the space beside the ground is full
            left, x, y, shelf, bottom = 0, 0, bottom, 0, size
        if x + w > size or y + h > size:
            return False
        c.rect = (x + margin + 0.5, y + margin + 0.5, c.density * scale)
        x, shelf = x + w, max(shelf, h)
        if not n:
            left, bottom, shelf = w, h, 0
    return True


# What is big and flat enough to have its own light in the atlas; the rest borrows it.
LIT = {"TownStucco", "TownRender", "TownStone", "TownRoof", "TownConcrete", "TownGround", "TownQuayWall", "TownTiles", "TownKerb", "TownReed", "TownFabric"}


def arrays(mat: str, b: Bucket, charts: list, size: int) -> dict:
    """The bucket as numpy arrays in the game's frame (x east, y up, z south; clockwise fronts), with
    atlas coordinates (v down) and `own`: the triangles that fill their chart in the atlas."""
    p, n = np.frombuffer(b.p, np.float32).reshape(-1, 3), np.frombuffer(b.n, np.float32).reshape(-1, 3)
    t, c = np.frombuffer(b.t, np.float32).reshape(-1, 2), np.frombuffer(b.c, np.float32).reshape(-1, 4)
    kst, i = np.frombuffer(b.l, np.float32).reshape(-1, 3), np.frombuffer(b.i, np.uint32).reshape(-1, 3)
    k = kst[:, 0].astype(int)
    rects = np.array([q.rect for q in charts], np.float64)[k]
    light = np.stack([(rects[:, 0] + kst[:, 1] * rects[:, 2]) / size, (rects[:, 1] + kst[:, 2] * rects[:, 2]) / size], 1)
    own = np.zeros(len(i), bool)
    if mat in LIT:
        first = i[:, 0]
        across = np.array([np.cross(q.u, q.v) for q in charts])[k[first]]
        away = np.abs(((p[first] - np.array([q.o for q in charts])[k[first]]) * across).sum(1))
        facing = (n[first] * across).sum(1)
        level = np.abs(across[:, 2]) > 0.9
        canopy = mat in ("TownReed", "TownFabric")
        own = np.where(level, (away < 0.6 if canopy else n[first][:, 2] > 0.8), (away < 0.025) & (np.abs(facing) > 0.95))
    turn = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype(np.float32)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    return {"p": turn(p), "n": turn(n), "t": t, "c": c, "l": light.astype(np.float32), "i": i[:, ::-1].copy(), "own": own.astype(np.uint8)}


def save(path, parts: dict):
    """One file per mesh: a line of JSON (material -> array -> [offset, bytes]) and the raw arrays,
    which numpy and Godot's PackedByteArray both read as they are."""
    head, blobs, at = {}, [], 0
    for mat, data in parts.items():
        head[mat] = {}
        for k, a in data.items():
            raw = a.tobytes()
            head[mat][k] = [at, len(raw)]
            blobs.append(raw)
            at += len(raw)
    path.write_bytes(json.dumps(head).encode() + b"\n" + b"".join(blobs))


def load(path) -> dict:
    raw = path.read_bytes()
    end = raw.index(b"\n") + 1
    head = json.loads(raw[:end])
    kinds = {"i": (np.uint32, 3), "own": (np.uint8, 1), "p": (np.float32, 3), "n": (np.float32, 3), "t": (np.float32, 2), "l": (np.float32, 2), "c": (np.float32, 4)}
    read = lambda k, o, n: np.frombuffer(raw, kinds[k][0], n // np.dtype(kinds[k][0]).itemsize, end + o).reshape(-1, kinds[k][1])
    return {mat: {k: read(k, *v) for k, v in d.items()} for mat, d in head.items()}
