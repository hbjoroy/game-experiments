"""Parked cars, a van, a scooter and a quad for Parikia, modelled by script and written to
godot/models/vehicles/<name>.glb (geometry, material names, vertex colours; no images).

    blender -b -P assets/scripts/blender_vehicles.py -- [--out DIR] [name ...]

Frame: metres, z up, front along +x, origin on the ground at the centre (docs/assets.md).
Every model stays inside the box the rules collide with (VehicleKind::size in crates/core/src/world.rs):
cars 4.2 x 1.78 x 1.5, van 4.5 x 1.86 x 1.9, scooter 1.85 x 0.7 x 1.15; `build` fails otherwise.
The rules have no quad: it fits the box of a car, at 1.9 x 1.1 x 1.15.

How a body is made. A car is not a mesh here but a smooth function `field(points)` that is negative
inside the body: flat-ish side, deck, nose, tail, roof and screen surfaces, blended with soft radii.
Panels are drawn on it as 2D outlines, as in a draughtsman's side view, cut by shut lines, windows and
wheel arches, triangulated in 2D and lifted onto the surface. Normals come from the function, so light
runs smoothly over every panel whatever the triangles do, and each free edge is hemmed: rounded and
turned inwards, which gives real thickness and dark gaps.

Vertex colours (COLOR_0, linear):
- CarPaint: r = open to the sky (occlusion).
- CarTrim, CarTyre, CarRim, CarLamp: the colour itself.
- all of these: alpha = how much dust can settle (0 indoors and in the gaps).
- CarGlass: r = black frit border, g = clear lamp cover (1) or window (0), b = privacy tint.
UV0: metres on trim, tyres and glass (a windscreen's are relative to the wiper pivot), 0..1 on CarPlate.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "godot" / "models" / "vehicles"
BOX = {"car": (4.2, 1.78, 1.5), "van": (4.5, 1.86, 1.9), "scooter": (1.85, 0.7, 1.15), "quad": (1.9, 1.1, 1.15)}

BLACK = (0.012, 0.012, 0.013)  # rubber and gaps
PLASTIC = (0.028, 0.028, 0.03)  # grained black bumper plastic
CLOTH = (0.05, 0.052, 0.058)
GREY = (0.12, 0.12, 0.125)
VOID = (0.003, 0.003, 0.003, 0.0)


def rgba(colour, n):
    """One colour (3 or 4 numbers) for n vertices, or colours that are per vertex already."""
    c = np.asarray(colour, dtype=float)
    c = np.tile(c, (n, 1)) if c.ndim == 1 else c
    return c if c.shape[1] == 4 else np.column_stack([c, np.ones(len(c))])


# ---------------------------------------------------------------- numbers and curves


def arr(p):
    return np.asarray(p, dtype=float)


def soft(keys, r):
    """A smooth curve near (x, value) keys: straight lines between them, rounded over +-r."""
    keys = sorted(keys)
    x, v = arr(keys).T
    lo, hi = x[0] - 1.5, x[-1] + 1.5
    t = np.linspace(lo - r, hi + r, 6001)
    line = np.interp(t, x, v)
    if len(keys) > 1:
        line += np.where(t < x[0], (t - x[0]) * (v[1] - v[0]) / (x[1] - x[0]), 0)
        line += np.where(t > x[-1], (t - x[-1]) * (v[-1] - v[-2]) / (x[-1] - x[-2]), 0)
    n = max(2, int(r / (t[1] - t[0])))
    k = 1 + np.cos(np.linspace(-np.pi, np.pi, 2 * n + 1))
    smooth = np.convolve(np.pad(line, n, mode="reflect", reflect_type="odd"), k / k.sum(), "valid")
    return lambda q: np.interp(q, t, smooth)


def slope(f, q, e=0.004):
    return (f(q + e) - f(q - e)) / (2 * e)


def smax(a, b, r):
    h = np.maximum(r - np.abs(a - b), 0) / r
    return np.maximum(a, b) + h**3 * r / 6


def smin(a, b, r):
    return -smax(-a, -b, r)


def ramp(a, b, x):
    """0 at a, 1 at b, smooth between (a may be larger than b)."""
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bump(x, w):
    return np.exp(-((x / w) ** 2))


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


# ---------------------------------------------------------------- 2D outlines


def rounded(corners, step=0.05, closed=True, arc=22):
    """A polygon through (x, y[, radius]) corners with round corners, sampled every `step` metres."""
    c = [(float(p[0]), float(p[1]), float(p[2]) if len(p) > 2 else 0.0) for p in corners]
    n, out = len(c), []
    for i, (x, y, r) in enumerate(c):
        p = arr((x, y))
        if r <= 0 or (not closed and i in (0, n - 1)):
            out.append(p)
            continue
        a, b = arr(c[i - 1][:2]) - p, arr(c[(i + 1) % n][:2]) - p
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        a, b = a / la, b / lb
        half = math.acos(np.clip(a @ b, -1, 1)) / 2
        cut = min(r / max(math.tan(half), 1e-6), 0.49 * la, 0.49 * lb)
        turn = math.pi - 2 * half
        if turn < 0.02:
            out.append(p)
            continue
        k = max(1, math.ceil(math.degrees(turn) / arc))
        rr = cut * math.tan(half)
        centre = p + unit(a + b) * rr / math.sin(half)
        s, e = p + a * cut - centre, p + b * cut - centre
        a0, a1 = math.atan2(s[1], s[0]), math.atan2(e[1], e[0])
        d = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        out += [centre + rr * arr((math.cos(a0 + d * j / k), math.sin(a0 + d * j / k))) for j in range(k + 1)]
    return resample(arr(out), step, closed)


def resample(pts, step, closed=True):
    """Add points so that no piece is longer than `step`; the given points stay."""
    ends = np.roll(pts, -1, axis=0) if closed else pts[1:]
    out = []
    for a, b in zip(pts, ends):
        d = np.linalg.norm(b - a)
        if d < 1e-6:
            continue
        k = max(1, math.ceil(d / step - 1e-6))
        out += [a + (b - a) * j / k for j in range(k)]
    return arr(out if closed else out + [pts[-1]])


def oval(cx, cy, rx, ry, n=20, power=2.0):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    c, s = np.cos(a), np.sin(a)
    f = lambda t: np.sign(t) * np.abs(t) ** (2 / power)
    return np.stack([cx + rx * f(c), cy + ry * f(s)], 1)


def grow(loop, d):
    """The outline moved outwards by d (inwards when negative)."""
    e = np.roll(loop, -1, 0) - loop
    n = unit(np.stack([e[:, 1], -e[:, 0]], 1))
    m = unit(n + np.roll(n, 1, 0))
    m = m / np.maximum((m * n).sum(1, keepdims=True), 0.5)
    return loop + m * d * np.sign(area(loop))


def side_steps(line, w, closed):
    """The two edges of a slit of half-width w along a line."""
    if closed:
        return [grow(line, w), grow(line, -w)]
    t = unit(np.gradient(line, axis=0))
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    return [np.concatenate([line + n * w, (line - n * w)[::-1]])]


def area(loop):
    x, y = loop.T
    return 0.5 * float((x * np.roll(y, -1) - np.roll(x, -1) * y).sum())


def inside(loop, q):
    x, y = q[:, 0:1], q[:, 1:2]
    a, b = loop, np.roll(loop, -1, 0)
    up = (a[:, 1] > y) != (b[:, 1] > y)
    dy = b[:, 1] - a[:, 1]
    at = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(dy == 0, 1, dy)
    return ((up & (x < at)).sum(1) % 2) == 1


def distance(line, q, closed):
    """Distance from points q to a polyline."""
    a = line if closed else line[:-1]
    b = np.roll(line, -1, 0) if closed else line[1:]
    d = b - a
    rel = q[:, None] - a[None]
    t = np.clip((rel * d).sum(2) / np.maximum((d * d).sum(1), 1e-12), 0, 1)
    return np.linalg.norm(rel - t[..., None] * d, axis=2).min(1)


# ---------------------------------------------------------------- parts


class Part:
    """Triangles of one material: positions, normals, colours and UVs per vertex."""

    def __init__(self, mat, co, no, tri, col=BLACK, uv=None):
        self.mat, self.co, self.no, self.tri = mat, arr(co), arr(no), np.asarray(tri, dtype=int).reshape(-1, 3)
        self.col = rgba(col, len(self.co))
        self.uv = np.zeros((len(self.co), 2)) if uv is None else arr(uv)

    def where(self, keep, **change):
        """The triangles for which `keep` holds, with unused vertices dropped."""
        tri = self.tri[keep]
        used, index = np.unique(tri, return_inverse=True)
        p = Part(self.mat, self.co[used], self.no[used], index.reshape(-1, 3), self.col[used], self.uv[used])
        for k, v in change.items():
            setattr(p, k, rgba(v, len(p.co)) if k == "col" else v)
        return p

    def mirrored(self):
        f = arr((1, -1, 1))
        return Part(self.mat, self.co * f, self.no * f, self.tri[:, ::-1], self.col, self.uv)

    def moved(self, matrix=np.eye(3), by=(0, 0, 0)):
        m = arr(matrix)
        return Part(self.mat, self.co @ m.T + arr(by), self.no @ m.T, self.tri, self.col, self.uv)


def both(parts):
    """The parts and their mirror images."""
    return [q for p in parts for q in (p, p.mirrored())]


def turn(axis, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return arr({"x": ((1, 0, 0), (0, c, -s), (0, s, c)), "y": ((c, 0, s), (0, 1, 0), (-s, 0, c)), "z": ((c, -s, 0), (s, c, 0), (0, 0, 1))}[axis])


def facing(co, no, tri):
    """Triangles wound so that they face along their normals; slivers dropped."""
    a, b, c = co[tri[:, 0]], co[tri[:, 1]], co[tri[:, 2]]
    g = np.cross(b - a, c - a)
    flip = (g * no[tri].sum(1)).sum(1) < 0
    out = np.where(flip[:, None], tri[:, ::-1], tri)
    return out[np.linalg.norm(g, axis=1) > 1e-10]


def grid_tris(rows, cols, wrap):
    """Triangles of a rows x cols grid of vertices; `wrap` joins the last column to the first."""
    i, j = np.meshgrid(np.arange(rows - 1), np.arange(cols if wrap else cols - 1), indexing="ij")
    i, j = i.ravel(), j.ravel()
    k = (j + 1) % cols
    a, b, c, d = i * cols + j, i * cols + k, (i + 1) * cols + k, (i + 1) * cols + j
    return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def skin(mat, rings, col=BLACK, caps=(True, True), closed=True, sharp=False, uv=None):
    """A skin over rings of equally many points (rows x cols x 3), with flat caps."""
    g = arr(rings)
    rows, cols = g.shape[:2]
    du = np.gradient(g, axis=0) if rows > 1 else np.zeros_like(g)
    dv = (np.roll(g, -1, 1) - np.roll(g, 1, 1)) if closed else np.gradient(g, axis=1)
    no = unit(np.cross(dv, du)).reshape(-1, 3)
    co = g.reshape(-1, 3)
    mid = g.mean((0, 1))
    if closed and ((co - np.repeat(g.mean(1), cols, 0)) * no).sum() < 0:
        no = -no
    tri = facing(co, no, grid_tris(rows, cols, closed))
    if uv is None:
        run = np.linalg.norm(np.diff(g, axis=0, prepend=g[:1]), axis=2).mean(1).cumsum()
        around = np.linalg.norm(np.diff(g, axis=1, prepend=g[:, :1]), axis=2).mean(0).cumsum()
        uv = np.stack(np.meshgrid(run, around, indexing="ij"), 2).reshape(-1, 2)
    part = Part(mat, co, no, tri, col, uv)
    parts = [flat_shaded(part) if sharp else part]
    for on, row, other in ((caps[0], 0, 1), (caps[1], -1, -2)):
        if on and closed:
            parts.append(cap(mat, g[row], g[row].mean(0) - g[other].mean(0), col))
    return parts


def cap(mat, ring, out, col):
    ring = arr(ring)
    n = np.cross(ring - ring.mean(0), np.roll(ring, -1, 0) - ring.mean(0)).sum(0)
    n = unit(n if n @ out > 0 else -n)
    k = len(ring)
    tri = arr([(0, i, i + 1) for i in range(1, k - 1)]).astype(int)
    no = np.tile(n, (k, 1))
    return Part(mat, ring, no, facing(ring, no, tri), col, ring[:, :2] - ring[0, :2])


def flat_shaded(p):
    co = p.co[p.tri].reshape(-1, 3)
    t = co.reshape(-1, 3, 3)
    n = np.repeat(unit(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])), 3, 0)
    return Part(p.mat, co, n, np.arange(len(co)), p.col[p.tri].reshape(-1, p.col.shape[1]), p.uv[p.tri].reshape(-1, 2))


def tube(mat, path, r, n=8, col=BLACK, caps=(True, True), squash=1.0):
    """A pipe along a path; `r` is one radius or one per point."""
    path = arr(path)
    t = unit(np.gradient(path, axis=0))
    r = np.broadcast_to(arr(r), (len(path),))
    side = arr((0, 0, 1)) if abs(t[0][2]) < 0.9 else arr((1, 0, 0))
    rings = []
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    for p, d, rr in zip(path, t, r):
        u = unit(np.cross(d, side))
        side = unit(np.cross(u, d))
        rings.append(p + rr * (np.cos(a)[:, None] * u + squash * np.sin(a)[:, None] * side))
    return skin(mat, rings, col, caps)


def beam(mat, path, w, h, r=0.02, col=BLACK, up=(0, 0, 1), arc=45):
    """A bar with a rounded w x h section (h along `up`) following a path: bumpers, rails, steps."""
    path = arr(path)
    sec = rounded([(-w / 2, -h / 2, r), (w / 2, -h / 2, r), (w / 2, h / 2, r), (-w / 2, h / 2, r)], 9, arc=arc)
    t = unit(np.gradient(path, axis=0))
    out = unit(np.cross(t, arr(up)))
    return skin(mat, [p + sec[:, :1] * o + sec[:, 1:] * arr(up) for p, o in zip(path, out)], col)


def bend(points, k=4):
    """A smooth path (Catmull-Rom) through a few points."""
    p = arr(points)
    q = np.concatenate([2 * p[:1] - p[1:2], p, 2 * p[-1:] - p[-2:-1]])
    out = []
    for i in range(len(p) - 1):
        a, b, c, d = q[i : i + 4]
        for t in np.arange(k) / k:
            out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t**2 + (3 * b - a - 3 * c + d) * t**3))
    return arr(out + [p[-1]])


def lathe(mat, profile, n=24, col=BLACK, crease=30, colours=None):
    """A profile of (radius, height) turned about z. Corners sharper than `crease` degrees stay sharp.
    The outside lies to the right of the walk along the profile: walk up an outer wall, inwards over a
    top, down an inner wall. One that starts on the axis and goes down or out is turned round here."""
    p = arr(profile)
    if p[0][0] == 0 and p[0][1] >= p[-1][1]:
        p, colours = p[::-1], colours[::-1] if colours is not None else None
    d = unit(np.diff(p, axis=0))
    rows = [(p[0], d[0], 0)]
    for i in range(1, len(p) - 1):
        same = d[i - 1] @ d[i] > math.cos(math.radians(crease))
        rows += [(p[i], unit(d[i - 1] + d[i]), i)] if same else [(p[i], d[i - 1], i), (p[i], d[i], i)]
    rows.append((p[-1], d[-1], len(p) - 1))
    a = np.linspace(0, 2 * np.pi, n + 1)
    c, s = np.cos(a), np.sin(a)
    co = np.concatenate([np.stack([q[0] * c, q[0] * s, np.full(n + 1, q[1])], 1) for q, _, _ in rows])
    no = np.concatenate([np.stack([t[1] * c, t[1] * s, np.full(n + 1, -t[0])], 1) for _, t, _ in rows])
    run = np.concatenate([[0], np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()])
    uv = np.concatenate([np.stack([a / (2 * np.pi), np.full(n + 1, run[i])], 1) for _, _, i in rows])
    tri = grid_tris(len(rows), n + 1, False)
    a_, b_, c_ = (co[tri[:, k]] for k in range(3))
    tri = tri[np.linalg.norm(np.cross(b_ - a_, c_ - a_), axis=1) > 1e-10]
    tint = col if colours is None else np.concatenate([rgba(colours[i], n + 1) for _, _, i in rows])
    return Part(mat, co, no, facing(co, no, tri), tint, uv)


def pillow(mat, size, r, col=BLACK, seg=2, shape=None):
    """A box with round edges of radius r. `shape` may bend the points; normals are then recomputed."""
    half = arr(size) / 2
    r = min(r, half.min() * 0.999)
    a = np.tan(np.linspace(0, np.pi / 4, seg + 1))
    parts = []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for sign in (1, -1):
            inner = half - r
            def rows(k):
                left = [(-inner[k], -t) for t in a[::-1]]
                return left + [(inner[k], t) for t in a]
            pts = [(cu, tu, cv, tv) for cu, tu in rows(u) for cv, tv in rows(v)]
            q = arr(pts)
            d = np.zeros((len(q), 3))
            d[:, axis], d[:, u], d[:, v] = sign, q[:, 1], q[:, 3]
            no = unit(d)
            co = no * r
            co[:, axis] += sign * inner[axis]
            co[:, u] += q[:, 0]
            co[:, v] += q[:, 2]
            k = 2 * seg + 2
            uv = np.stack([co[:, u], co[:, v]], 1)
            parts.append(Part(mat, co, no, facing(co, no, grid_tris(k, k, False)), col, uv))
    whole = join(parts)
    if shape is not None:
        whole = reshaped(whole, shape)
    return whole


def reshaped(p, shape, e=1e-3):
    """Bend a part's points with shape(points) and turn its normals with it."""
    t1 = unit(np.cross(p.no, np.where(np.abs(p.no[:, 2:3]) < 0.9, arr((0, 0, 1)), arr((1, 0, 0)))))
    t2 = np.cross(p.no, t1)
    co = shape(p.co)
    no = np.cross(shape(p.co + t1 * e) - co, shape(p.co + t2 * e) - co)
    no = unit(np.where((no * p.no).sum(1, keepdims=True) < 0, -no, no))
    return Part(p.mat, co, no, facing(co, no, p.tri), p.col, p.uv)


def indoors(parts):
    """Parts inside the car: no dust settles on them."""
    for p in parts:
        p.col[:, 3] = 0
    return parts


def join(parts):
    """Parts of one material as one part."""
    base = np.cumsum([0] + [len(p.co) for p in parts])
    cat = lambda k: np.concatenate([getattr(p, k) for p in parts])
    return Part(parts[0].mat, cat("co"), cat("no"), np.concatenate([p.tri + b for p, b in zip(parts, base)]), cat("col"), cat("uv"))


# ---------------------------------------------------------------- the body as a function


class Slab:
    """One rounded block of a body: side(x, z) half-width, top(x, y) height, nose and tail as (profile
    over z, plan curve over |y|), blended with radii (front corner, rear corner, top edge)."""

    def __init__(self, side, top, nose, tail, radii):
        self.side, self.top, self.nose, self.tail, self.radii = side, top, nose, tail, radii

    def field(self, x, y, z):
        e = 0.004
        ds = (self.side(x, z + e) - self.side(x, z - e)) / (2 * e)
        f = (y - self.side(x, z)) / np.sqrt(1 + ds**2)
        for (prof, plan), sign, r in ((self.nose, 1, self.radii[0]), (self.tail, -1, self.radii[1])):
            g = sign * (x - prof(z)) + plan(y)
            f = smax(f, g / np.sqrt(1 + slope(prof, z) ** 2 + slope(plan, y) ** 2), r)
        dt = (self.top(x + e, y) - self.top(x - e, y)) / (2 * e)
        r = self.radii[2]
        return smax(f, (z - self.top(x, y)) / np.sqrt(1 + dt**2), r(x) if callable(r) else r)


class Body:
    """The union of the lower body and the cabin, plus small dents and swellings along the normal."""

    def __init__(self, low, cab, seam=0.03, relief=None, foot=0.86):
        self.low, self.cab, self.seam, self.relief, self.foot = low, cab, seam, relief, foot

    def field(self, p):
        x, y, z = p[:, 0], np.abs(p[:, 1]), p[:, 2]
        f = self.low.field(x, y, z)
        if self.cab is not None:
            f = smin(f, np.maximum(self.cab.field(x, y, z), self.foot - z), self.seam)
        return f - self.relief(x, y, z) if self.relief else f

    def normal(self, p, e=0.0025):
        g = [self.field(p + e * a) - self.field(p - e * a) for a in np.eye(3)]
        n = unit(np.stack(g, 1))
        n[np.abs(p[:, 1]) < 1e-6, 1] = 0
        return unit(n)

    def lift(self, chart, uv, sink=0.0):
        """Points of a chart (2D) put on the surface: position, normal, found."""
        o, d, far = chart.ray(uv)
        t = np.linspace(1, 0, 60) * far
        val = np.stack([self.field(o + d * k) for k in t])
        hit = (val[1:] <= 0) & (val[:-1] > 0)
        i = hit.argmax(0)
        found = hit.any(0)
        a, b = t[i], t[i + 1]
        for _ in range(24):
            m = (a + b) / 2
            out = self.field(o + d * m[:, None]) > 0
            a, b = np.where(out, m, a), np.where(out, b, m)
        p = o + d * b[:, None]
        n = self.normal(p)
        return p + n * sink, n, found


class Flat:
    """A drawing plane: (a, b) is the point o + a u + b v, projected along d onto the body from `far`."""

    def __init__(self, o, u, v, d, far=2.0):
        self.o, self.u, self.v, self.d, self.far = arr(o), arr(u), arr(v), unit(arr(d)), far

    def ray(self, uv):
        o = self.o + uv[:, :1] * self.u + uv[:, 1:] * self.v
        return o, np.tile(self.d, (len(uv), 1)), self.far

    def flat(self, p):
        m = np.linalg.inv(np.stack([self.u, self.v, self.d], 1))
        return ((arr(p) - self.o) @ m.T)[:, :2]


class Wrap:
    """The belt round the car as one drawing: (s, z), s running from the middle of the nose round the
    left front corner, along the side and round to the middle of the tail, about in metres."""

    def __init__(self, front, back, y0=0.35, r=0.5):
        self.front, self.back, self.y0, self.r = front, back, y0, r
        q = r * math.pi / 2
        self.s1, self.s2 = y0, y0 + q
        self.s3 = self.s2 + front - back
        self.s4 = self.s3 + q
        self.end = self.s4 + y0

    def side(self, x):
        """s of a point on the car's side at x."""
        return self.s2 + self.front - x

    def rear(self, s):
        """s of a point s metres round from the middle of the tail."""
        return self.end - s

    def ray(self, uv):
        s, z = uv[:, 0], uv[:, 1]
        a = np.clip((s - self.s1) / self.r, 0, math.pi / 2) + np.clip((s - self.s3) / self.r, 0, math.pi / 2)
        x = np.where(s < self.s2, self.front, np.where(s > self.s3, self.back, self.front - (s - self.s2)))
        y = np.where(s < self.s1, s, np.where(s > self.s4, self.end - s, self.y0))
        d = np.stack([np.cos(a), np.sin(a), 0 * a], 1)
        return np.stack([x, y, z], 1), d, 1.3

    def flat(self, p):
        x, y, z = arr(p).T
        fore = np.where(y < self.y0, y, self.s1 + np.arctan2(y - self.y0, x - self.front) * self.r)
        aft = np.where(y < self.y0, self.end - y, self.s4 - np.arctan2(y - self.y0, self.back - x) * self.r)
        s = np.where(x > self.front, fore, np.where(x < self.back, aft, self.side(x)))
        return np.stack([s, z], 1)


# ---------------------------------------------------------------- panels


def scatter(lift, ok, lo, hi, cell, least, tol):
    """Points for the inside of a panel: a grid whose cells are halved, across the bend, wherever the
    surface turns by more than `tol` degrees over a cell."""
    n = np.maximum(np.ceil((hi - lo) / cell).astype(int), 1)
    size = np.tile((hi - lo) / n, (n[0] * n[1], 1))
    c = np.stack(np.meshgrid(np.arange(n[0]), np.arange(n[1]), indexing="ij"), 2).reshape(-1, 2) * size + lo
    corner = arr(((0, 0), (1, 0), (1, 1), (0, 1), (0.5, 0.5)))
    points = {}
    while len(c):
        q = (c[:, None] + corner * size[:, None]).reshape(-1, 2)
        good = ok(q)
        no = np.full((len(q), 3), np.nan)
        if good.any():
            _, nn, found = lift(q[good])
            no[good] = np.where(found[:, None], nn, np.nan)
        no = no.reshape(-1, 5, 3)
        dot = lambda i, j: np.degrees(np.arccos(np.clip((no[:, i] * no[:, j]).sum(1), -1, 1)))
        worst = lambda pairs: np.nan_to_num(np.nanmax(np.stack([dot(i, j) for i, j in pairs] + [np.zeros(len(c))]), 0))
        bend_u, bend_v, mid = worst([(0, 1), (3, 2)]), worst([(1, 2), (0, 3)]), 1.6 * worst([(4, k) for k in range(4)])
        su, sv = size[:, 0] > least, size[:, 1] > least
        cut_u = su & ((bend_u > tol) & (bend_u >= bend_v) | (mid > tol) & (bend_u >= bend_v) | (bend_u > tol) & ~sv)
        cut_v = sv & ~cut_u & (np.maximum(bend_v, mid) > tol)
        done = ~(cut_u | cut_v)
        for p, g, z in zip(q.reshape(-1, 5, 2)[done], good.reshape(-1, 5)[done], size[done]):
            for k in np.flatnonzero(g[:4]):
                key = (round(p[k][0], 4), round(p[k][1], 4))
                points[key] = np.minimum(points.get(key, 9.0), z)
        half = size * np.where(cut_u[:, None], (0.5, 1), (1, 0.5))
        step = np.where(cut_u[:, None], (1, 0), (0, 1)) * half
        c, size = np.concatenate([c[~done], (c + step)[~done]]), np.concatenate([half[~done]] * 2)
    if not points:
        return np.zeros((0, 2)), np.zeros((0, 2))
    return arr(list(points)), arr(list(points.values()))


def thin(lift, line, closed, tol=0.0012, longest=0.17):
    """The line with the points dropped that do not show: less than `tol` off once lifted."""
    if len(line) < 5:
        return line
    ring = np.concatenate([line, line[:1]]) if closed else line
    p, n, _ = lift(ring)
    keep, todo = {0, len(ring) - 1}, [(0, len(ring) - 1)]
    if closed:
        half = len(ring) // 2
        keep, todo = keep | {half}, [(0, half), (half, len(ring) - 1)]
    while todo:
        i, j = todo.pop()
        if j - i < 2:
            continue
        d = p[j] - p[i]
        long = np.linalg.norm(d)
        k = np.arange(i + 1, j)
        t = np.clip(((p[k] - p[i]) @ d) / max(long**2, 1e-12), 0, 1)
        off = np.linalg.norm(p[k] - p[i] - t[:, None] * d, axis=1)
        m = i + 1 + int(off.argmax())
        if off.max() < tol and long < longest and n[i] @ n[j] > 0.94:
            continue
        m = m if off.max() >= tol else (i + j) // 2
        keep.add(m)
        todo += [(i, m), (m, j)]
    index = sorted(keep)
    return line[index[:-1] if closed else index]


class Slit:
    """A shut line on a panel: a polyline in the drawing, `width` metres wide."""

    def __init__(self, line, width=0.006, closed=False):
        self.line, self.width, self.closed = arr(line), width, closed

    def edges(self):
        return side_steps(self.line, self.width / 2, self.closed)

    def covers(self, q):
        return distance(self.line, q, self.closed) < self.width / 2 * 0.97


def panel(lift, outer, holes=(), slits=(), lines=(), cell=0.2, least=0.028, tol=13.0, mat="CarPaint", col=(1, 1, 0), uv=None, step=0.06):
    """The surface inside `outer`, without the holes and slits, as one part. `lines` are extra edges.
    Edges get a point every `step` so that they follow the bend; those that do not show go again."""
    loops = [thin(lift, resample(arr(l), step), True) for l in [outer, *holes]]
    slits = [Slit(thin(lift, s.line, s.closed), s.width, s.closed) for s in slits]
    closed = loops + [e for s in slits for e in s.edges()]
    opens = [thin(lift, arr(l), False) for l in lines]

    def ok(q):
        keep = inside(loops[0], q)
        for h in loops[1:]:
            keep &= ~inside(h, q)
        for s in slits:
            keep &= ~s.covers(q)
        return keep

    def near(q):
        return np.min([distance(l, q, True) for l in closed] + [distance(l, q, False) for l in opens], axis=0)

    pts, size = scatter(lift, ok, loops[0].min(0) - 1e-3, loops[0].max(0) + 1e-3, cell, least, tol)
    if len(pts):
        pts = pts[near(pts) > np.maximum(0.45 * size.min(1), 0.006)]
    verts, edges = [], []
    for l, ring in [(l, True) for l in closed] + [(l, False) for l in opens]:
        b, k = sum(map(len, verts)), len(l)
        edges += [(b + i, b + (i + 1) % k) for i in range(k if ring else k - 1)]
        verts.append(l)
    allv = np.concatenate(verts + [pts])
    v, _, f, *_ = delaunay_2d_cdt([Vector(p) for p in allv], edges, [], 0, 1e-5)
    v, f = arr([tuple(p) for p in v]), np.array([t[:3] for t in f], dtype=int)
    f = f[ok(v[f].mean(1))]
    co, no, found = lift(v)
    f = f[found[f].all(1)]
    used, index = np.unique(f, return_inverse=True)
    co, no, v = co[used], no[used], v[used]
    p = Part(mat, co, no, facing(co, no, index.reshape(-1, 3)), col, v if uv is None else uv(v, co))
    p.flat = v
    return p


def borders(p):
    """Directed edges with a triangle on one side only."""
    e = np.concatenate([p.tri[:, [0, 1]], p.tri[:, [1, 2]], p.tri[:, [2, 0]]])
    n = len(p.co)
    key, back = e[:, 0] * n + e[:, 1], e[:, 1] * n + e[:, 0]
    return e[~np.isin(key, back)]


def hem(p, depth=0.014, r=0.002, skip=None, col=None, mat=None):
    """Round a panel's free edges and turn them inwards by `depth` (a number or a function of points)."""
    e = borders(p)
    mid = (p.co[e[:, 0]] + p.co[e[:, 1]]) / 2
    keep = np.abs(mid[:, 1]) > 1e-4
    if skip is not None:
        keep &= ~skip(mid)
    e = e[keep]
    n = len(p.co)
    out = np.zeros((n, 3))
    d = unit(np.cross(p.co[e[:, 1]] - p.co[e[:, 0]], (p.no[e[:, 0]] + p.no[e[:, 1]]) / 2))
    np.add.at(out, e[:, 0], d)
    np.add.at(out, e[:, 1], d)
    used = np.unique(e)
    b = out[used]
    b[np.abs(p.co[used, 1]) < 1e-5, 1] = 0
    b = unit(b)
    index = np.full(n, -1)
    index[used] = np.arange(len(used))
    k = len(used)
    base, no = p.co[used].copy(), p.no[used]
    p.co[used] = base - b * r
    deep = depth(base) if callable(depth) else np.full(k, depth)
    tint = p.col[used] if col is None else rgba(col, k)
    a, c = index[e[:, 0]], index[e[:, 1]]
    if mat is None:
        co, nn, rows = np.concatenate([p.co[used], base - no * deep[:, None]]), np.concatenate([no, b]), [(0, k)]
        cc = np.concatenate([tint, tint * arr((0.2, 0.2, 0.2, 0))])
    else:
        co, nn, rows, cc = np.concatenate([p.co[used], base - no * deep[:, None]]), np.concatenate([b, b]), [(0, k)], np.tile(tint, (2, 1))
    tri = np.concatenate([np.concatenate([np.stack([a + u, a + w, c + w], 1), np.stack([a + u, c + w, c + u], 1)]) for u, w in rows])
    return Part(mat or p.mat, co, nn, facing(co, nn, tri), cc, np.tile(p.uv[used], (len(co) // k, 1)))


def ribbon(lift, line, width, sink, closed=False, col=VOID, mat="CarTrim"):
    """A strip along a line at a depth: the dark bottom of a shut line, or a moulding when raised."""
    line = thin(lift, arr(line), closed, 0.003)
    e = side_steps(line, width / 2, closed)
    a, b = e if closed else (e[0][: len(line)], e[0][len(line) :][::-1])
    pa, na, fa = lift(a)
    pb, nb, fb = lift(b)
    n = len(a)
    co = np.concatenate([pa + na * sink, pb + nb * sink])
    no = np.concatenate([na, nb])
    i = np.arange(n if closed else n - 1)
    j = (i + 1) % n
    good = fa[i] & fa[j] & fb[i] & fb[j]
    i, j = i[good], j[good]
    tri = np.concatenate([np.stack([i, j, j + n], 1), np.stack([i, j + n, i + n], 1)])
    whole = Part(mat, co, no, facing(co, no, tri), col, np.concatenate([a, b]))
    return whole.where(np.ones(len(whole.tri), bool))


def flow(car, height, offsets, x0, x1, step=0.15):
    """Lines along a car's side at height(x) + each offset: triangle edges that follow a crease."""
    x = np.linspace(x0, x1, max(2, round(abs(x1 - x0) / step) + 1))
    return [np.stack([car.wrap.side(x), height(x) + o], 1) for o in offsets]


def well_edges(car, half, z0, z1, dy, dz, rear=True):
    """Lines round a recess for a number plate: half-width at its floor, and how far its walls lean out."""
    s = car.wrap.rear if rear else (lambda y: y)
    box = lambda h, a, b: resample(arr([(s(0.0), a), (s(h), a), (s(h), b), (s(0.0), b)]), 0.1, False)
    return [box(half, z0, z1), box(half + dy, z0 - dz, z1 + dz)]


# ---------------------------------------------------------------- writing


COLOURS = {
    "CarPaint": (0.8, 0.8, 0.8, 1), "CarGlass": (0.03, 0.04, 0.04, 0.5), "CarTrim": (0.03, 0.03, 0.03, 1),
    "CarTyre": (0.03, 0.03, 0.03, 1), "CarRim": (0.6, 0.6, 0.62, 1), "CarLamp": (0.6, 0.02, 0.02, 1), "CarPlate": (0.9, 0.9, 0.9, 1),
}


def material(name, colours):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = colours[name]
    return m


def to_object(name, parts, colours=COLOURS):
    """One mesh object with a surface per material, custom normals, vertex colours and UVs."""
    mats = [m for m in colours if any(p.mat == m for p in parts)]
    whole = [join([p for p in parts if p.mat == m]) for m in mats]
    base = np.cumsum([0] + [len(p.co) for p in whole])
    co, no, uv, col = (np.concatenate([getattr(p, k) for p in whole]) for k in ("co", "no", "uv", "col"))
    tri = np.concatenate([p.tri + b for p, b in zip(whole, base)])
    surface = np.repeat(np.arange(len(whole)), [len(p.tri) for p in whole]).astype(np.int32)
    once = np.sort(np.unique(np.sort(tri, 1), axis=0, return_index=True)[1])  # Blender refuses a triangle that is there twice
    tri, surface = tri[once], surface[once]
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], tri.tolist())
    me.polygons.foreach_set("material_index", surface)
    for m in mats:
        me.materials.append(material(m, colours))
    me.uv_layers.new(name="UVMap").data.foreach_set("uv", uv[tri.ravel()].ravel().astype(np.float32))
    attr = me.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", col.ravel().astype(np.float32))
    me.color_attributes.render_color_index = me.color_attributes.active_color_index = 0
    me.normals_split_custom_set_from_vertices(unit(no).tolist())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def save(ob, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    for o in bpy.context.scene.objects:
        o.select_set(o == ob)
    bpy.ops.export_scene.gltf(
        filepath=str(path), export_format="GLB", use_selection=True, export_yup=True, export_normals=True,
        export_texcoords=True, export_materials="EXPORT", export_vertex_color="NAME", export_vertex_color_name="Color",
        export_animations=False,
    )


# ---------------------------------------------------------------- a car, piece by piece

TOP = Flat((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1))
FRONT = Flat((0, 0, 0), (0, 1, 0), (0, 0, 1), (1, 0, 0), 2.4)
REAR = Flat((0, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), 2.6)
RED, AMBER, CLEAR = (0.42, 0.008, 0.01), (0.75, 0.22, 0.01), (0.62, 0.62, 0.62)
CHROME = (1, 1, 1)


class Car:
    """What the piece builders share: the body function, the drawing round it, axles and tyres."""

    def __init__(self, body, wrap, axles, tyre, width, track, arch, floor=0.2):
        self.body, self.wrap, self.axles, self.tyre, self.width = body, wrap, axles, tyre, width
        self.track, self.arch, self.floor, self.parts = track, arch, floor, []

    def on(self, uv, sink=0.0):
        return self.body.lift(self.wrap, uv, sink)

    def over(self, chart):
        return lambda uv, sink=0.0: self.body.lift(chart, uv, sink)

    def sunk(self, sink, chart=None):
        return lambda uv: self.body.lift(chart or self.wrap, uv, sink)

    def x(self, pts):
        """Side-view (x, z[, r]) corners as drawing (s, z[, r]) corners."""
        return [(self.wrap.side(p[0]), *p[1:]) for p in pts]

    def to_wrap(self, chart, line):
        """A line of another drawing, on the wrap-round drawing."""
        return self.wrap.flat(self.body.lift(chart, arr(line))[0])

    def add(self, *parts):
        for p in parts:
            self.parts += p if isinstance(p, list) else [p]


def half_inset(loop, d):
    """A half outline (closed along y = 0, the second or first coordinate) shrunk, still touching the middle."""
    axis = 1 if (np.abs(loop[:, 1]) < 1e-6).sum() >= 2 else 0
    g = grow(loop, -d)
    g[np.abs(loop[:, axis]) < 1e-6, axis] = 0
    return g


def lower_edge(car, z_front, z_sill, z_rear):
    """The bottom of the wrap drawing from the tail to the nose, over both wheel arches."""
    w = car.wrap
    out = [(w.end, z_rear)]
    for x, z in ((car.axles[1], z_rear), (car.axles[0], z_sill)):
        c, r = arr((w.side(x), car.tyre + 0.01)), car.arch
        z1 = z_sill if x == car.axles[1] else z_front
        a0, a1 = math.asin((z - c[1]) / r), math.pi - math.asin((z1 - c[1]) / r)
        out += [c + r * arr((math.cos(a), math.sin(a))) for a in np.linspace(a0, a1, 25)]
    return resample(arr(out + [(0, z_front)]), 0.07, False)


def arch_lip(car, p):
    """How far a free edge turns in: more round the wheels."""
    r = np.min([np.hypot(p[:, 0] - x, p[:, 2] - car.tyre - 0.01) for x in car.axles], axis=0)
    return np.where(r < car.arch + 0.006, 0.03, 0.013)


def pillar_line(car, side, screen, z0, z1, d, n=14):
    """The windscreen's edge as (y, z): `d` inside the cabin's side surface, on the screen."""
    prof, plan = screen
    z = np.linspace(z0, z1, n)
    y = np.full(n, 0.6)
    for _ in range(30):
        y = side(prof(z) - plan(y), z) - d
    return np.stack([y, z], 1)


def shut(car, *lines, width=0.0055):
    """Shut lines on the wrap drawing and their dark bottoms."""
    slits = [Slit(l, width, closed) for l, closed in lines]
    for l, closed in lines:
        car.add(*both([ribbon(car.on, l, 0.03, -0.0125, closed)]))
    return slits


def side_windows(car, opening, panes, gloss=(0.006, 0.006, 0.007)):
    """Rubber and black pillars filling the window opening, with the panes set into them."""
    trim = panel(car.sunk(-0.002), grow(opening, 0.0005), [grow(p, -0.006) for p in panes], mat="CarTrim", col=gloss, tol=9, cell=0.3)
    car.add(*both([trim, hem(trim, 0.012, 0.002)]))
    for p in panes:
        glass = panel(car.sunk(-0.007), p, mat="CarGlass", col=(0, 0, 0), cell=0.2, tol=8)
        glass.uv = np.stack([glass.co[:, 0], glass.co[:, 2] + 9], 1)
        car.add(*both([glass]))


def framed_glass(car, chart, outline, band, sink=-0.004, tint=0.0):
    """A bonded screen (half, touching y = 0) with a black frit border `band` wide."""
    inner = half_inset(outline, band)
    p = panel(car.sunk(sink, chart), outline, lines=[np.concatenate([inner, inner[:1]])], mat="CarGlass", col=(0, 0, tint), cell=0.2, tol=5)
    clear = inside(inner, p.flat[p.tri].mean(1))
    parts = both([p.where(clear), p.where(~clear, col=(1, 0, 0))])
    foot, top = p.co[p.co[:, 2].argmin()], p.co[p.co[:, 2].argmax()]
    steep = np.linalg.norm((top - foot)[[0, 2]]) / (top - foot)[2]
    for q in parts:
        q.uv = np.column_stack([q.co[:, 1], (q.co[:, 2] - foot[2]) * steep if chart is FRONT else q.co[:, 2] + 9])
    car.add(parts)
    return p


def wheel_well(car, x, inner=0.42, col=BLACK):
    """The dark liner over a wheel."""
    a = np.radians(np.linspace(-14, 194, 15))
    r = car.arch + 0.012
    ring = lambda y, k: np.stack([x + k * r * np.cos(a), np.full(15, y), car.tyre + 0.01 + k * r * np.sin(a)], 1)
    outer = car.track - 0.02
    liner = skin("CarTrim", [ring(outer, 1), ring(inner, 1)], col, closed=False)[0]
    liner.no = -liner.no if (liner.no[7][2] > 0) else liner.no
    liner.tri = facing(liner.co, liner.no, liner.tri)
    back = cap("CarTrim", ring(inner, 1), arr((0, 1, 0)), col)
    return both([liner, back])


def tyre(r, w, rim, n=22):
    """A tyre lying in the xy plane, its outer face up (z), flattened later where it stands."""
    h = w / 2
    side = [(rim - 0.004, h - 0.016), (rim + 0.012, h - 0.006), (rim + 0.55 * (r - rim), h), (r - 0.02, h - 0.008), (r - 0.006, h - 0.021), (r - 0.0008, h - 0.036)]
    tread = [(r, 0.62 * h * 0.5 + 0.006), (r - 0.007, 0.31 * h + 0.003), (r - 0.007, 0.31 * h - 0.005), (r, 0.31 * h - 0.008)]
    back = [(p, -z) for p, z in tread[::-1] + side[::-1][:1] + side[3:4]]
    return lathe("CarTyre", (side + tread + back + [(rim, -h + 0.02)])[::-1], n, (1, 1, 1), crease=38)


class Dish:
    """A wheel face as a height field over (x, y): `rise(radius, angle)`; lifts like a body does."""

    def __init__(self, rise):
        self.rise = rise

    def __call__(self, uv):
        h = lambda q: self.rise(np.hypot(q[:, 0], q[:, 1]), np.arctan2(q[:, 1], q[:, 0]))
        e = 0.0015
        gx = (h(uv + (e, 0)) - h(uv - (e, 0))) / (2 * e)
        gy = (h(uv + (0, e)) - h(uv - (0, e))) / (2 * e)
        return np.column_stack([uv, h(uv)]), unit(np.column_stack([-gx, -gy, np.ones(len(uv))])), np.ones(len(uv), bool)


def spun(points, k, n):
    return points @ arr(((math.cos(2 * math.pi * k / n), math.sin(2 * math.pi * k / n)), (-math.sin(2 * math.pi * k / n), math.cos(2 * math.pi * k / n))))


def alloy(rim, w, spokes=5, split=0.0, col=CHROME):
    """An alloy wheel face with `spokes` spokes, brake disc, nuts and cap; z up is outwards."""
    top = w / 2 - 0.012
    def rise(p, a):
        dish = np.interp(p, [0, 0.05, 0.09, rim * 0.8, rim], [top - 0.012, top - 0.012, top - 0.02, top - 0.007, top - 0.004])
        crown = 0.006 * np.cos(a * spokes) * ramp(0.05, 0.1, p) * ramp(rim, rim * 0.85, p)
        return dish + crown
    half = math.pi / spokes
    r0, r1 = 0.074, rim - 0.018
    g0, g1 = half - 0.018 / r0, half - 0.026 / r1
    arc = lambda r, a0, a1, k: [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(a0, a1, k)]
    window = rounded(arc(r1, half - g1, half + g1, 5) + [(r0 * math.cos(half + g0), r0 * math.sin(half + g0), 0.014), (r0 * math.cos(half - g0), r0 * math.sin(half - g0), 0.014)], 0.07, arc=45)
    holes = [spun(window, k, spokes) for k in range(spokes)]
    if split:
        slot = rounded([(0.085, -split * 0.35, 0.003), (rim - 0.03, -split, 0.006), (rim - 0.03, split, 0.006), (0.085, split * 0.35, 0.003)], 0.08, arc=60)
        holes += [spun(slot, k, spokes) for k in range(spokes)]
    edge = oval(0, 0, rim - 0.004, rim - 0.004, 28)
    face = panel(Dish(rise), edge, holes, cell=0.09, least=0.028, tol=20, mat="CarRim", col=col)
    parts = [hem(face, 0.028, 0.0025, skip=lambda m: np.hypot(m[:, 0], m[:, 1]) > rim - 0.02), face]
    parts.append(lathe("CarRim", [(rim - 0.006, top - 0.005), (rim + 0.002, top + 0.002), (rim + 0.005, top - 0.002), (rim + 0.003, top - 0.012)][::-1], 24, col, 50))
    parts.append(lathe("CarRim", [(rim - 0.003, top - 0.006), (rim - 0.012, top - 0.03), (rim - 0.02, -w / 2 + 0.02)], 20, (0.35, 0.35, 0.35), 40))
    parts.append(lathe("CarTrim", [(0.0, top - 0.0095), (0.026, top - 0.01), (0.029, top - 0.013)], 14, PLASTIC, 30))
    for k in range(spokes):
        c = spun(arr(((0.05 * math.cos(half), 0.05 * math.sin(half)),)), k, spokes)[0]
        parts.append(lathe("CarTrim", [(0.0, top - 0.005), (0.0075, top - 0.006), (0.0085, top - 0.02)], 6, GREY, 30).moved(by=(*c, 0)))
    return parts + brake(rim, w)


def brake(rim, w):
    """A brake disc, its hub and caliper behind a wheel face, and a dark plate that closes the view."""
    top = w / 2
    disc = lathe("CarRim", [(0.0, top - 0.05), (0.066, top - 0.05), (0.068, top - 0.066), (0.127, top - 0.066), (0.127, top - 0.08)], 18, (0.5, 0.47, 0.44), 30)
    back = lathe("CarTrim", [(0.0, top - 0.1), (rim - 0.012, top - 0.1)], 14, VOID)
    caliper = pillow("CarTrim", (0.05, 0.13, 0.05), 0.012, (0.05, 0.05, 0.05), 1).moved(by=(-0.112, 0.03, top - 0.066))
    return [disc, back, caliper]


def cover(rim, w, slots=9, col=(0.75, 0.75, 0.76)):
    """A plastic wheel trim over a steel wheel, with a ring of slots."""
    top = w / 2 - 0.006
    rise = lambda p, a: np.interp(p, [0, 0.03, 0.055, 0.1, rim * 0.86, rim], [top - 0.008, top - 0.008, top - 0.014, top - 0.004, top - 0.004, top - 0.014]) + 0.004 * np.cos(a * slots + math.pi) * bump(p - 0.135, 0.035)
    half = math.pi / slots
    slot = rounded([(rim * 0.86, -rim * half * 0.52, 0.012), (rim * 0.86, rim * half * 0.52, 0.012), (0.098, 0.098 * half * 0.35, 0.008), (0.098, -0.098 * half * 0.35, 0.008)], 0.08, arc=50)
    face = panel(Dish(rise), oval(0, 0, rim, rim, 40), [spun(slot, k, slots) for k in range(slots)], cell=0.07, least=0.02, tol=14, mat="CarRim", col=col)
    plate = lathe("CarTrim", [(0.0, top - 0.04), (rim - 0.012, top - 0.03)][::-1], 20, (0.015, 0.015, 0.016))
    nuts = [lathe("CarTrim", [(0.0, top - 0.004), (0.008, top - 0.005), (0.009, top - 0.013)], 6, GREY, 30).moved(by=(*spun(arr(((0.042, 0),)), k, 4)[0], 0)) for k in range(4)]
    return [face, hem(face, 0.014, 0.002), plate, lathe("CarTrim", [(rim - 0.002, top - 0.012), (rim - 0.012, -w / 2 + 0.02)], 24, BLACK), *nuts]


def stand(part, r):
    """Press a tyre flat where it meets the road."""
    low = part.co[:, 2] < 0.004
    part.co[low, 2] = 0.0
    return part


def wheels(car, face, rim, steer=0.0, spin=(10, 37, 55, 80)):
    """Four wheels: `face` parts lie in xy with z outwards; each is spun differently."""
    rubber = tyre(car.tyre + 0.004, car.width, rim)
    y = car.track - car.width / 2
    for i, (x, sign) in enumerate([(x, s) for x in car.axles for s in (1, -1)]):
        lay = turn("x", -90 * sign) @ turn("z", spin[i])
        if i < 2:
            lay = turn("z", steer) @ lay
        at = (x, sign * y, car.tyre)
        car.add(stand(rubber.moved(lay, at), car.tyre), [p.moved(lay, at) for p in face])


# ---------------------------------------------------------------- lamps, plates, mirrors, interior


def headlamp(car, outline, bulbs, bezel=(0.02, 0.02, 0.022), strip=None, depth=0.055):
    """A lamp in a hole of the wrap drawing: a bowl with reflectors at `bulbs` (s, z, radius) under a clear cover."""
    n = len(outline)
    inner = grow(outline, -0.016)
    lip, _, _ = car.on(grow(outline, 0.002), -0.004)
    deep, _, _ = car.on(inner, -depth)
    wall = skin("CarTrim", [np.concatenate([lip, lip[:1]]), np.concatenate([deep, deep[:1]])], bezel, closed=False)[0]
    middle = np.concatenate([lip, deep]).mean(0)
    wall.no = np.where(((middle - wall.co) * wall.no).sum(1, keepdims=True) < 0, -wall.no, wall.no)
    wall.tri = facing(wall.co, wall.no, wall.tri)
    back = panel(car.sunk(-depth), inner, mat="CarTrim", col=bezel, cell=0.2, tol=15)
    glass = panel(car.sunk(-0.001), grow(outline, -0.001), mat="CarGlass", col=(0, 1, 0), cell=0.14, tol=12, uv=lambda v, co: v + (0, 9))
    car.add(*both([wall, back, glass]))
    for s, z, r in bulbs:
        car.add(*both(reflector(car, s, z, r, depth)))
    if strip is not None:
        car.add(*both([ribbon(car.on, strip, 0.012, -depth * 0.35, col=CLEAR, mat="CarLamp")]))
    return outline


def classic_lamp(car, outline, depth=0.05, bulb=None):
    """An older lamp: one chrome dish filling the hole, a bulb, a clear fluted cover (blue vertex colour = flutes)."""
    middle, reach = (outline.max(0) + outline.min(0)) / 2, (outline.max(0) - outline.min(0)) / 2
    def bowl(uv):
        k = np.clip((((uv - middle) / reach) ** 2).sum(1), 0, 1)
        p, n, _ = car.on(uv)
        return p - n * (0.008 + depth * (1 - k))[:, None]
    def lift(uv, e=2e-3):
        _, n, found = car.on(uv)
        a, b = bowl(uv + (e, 0)) - bowl(uv - (e, 0)), bowl(uv + (0, e)) - bowl(uv - (0, e))
        m = unit(np.cross(a, b))
        return bowl(uv), np.where((m * n).sum(1, keepdims=True) < 0, -m, m), found
    back = panel(lift, grow(outline, 0.003), mat="CarRim", col=CHROME, cell=0.1, least=0.03, tol=22)
    glass = panel(car.sunk(-0.001), grow(outline, -0.001), mat="CarGlass", col=(0, 1, 1), cell=0.14, tol=12, uv=lambda v, co: v + (0, 9))
    car.add(*both([back, glass, ribbon(car.on, grow(outline, -0.004), 0.012, -0.004, True, BLACK)]))
    p, _, _ = car.on(arr((bulb if bulb is not None else middle,)))
    car.add(*both([lathe("CarLamp", [(0.017, -0.03), (0.017, 0.004), (0.01, 0.014), (0, 0.016)], 8, CLEAR, 40).moved(turn("y", 90), p[0] - (0.035, 0, 0))]))


def reflector(car, s, z, r, depth):
    """A chrome bowl with a bulb, facing forwards."""
    p, n, _ = car.on(arr(((s, z),)))
    p = p - arr((0.012 + 1.15 * r * math.sqrt(1 - n[0][0] ** 2) / max(n[0][0], 0.3), 0, 0))
    bowl = lathe("CarRim", [(r * 1.08, 0.004), (r, 0.004), (r * 0.93, -0.012), (r * 0.7, -0.028), (r * 0.38, -0.038), (0, -0.041)], 14, CHROME, 40)
    ring = lathe("CarRim", [(r * 1.08, -0.05), (r * 1.08, 0.004)], 14, (0.5, 0.5, 0.5), 40)
    bulb = lathe("CarLamp", [(r * 0.27, -0.036), (r * 0.27, -0.012), (r * 0.17, -0.003), (0, 0)], 8, CLEAR, 40)
    m = turn("z", 6) @ turn("y", 90)
    return [q.moved(m, p[0]) for q in (bowl, ring, bulb)]


def tail_lamp(car, outline, zones, sink=0.004):
    """A rear lamp: glossy cover in coloured zones; `zones` is a list of (polygon, colour)."""
    p = panel(car.sunk(sink), grow(outline, -0.002), lines=[np.concatenate([z, z[:1]]) for z, _ in zones], mat="CarLamp", col=RED, cell=0.14, tol=11)
    mid = p.flat[p.tri].mean(1)
    left = np.ones(len(mid), bool)
    car.add(*both([hem(p, 0.02, 0.003)]))
    for z, colour in zones:
        here = inside(z, mid) & left
        left &= ~here
        car.add(*both([p.where(here, col=colour)]))
    car.add(*both([p.where(left)]))
    return outline


def grille(car, outline, depth=0.035, bars=(), mesh=(0.006, 0.006, 0.0065), bar_col=PLASTIC, bar=0.012):
    """What fills an air intake: a dark back and slats along the lines of `bars` (drawing lines)."""
    back = panel(car.sunk(-depth), grow(outline, 0.004), mat="CarTrim", col=mesh, cell=0.3, tol=15)
    car.add(*both([back]))
    for line in bars:
        front, n, _ = car.on(line, -0.008)
        car.add(*both(tube("CarTrim", front, bar / 2, 6, bar_col, (False, False), 1.0)))
    return outline


def plate(at, tilt, facing_back=False):
    """A number plate 52 x 11 cm: UV 0..1 with the letters drawn by the material (car_plate.gdshader)."""
    w, h = 0.52, 0.112
    fy, fz = arr((-1, 1, 1, -1)) * (w / 2 + 0.008), arr((-1, -1, 1, 1)) * (h / 2 + 0.008)
    p = skin("CarTrim", [np.stack([np.full(4, x), fy, fz], 1) for x in (-0.003, 0.0035)], PLASTIC, sharp=True)
    y, z = arr((-1, 1, 1, -1)) * w / 2, arr((-1, -1, 1, 1)) * h / 2
    co = np.stack([np.full(4, 0.0045), y, z], 1)
    face = Part("CarPlate", co, np.tile((1.0, 0, 0), (4, 1)), [(0, 1, 2), (0, 2, 3)], (1, 1, 1), [(0, 0), (1, 0), (1, 1), (0, 1)])
    m = turn("z", 180 if facing_back else 0) @ turn("y", tilt)
    return [q.moved(m, at) for q in [*p, face]]


def mirror(car, x, z, reach, size=(0.13, 0.17, 0.12), mat="CarPaint", col=(1, 1, 0), lamp=True):
    """A door mirror: a rounded shell tapering forwards, its glass set back in a black rim, on a foot."""
    length, w, h = size
    y = reach - w / 2
    def ring(back, k, power=2.7):
        o = oval(0, 0, k * w / 2, k * h / 2, 18, power)
        taper = 1 - 0.13 * (o[:, 0] / (w / 2))
        sweep = back - 0.035 * ((o[:, 0] / (w / 2) + 1) / 2) ** 2
        return np.stack([x + sweep, y + o[:, 0], z + o[:, 1] * taper], 1)
    shell = skin(mat, [ring(length * f - 0.05, k) for f, k in ((1.0, 0.25), (0.97, 0.5), (0.86, 0.75), (0.65, 0.92), (0.35, 0.995), (0.0, 1.0))], col, (True, False))
    rim = skin("CarTrim", [ring(-0.05, 1.0), ring(-0.056, 0.97), ring(-0.054, 0.9), ring(-0.046, 0.88)], BLACK, (False, False))
    glass = cap("CarTrim", ring(-0.047, 0.885), arr((-1, 0, 0)), (0.3, 0.33, 0.36))
    foot = pillow("CarTrim", (0.075, 0.12, 0.035), 0.016, PLASTIC, 1).moved(turn("x", 12), (x + 0.01, y - w / 2 - 0.02, z - h / 2 + 0.012))
    parts = [*shell, *rim, glass, foot]
    if lamp:
        line = ring(0.05, 0.965)[[1, 0, 17, 16]] + (0.004, 0.002, 0)
        parts += tube("CarLamp", line, 0.006, 5, (0.8, 0.3, 0.03))
    return both(parts)


def handle(car, x, z, mat="CarPaint", col=(1, 1, 0), length=0.19):
    """A pull handle standing off the door over a dark scoop."""
    s = car.wrap.side(x)
    p, n, _ = car.on(arr(((s, z),)))
    grip = pillow(mat, (length, 0.024, 0.026), 0.011, col, 1, lambda q: np.column_stack([q[:, 0], q[:, 1] - 0.45 * q[:, 0] ** 2, q[:, 2] * (1 - 1.2 * np.abs(q[:, 0]))]))
    scoop = panel(car.sunk(0.0012), oval(s, z - 0.002, 0.05, 0.026, 14), mat="CarTrim", col=(0.006, 0.006, 0.006), cell=0.2)
    tilt = turn("x", math.degrees(math.atan2(n[0][2], n[0][1])))
    return both([grip.moved(tilt, p[0] + n[0] * 0.022), scoop])


def frame(n):
    """A rotation taking z to n."""
    n = unit(arr(n))
    u = unit(np.cross((0, 1, 0) if abs(n[1]) < 0.9 else (1, 0, 0), n))
    return np.stack([u, np.cross(n, u), n], 1)


def aerial(car, x, y=0.0, length=0.17, lean=74):
    """A short roof aerial on a rubber foot."""
    p, n, _ = car.body.lift(TOP, arr(((x, y),)))
    a = math.radians(lean)
    tip = p[0] + length * arr((-math.sin(a), 0, math.cos(a)))
    foot = pillow("CarTrim", (0.07, 0.03, 0.022), 0.01, BLACK, 1).moved(by=p[0] + (0, 0, 0.006))
    return [foot, *tube("CarTrim", [p[0] + (0, 0, 0.012), tip], [0.004, 0.0025], 5, BLACK)]


def wipers(car, foot, span=0.54):
    """Two wipers at rest on the windscreen; `foot` is the height of its lower edge."""
    def blade(y0, y1, rise):
        ys = np.linspace(y0, y1, 7)
        line = np.stack([ys, foot + 0.02 + rise * ((y0 - ys) / (y0 - y1)) + 0.03 * (np.abs(ys) / 0.6) ** 2], 1)
        p, n, _ = car.body.lift(FRONT, line)
        rubber = tube("CarTrim", (p + n * 0.009)[2:], 0.006, 5, BLACK)
        arm = tube("CarTrim", [p[0] + n[0] * 0.012, p[1] + n[1] * 0.026, p[4] + n[4] * 0.022], [0.010, 0.007, 0.004], 5, BLACK)
        return [*rubber, *arm, lathe("CarTrim", [(0, 0.024), (0.012, 0.02), (0.014, -0.01)], 8, BLACK).moved(frame(n[0]), p[0])]
    return blade(0.50, 0.50 - span, 0.03) + blade(-0.06, -0.06 - span * 0.95, 0.045)


def seat(x, y, z, w=0.48, col=CLOTH, back=0.56, rest=True):
    """A front seat: cushion, backrest and headrest."""
    cushion = pillow("CarTrim", (0.5, w, 0.15), 0.06, col, 1).moved(turn("y", -8), (x, y, z + 0.08))
    def waist(p):
        return np.column_stack([p[:, 0] + 0.03 * (np.abs(p[:, 1]) / w * 2) ** 2, p[:, 1] * (1 - 0.25 * ramp(0.0, back / 2, p[:, 2])), p[:, 2]])
    squab = pillow("CarTrim", (0.13, w, back), 0.05, col, 1, waist).moved(turn("y", -18), (x - 0.31, y, z + 0.12 + back / 2))
    head = pillow("CarTrim", (0.09, 0.25, 0.17), 0.04, col, 1).moved(turn("y", -14), (x - 0.42, y, z + back + 0.24))
    return [cushion, squab] + ([head] if rest else [])


def cockpit(car, x_dash, z_dash, half, floor, seats, rear=None, wheel_y=0.36, col=CLOTH, dash=(0.02, 0.02, 0.022), roof=None):
    """Dashboard, wheel, seats and floor: dark shapes that read through the glass."""
    first = len(car.parts)
    def slope_down(p):
        return np.column_stack([p[:, 0], p[:, 1] * (1 - 0.12 * ramp(0, 0.3, p[:, 0])), p[:, 2] - 0.10 * ramp(0.0, 0.3, p[:, 0]) - 0.02 * (p[:, 1] / half) ** 2])
    car.add(pillow("CarTrim", (0.62, 2 * half, 0.4), 0.06, dash, 2, slope_down).moved(by=(x_dash, 0, z_dash - 0.2)))
    car.add(pillow("CarTrim", (0.16, 0.34, 0.07), 0.03, dash, 1).moved(by=(x_dash - 0.2, wheel_y, z_dash + 0.012)))
    a = np.linspace(0, 2 * np.pi, 19)
    ring = np.stack([0 * a, 0.18 * np.cos(a), 0.18 * np.sin(a)], 1)
    m, at = turn("y", 24), (x_dash - 0.42, wheel_y, z_dash - 0.07)
    car.add([p.moved(m, at) for p in tube("CarTrim", ring, 0.013, 6, (0.012, 0.012, 0.012), (False, False))])
    car.add(pillow("CarTrim", (0.05, 0.16, 0.12), 0.024, dash, 1).moved(m, at), pillow("CarTrim", (0.025, 0.34, 0.035), 0.012, dash, 1).moved(m, at))
    for x, y in seats:
        car.add(seat(x, y, floor, col=col), seat(x, -y, floor, col=col))
    if rear:
        x, w, back = rear
        car.add(pillow("CarTrim", (0.5, w, 0.16), 0.06, col, 1).moved(turn("y", -8), (x, 0, floor + 0.1)))
        car.add(pillow("CarTrim", (0.12, w, back), 0.05, col, 1).moved(turn("y", -20), (x - 0.3, 0, floor + 0.12 + back / 2)))
        car.add([pillow("CarTrim", (0.08, 0.24, 0.13), 0.035, col, 1).moved(turn("y", -14), (x - 0.41, s * w * 0.27, floor + back + 0.2)) for s in (1, -1)])
    indoors(car.parts[first:])


def tub(car, x0, x1, half, z0, z1, col=(0.02, 0.02, 0.021)):
    """Floor and door cards: an open box seen from inside, so that no light comes through the shell."""
    ring = rounded([(x0, -half, 0.12), (x1, -half * 0.86, 0.12), (x1, half * 0.86, 0.12), (x0, half, 0.12)], 0.6, arc=45)
    lo, hi = np.column_stack([ring, np.full(len(ring), z0)]), np.column_stack([ring, np.full(len(ring), z1)])
    wall = skin("CarTrim", [lo, hi], col, (False, False))[0]
    wall.no = -wall.no
    wall.tri = facing(wall.co, wall.no, wall.tri)
    return indoors([wall, cap("CarTrim", lo, arr((0, 0, 1)), col)])


def lining(car, chart, outline, sink=-0.035, col=(0.22, 0.21, 0.2)):
    """The headlining: the roof panel again, a little lower and facing down."""
    p = panel(car.sunk(sink, chart), outline, mat="CarTrim", col=col, cell=0.4, tol=20)
    p.no = -p.no
    p.tri = facing(p.co, p.no, p.tri)
    return both([p])


def pillars_inside(car, opening, outer, sink=-0.03, col=(0.16, 0.155, 0.15)):
    """The inner side of the window frames, facing in."""
    p = panel(car.sunk(sink), outer, [opening], mat="CarTrim", col=col, cell=0.4, tol=25)
    p.no = -p.no
    p.tri = facing(p.co, p.no, p.tri)
    return both([p])


# ---------------------------------------------------------------- the models


def nothing(x, y, z):
    return 0 * x


def lid(car, chart, outline, seam=None, gap=0.005, edge=0.014, skip=None, **how):
    """A loose half panel (bonnet, roof, boot) inside `outline`, with the dark bottom of its `seam`."""
    p = panel(car.over(chart), half_inset(outline, gap), **{"tol": 7, "cell": 0.2, **how})
    car.add(*both([hem(p, edge, skip=skip), p]))
    if seam is not None:
        car.add(*both([ribbon(car.over(chart), seam, 0.03, -0.0125)]))
    return p


def windscreen(car, edge, head, bottom, frit=0.045):
    """The screen between the pillars: `edge` is (y, z) up the pillar, `head` the front edge of the roof (x, y)."""
    top = car.body.lift(TOP, arr(head) + (0.009, 0))[0][:, 1:]
    top = top[top[:, 0] < edge[-1][0] - 0.03]
    ws = np.concatenate([np.stack([edge[:, 0] - 0.009, edge[:, 1]], 1), top[::-1] if top[0][0] < top[-1][0] else top, arr(bottom)])
    framed_glass(car, FRONT, resample(ws, 0.07), frit, -0.003)
    car.add(*both([ribbon(car.over(FRONT), edge[:-1] - (0.004, 0), 0.02, -0.005, col=BLACK)]))
    car.add(wipers(car, bottom[0][1] + 0.012))


def moulding(car, line, width, height, col=PLASTIC, mat="CarTrim", r=0.004):
    """A raised strip along a line of the wrap drawing: a door protector, a bumper insert."""
    edge = side_steps(resample(arr(line), 0.1, False), width / 2, False)[0]
    p = panel(car.sunk(height), edge, mat=mat, col=col, cell=0.3, tol=14)
    car.add(*both([hem(p, height + 0.004, r), p]))


def finish_shell(car, shell, zones=(), depth=None, skip=None):
    """Hem the body shell and add it; triangles inside the `zones` polygons become black plastic."""
    edge = hem(shell, depth or (lambda p: arch_lip(car, p)), skip=skip)
    for p, flat in ((edge, edge.uv), (shell, shell.flat)):
        mid, rest = flat[p.tri].mean(1), np.ones(len(p.tri), bool)
        for z in zones:
            here = inside(arr(z), mid)
            rest &= ~here
            if here.any():
                black = p.where(here, col=PLASTIC)
                black.mat = "CarTrim"
                car.add(*both([black]))
        car.add(*both([p.where(rest)]))


def under(car, length, half, z=0.22, at=0.0):
    car.add(pillow("CarTrim", (length, 2 * half, 0.06), 0.02, VOID, 1).moved(by=(at, 0, z)))


def exhaust(car, x, y, z, r=0.024, long=0.55):
    """A silencer and a tailpipe that ends at (x, y, z), open and sooty inside."""
    rust, steel = (0.10, 0.075, 0.055), (0.33, 0.31, 0.29)
    box = pillow("CarTrim", (long, 0.22, 0.14), 0.05, rust, 1).moved(by=(x + 0.30 + long / 2, y, z + 0.05))
    pipe = tube("CarTrim", bend([(x + 0.34, y, z + 0.04), (x + 0.16, y, z + 0.015), (x, y, z)], 3), r, 9, steel, (False, False))
    bore = tube("CarTrim", [(x, y, z), (x + 0.10, y, z + 0.008)], r * 0.86, 9, VOID, (False, True))
    for p in bore[:1]:
        p.no, p.tri = -p.no, p.tri[:, ::-1]
    lip = lathe("CarTrim", [(r * 0.86, 0.0), (r, 0.0)][::-1], 9, steel).moved(turn("y", -90), (x, y, z))
    car.add([box, *pipe, *bore, lip])


def crest(d, up, down):
    """A crease in a side: swells to 1 at d = 0, falling over `up` above it and `down` below."""
    return np.clip(1 - np.where(d > 0, d / up, -d / down), 0, 1) ** 2


def hatch_a():
    """A small modern five-door hatchback, 4.0 m."""
    ax, r_tyre, arch = (1.235, -1.275), 0.305, 0.352
    plan = soft([(2.1, 0.735), (1.6, 0.795), (1.2, 0.822), (0.5, 0.826), (-0.6, 0.828), (-1.3, 0.828), (-1.7, 0.80), (-2.1, 0.74)], 0.3)
    sec = soft([(0.1, -0.11), (0.2, -0.062), (0.3, -0.03), (0.42, -0.018), (0.56, -0.006), (0.68, 0.0), (0.76, -0.002), (0.86, -0.018), (0.95, -0.048), (1.05, -0.09)], 0.06)
    crease = lambda x: 0.745 + 0.05 * (0.9 - x) / 2.4
    sill = lambda x: 0.30 + 0.03 * (0.8 - x) / 1.8
    def side(x, z):
        near = np.min([np.hypot(x - a, z - r_tyre) for a in ax], axis=0)
        fold = 0.010 * crest(z - crease(x), 0.05, 0.10) * ramp(1.45, 0.9, x) * ramp(-1.95, -1.5, x)
        ridge = 0.010 * crest(z - sill(x), 0.05, 0.05) * ramp(0.86, 0.6, x) * ramp(-0.95, -0.7, x)
        return plan(x) + sec(z) + 0.011 * ramp(0.52, 0.37, near) + fold + ridge
    hood = soft([(2.1, 0.70), (1.85, 0.782), (1.5, 0.868), (1.1, 0.935), (0.85, 0.965), (0.3, 0.965), (-1.0, 1.0), (-2.1, 1.03)], 0.18)
    deck = lambda x, y: hood(x) - 0.055 * (y / 0.75) ** 2 + 0.012 * crest(np.abs(y) - 0.44 + 0.1 * (1.7 - x), 0.05, 0.09) * ramp(1.95, 1.5, x)
    nose = (soft([(0.1, 1.90), (0.24, 1.955), (0.36, 1.985), (0.46, 1.995), (0.56, 1.985), (0.66, 1.955), (0.76, 1.905), (0.86, 1.82), (1.0, 1.62)], 0.07), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.02), (0.5, 0.075), (0.65, 0.16), (0.8, 0.29)], 0.15))
    tail = (soft([(0.1, -1.86), (0.3, -1.945), (0.45, -1.99), (0.635, -1.995), (0.665, -1.958), (0.78, -1.952), (0.9, -1.945), (1.02, -1.925), (1.2, -1.83)], 0.025), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.025), (0.6, 0.07), (0.8, 0.16)], 0.15))
    low = Slab(side, deck, nose, tail, (0.16, 0.13, 0.07))
    belt = soft([(1.3, 0.60), (1.0, 0.69), (0.6, 0.735), (0.0, 0.755), (-0.9, 0.748), (-1.5, 0.705), (-2.0, 0.645)], 0.25)
    flank = lambda x, z: belt(x) - 0.27 * (z - 0.95) - 0.22 * np.maximum(z - 0.95, 0) ** 2
    line = soft([(0.8, 1.40), (0.4, 1.445), (0.1, 1.475), (-0.25, 1.487), (-0.8, 1.478), (-1.3, 1.45), (-1.7, 1.405), (-2.0, 1.36)], 0.25)
    roof = lambda x, y: line(x) - 0.05 * (y / 0.6) ** 2
    screen = (soft([(0.8, 1.27), (0.95, 1.03), (1.2, 0.655), (1.45, 0.29), (1.6, 0.08)], 0.12), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.03), (0.5, 0.09), (0.7, 0.19)], 0.12))
    hatch = (soft([(0.8, -1.965), (1.0, -1.935), (1.1, -1.885), (1.35, -1.71), (1.5, -1.6)], 0.06), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.03), (0.7, 0.12)], 0.15))
    cab = Slab(flank, roof, screen, hatch, (0.07, 0.10, 0.10))
    def relief(x, y, z):
        well = ramp(0.30, 0.27, y) * ramp(0.705, 0.72, z) * ramp(0.875, 0.86, z) * (x < -1.5)
        return -0.022 * well
    car = Car(Body(low, cab, 0.035, relief), Wrap(1.42, -1.38), ax, r_tyre, 0.185, 0.815, arch, 0.2)
    w = car.wrap
    S = w.side

    # the four long lines between the panels: bonnet, windscreen, roof ditch, tailgate top
    bonnet = resample(rounded([(1.868, 0.0), (1.855, 0.25, 0.3), (1.80, 0.46, 0.12), (1.66, 0.635, 0.12), (1.3, 0.715, 0.4), (0.985, 0.715)], 0.06, False), 0.06, False)
    glass = pillar_line(car, flank, screen, 0.985, 1.40, 0.04)
    ditch_x = np.linspace(0.31, -1.60, 26)
    ditch = np.stack([ditch_x, flank(ditch_x, line(ditch_x)) - 0.062], 1)
    header = rounded([(-1.60, ditch[-1][1]), (-1.655, ditch[-1][1] - 0.05, 0.04), (-1.68, 0.3, 0.3), (-1.69, 0.0)], 0.06, False)
    up = car.to_wrap(TOP, bonnet)
    pillar = w.flat(car.body.lift(FRONT, glass)[0])
    top = car.to_wrap(TOP, ditch)
    end = car.to_wrap(TOP, header)
    outer = np.concatenate([up, pillar, top, end[1:], lower_edge(car, 0.175, 0.185, 0.235)])

    # openings: windows, lamps, intakes
    opening = rounded(car.x([(0.80, 0.985, 0.02), (0.255, 1.36, 0.10), (-0.25, 1.383, 0.5), (-0.85, 1.368, 0.5), (-1.2, 1.315, 0.5), (-1.46, 1.215, 0.05), (-1.51, 1.075, 0.04), (-0.6, 1.015, 0.6)]), 0.07)
    front_pane = rounded(car.x([(0.735, 1.0, 0.02), (0.25, 1.341, 0.07), (-0.165, 1.362, 0.02), (-0.195, 1.012, 0.015)]), 0.07)
    rear_pane = rounded(car.x([(-0.285, 1.018, 0.015), (-0.27, 1.364, 0.02), (-0.83, 1.35, 0.3), (-1.10, 1.312, 0.02), (-1.085, 1.052, 0.02)]), 0.07)
    quarter = rounded(car.x([(-1.125, 1.056, 0.015), (-1.145, 1.302, 0.02), (-1.425, 1.198, 0.03), (-1.46, 1.086, 0.02)]), 0.07)
    lamp = rounded([(0.44, 0.672, 0.02), (0.80, 0.655, 0.12), (1.09, 0.70, 0.05), (1.235, 0.80, 0.02), (0.98, 0.805, 0.15), (0.62, 0.765, 0.2), (0.45, 0.738, 0.02)], 0.05)
    smile = rounded([(0.0, 0.665), (0.40, 0.668, 0.01), (0.41, 0.732, 0.01), (0.0, 0.722)], 0.06)
    mouth = rounded([(0.0, 0.265), (0.44, 0.27, 0.03), (0.51, 0.40, 0.03), (0.0, 0.415)], 0.06)
    fog = rounded([(0.62, 0.285, 0.03), (0.86, 0.30, 0.03), (0.90, 0.405, 0.03), (0.66, 0.40, 0.03)], 0.06)
    R = w.rear
    lights = rounded([(R(0.52), 0.79, 0.02), (R(0.80), 0.79, 0.05), (R(1.05), 0.865, 0.05), (R(1.11), 0.955, 0.03), (R(0.78), 1.01, 0.05), (R(0.65), 0.99, 0.05), (R(0.53), 0.89, 0.06)], 0.05)
    rear_glass = rounded([(R(0.0), 1.055), (R(0.46), 1.065, 0.05), (R(0.53), 1.10, 0.05), (R(0.45), 1.345, 0.05), (R(0.0), 1.36)], 0.06)

    # shut lines
    door1 = rounded(car.x([(0.70, 0.235, 0.05), (0.775, 0.60, 0.4), (0.80, 0.93, 0.1), (0.845, 0.985, 0.03), (0.27, 1.388, 0.12), (-0.2, 1.408, 0.02), (-0.235, 0.95, 0.3), (-0.265, 0.6, 0.6), (-0.245, 0.235, 0.05)]), 0.07)
    door2 = rounded(car.x([(-0.21, 1.408, 0.0), (-0.87, 1.393, 0.3), (-1.135, 1.355, 0.03), (-1.115, 1.0, 0.2), (-1.02, 0.80, 0.2), (-0.90, 0.60, 0.15), (-0.845, 0.40, 0.2), (-0.83, 0.235, 0.05), (-0.24, 0.235, 0.0)]), 0.07, False)
    bumper1 = rounded([(1.17, 0.75), (1.19, 0.69, 0.06), (S(ax[0] + arch * 0.86), 0.565, 0.02), (S(ax[0] + arch * 0.70), 0.54)], 0.06, False)
    bumper2 = rounded([(S(ax[1] - arch * 0.75), 0.56), (S(ax[1] - arch * 0.93), 0.57, 0.03), (R(1.02), 0.665, 0.1), (R(0.66), 0.665, 0.02), (R(0.64), 0.645, 0.02), (R(0.0), 0.645)], 0.07, False)
    gate = rounded([(R(0.62), 0.648), (R(0.62), 0.72, 0.05), (R(0.615), 0.80, 0.04)], 0.06, False)
    gate2 = np.concatenate([rounded([(R(0.65), 0.98), (R(0.655), 1.06, 0.05), (R(0.61), 1.2, 0.3)], 0.06, False), w.flat(car.body.lift(TOP, arr(((-1.615, 0.52),)))[0])])
    flap = oval(S(-1.43), 0.86, 0.075, 0.07, 20, 3)
    slits = shut(car, (door1, True), (door2, False), (bumper1, False), (bumper2, False), (gate, False), (gate2, False), (flap, True))
    skirt = resample(arr([(0, 0.215), (S(0.95), 0.215)]), 0.08, False)
    shoulder = lambda x: hood(x) - 0.055
    lines = flow(car, shoulder, (-0.12, -0.08, -0.045, -0.01, 0.025), 1.3, -1.75) + flow(car, crease, (-0.10, -0.05, -0.006, 0.006, 0.05), 1.3, -1.75)
    lines += [resample(arr([(R(0), 0.40), (R(0.95), 0.40), (R(1.05), 0.3), (S(ax[1]), 0.3)]), 0.08, False), *[resample(arr([(R(0), z), (R(1.0), z)]), 0.12, False) for z in (0.60, 0.632, 0.668, 0.70)]]
    lines += flow(car, sill, (-0.05, -0.006, 0.006, 0.05), 0.8, -0.88) + well_edges(car, 0.27, 0.72, 0.86, 0.03, 0.015)
    shell = panel(car.on, outer, [opening, lamp, smile, mouth, fog, lights, rear_glass], slits, lines)
    finish_shell(car, shell, [[(S(-1.0), 0.1), (R(-0.1), 0.1), (R(-0.1), 0.40), (R(0.95), 0.40), (R(1.05), 0.3), (S(-1.0), 0.3)]])

    # bonnet, roof, screens
    lid(car, TOP, np.concatenate([bonnet, rounded([(0.985, 0.715), (0.93, 0.66, 0.05), (0.99, 0.35, 0.3), (1.02, 0.0)], 0.07, False)[1:]]), bonnet)
    head = rounded([(0.292, 0.0), (0.27, 0.3, 0.3), (0.215, 0.5, 0.05)], 0.07, False)
    top_out = np.concatenate([head, ditch[ditch[:, 0] < 0.2] - (0, 0.012), header[1:]])
    lid(car, TOP, top_out, header, 0.003, 0.012, cell=0.25)
    car.add(*both([ribbon(car.over(TOP), ditch - (0, 0.006), 0.022, -0.006, col=BLACK)]))
    windscreen(car, glass, head, [(0.0, 0.955), (0.35, 0.965)])
    framed_glass(car, w, rear_glass, 0.04, -0.004, 0.6)
    car.add(*both([panel(car.sunk(-0.02, TOP), rounded([(1.05, 0.0), (1.02, 0.36, 0.2), (0.97, 0.70), (0.80, 0.70), (0.88, 0.5, 0.2), (0.97, 0.0)], 0.08), mat="CarTrim", col=PLASTIC, cell=0.2)]))
    side_windows(car, opening, [front_pane, rear_pane, quarter])

    # lamps, grilles, plates
    headlamp(car, lamp, [(0.62, 0.71, 0.036), (0.80, 0.723, 0.043)], strip=resample(arr([(0.50, 0.688), (0.80, 0.672), (1.02, 0.71)]), 0.05, False))
    tail_lamp(car, lights, [(rounded([(R(0.545), 0.812, 0.008), (R(0.68), 0.812, 0.008), (R(0.68), 0.862, 0.008), (R(0.545), 0.862, 0.008)], 0.05), (0.5, 0.46, 0.45)), (rounded([(R(0.70), 0.812, 0.008), (R(0.84), 0.82, 0.008), (R(0.85), 0.868, 0.008), (R(0.70), 0.862, 0.008)], 0.05), (0.5, 0.09, 0.012))])
    grille(car, smile, 0.02, [resample(arr([(0, 0.694), (0.405, 0.70)]), 0.08, False)], bar_col=(0.5, 0.5, 0.52), bar=0.008)
    grille(car, mouth, 0.04, [resample(arr([(0, z), (0.45 + (z - 0.27) * 0.5, z + 0.003)]), 0.08, False) for z in (0.305, 0.34, 0.375)])
    grille(car, fog, 0.03)
    tail_lamp(car, rounded([(R(0.66), 0.43, 0.01), (R(0.90), 0.45, 0.01), (R(0.90), 0.475, 0.01), (R(0.66), 0.46, 0.01)], 0.06), [], 0.003)
    car.add(*both(reflector(car, 0.77, 0.35, 0.034, 0.05)))
    car.add(plate((1.999, 0, 0.525), 6), plate((-1.938, 0, 0.79), 3, True))

    # small things
    car.add(mirror(car, 0.70, 1.035, 0.884), handle(car, 0.02, 0.845), handle(car, -0.86, 0.862))
    for x in ax:
        car.add(wheel_well(car, x))
    wheels(car, alloy(0.196, 0.185, 5), 0.196, 0)
    cockpit(car, 0.72, 0.93, 0.66, 0.33, [(0.0, 0.36)], (-0.85, 1.2, 0.5))
    car.add(tub(car, -1.75, 1.0, 0.70, 0.3, 0.97))
    car.add(lining(car, TOP, half_inset(top_out, 0.02)))
    car.add(aerial(car, -1.42))
    under(car, 3.6, 0.65)
    exhaust(car, -1.93, 0.42, 0.215)
    return car


def old_car_sides(ax, r_tyre, plan, sec, flare=0.012, reach=0.15):
    """A plain body side: plan and section curves and a swelling round the wheels."""
    def side(x, z):
        near = np.min([np.hypot(x - a, z - r_tyre) for a in ax], axis=0)
        return plan(x) + sec(z) + flare * ramp(r_tyre + 0.05 + reach, r_tyre + 0.05, near)
    return side


def hatch_b():
    """An older, taller small hatchback with three doors and black bumpers, 3.6 m."""
    ax, r_tyre, arch = (1.10, -1.19), 0.287, 0.335
    plan = soft([(2.1, 0.68), (1.5, 0.745), (1.1, 0.775), (0.5, 0.788), (-0.7, 0.79), (-1.2, 0.785), (-1.6, 0.755), (-1.9, 0.71)], 0.3)
    sec = soft([(0.1, -0.09), (0.2, -0.05), (0.3, -0.025), (0.45, -0.008), (0.6, 0.0), (0.75, -0.002), (0.88, -0.022), (0.96, -0.05), (1.05, -0.09)], 0.08)
    side = old_car_sides(ax, r_tyre, plan, sec)
    hood = soft([(2.1, 0.68), (1.65, 0.77), (1.3, 0.855), (0.95, 0.92), (0.7, 0.945), (0.2, 0.95), (-1.0, 0.965), (-2.0, 0.98)], 0.2)
    deck = lambda x, y: hood(x) - 0.06 * (y / 0.72) ** 2 - 0.006 * ramp(0.40, 0.44, y) * ramp(1.75, 1.4, x)
    nose = (soft([(0.1, 1.70), (0.25, 1.765), (0.36, 1.79), (0.53, 1.795), (0.555, 1.755), (0.65, 1.74), (0.75, 1.70), (0.85, 1.61), (1.0, 1.4)], 0.03), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.02), (0.5, 0.07), (0.65, 0.14), (0.8, 0.26)], 0.15))
    tail = (soft([(0.1, -1.68), (0.3, -1.76), (0.42, -1.79), (0.55, -1.795), (0.575, -1.755), (0.7, -1.745), (0.95, -1.725), (1.2, -1.66)], 0.03), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.025), (0.6, 0.06), (0.8, 0.14)], 0.15))
    low = Slab(side, deck, nose, tail, (0.17, 0.14, 0.07))
    belt = soft([(1.2, 0.58), (0.9, 0.66), (0.5, 0.70), (0.0, 0.715), (-0.9, 0.712), (-1.4, 0.685), (-1.8, 0.65)], 0.25)
    flank = lambda x, z: belt(x) - 0.21 * (z - 0.95) - 0.12 * np.maximum(z - 0.95, 0) ** 2
    line = soft([(0.8, 1.41), (0.45, 1.445), (0.1, 1.468), (-0.4, 1.476), (-0.9, 1.47), (-1.3, 1.452), (-1.8, 1.41)], 0.25)
    roof = lambda x, y: line(x) - 0.045 * (y / 0.6) ** 2
    screen = (soft([(0.8, 1.14), (0.93, 0.95), (1.2, 0.60), (1.42, 0.34), (1.6, 0.14)], 0.12), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.025), (0.5, 0.075), (0.7, 0.15)], 0.12))
    hatch = (soft([(0.8, -1.745), (0.98, -1.725), (1.1, -1.69), (1.4, -1.555), (1.55, -1.48)], 0.05), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.025), (0.7, 0.10)], 0.15))
    cab = Slab(flank, roof, screen, hatch, (0.07, 0.09, 0.09))
    relief = lambda x, y, z: -0.02 * ramp(0.30, 0.27, y) * ramp(0.605, 0.62, z) * ramp(0.775, 0.76, z) * (x < -1.4)
    car = Car(Body(low, cab, 0.035, relief), Wrap(1.24, -1.20, 0.32, 0.46), ax, r_tyre, 0.17, 0.775, arch)
    w, S, R = car.wrap, car.wrap.side, car.wrap.rear

    bonnet = resample(rounded([(1.665, 0.0), (1.655, 0.25, 0.3), (1.60, 0.45, 0.12), (1.50, 0.60, 0.12), (1.2, 0.665, 0.4), (0.90, 0.665)], 0.06, False), 0.06, False)
    glass = pillar_line(car, flank, screen, 0.965, 1.39, 0.045)
    ditch_x = np.linspace(0.34, -1.40, 24)
    ditch = np.stack([ditch_x, flank(ditch_x, line(ditch_x)) - 0.055], 1)
    header = rounded([(-1.40, ditch[-1][1]), (-1.465, ditch[-1][1] - 0.05, 0.04), (-1.505, 0.3, 0.3), (-1.515, 0.0)], 0.06, False)
    outer = np.concatenate([car.to_wrap(TOP, bonnet), w.flat(car.body.lift(FRONT, glass)[0]), car.to_wrap(TOP, ditch), car.to_wrap(TOP, header)[1:], lower_edge(car, 0.19, 0.20, 0.25)])

    opening = rounded(car.x([(0.73, 0.968, 0.02), (0.27, 1.362, 0.08), (-0.2, 1.384, 0.5), (-1.0, 1.372, 0.4), (-1.27, 1.31, 0.07), (-1.36, 0.995, 0.06), (-0.4, 0.975, 0.6)]), 0.07)
    door_pane = rounded(car.x([(0.665, 0.985, 0.02), (0.265, 1.342, 0.06), (-0.40, 1.362, 0.03), (-0.43, 0.988, 0.02)]), 0.07)
    rear_pane = rounded(car.x([(-0.505, 0.99, 0.03), (-0.48, 1.36, 0.03), (-1.0, 1.35, 0.2), (-1.23, 1.295, 0.06), (-1.315, 1.012, 0.05)]), 0.07)
    lamp = rounded([(0.46, 0.575, 0.03), (0.80, 0.578, 0.06), (0.985, 0.60, 0.03), (1.03, 0.715, 0.05), (0.80, 0.735, 0.2), (0.46, 0.722, 0.03)], 0.05)
    smile = rounded([(0.0, 0.60), (0.35, 0.605, 0.02), (0.37, 0.685, 0.02), (0.0, 0.69)], 0.06)
    mouth = rounded([(0.0, 0.27), (0.45, 0.275, 0.03), (0.46, 0.36, 0.03), (0.0, 0.365)], 0.06)
    lights = rounded([(R(0.665), 0.80, 0.02), (R(0.82), 0.80, 0.03), (R(0.86), 1.0, 0.2), (R(0.80), 1.30, 0.04), (R(0.69), 1.30, 0.03), (R(0.665), 1.05, 0.2)], 0.05)
    rear_glass = rounded([(R(0.0), 0.985), (R(0.46), 0.99, 0.05), (R(0.55), 1.02, 0.05), (R(0.485), 1.345, 0.05), (R(0.0), 1.36)], 0.06)

    door = rounded(car.x([(0.63, 0.245, 0.05), (0.70, 0.60, 0.4), (0.715, 0.92, 0.1), (0.775, 0.965, 0.03), (0.285, 1.386, 0.10), (-0.42, 1.405, 0.04), (-0.47, 0.95, 0.3), (-0.50, 0.6, 0.6), (-0.46, 0.245, 0.06)]), 0.07)
    bumper1 = rounded([(0, 0.553), (0.5, 0.553, 0.3), (1.0, 0.56, 0.1), (S(ax[0] + arch * 0.8), 0.52)], 0.07, False)
    bumper2 = rounded([(S(ax[1] - arch * 0.8), 0.55), (R(1.0), 0.572, 0.1), (R(0), 0.572)], 0.07, False)
    gate = np.concatenate([rounded([(R(0.63), 0.575), (R(0.63), 0.75, 0.05), (R(0.64), 1.0, 0.5), (R(0.635), 1.29, 0.1)], 0.06, False), w.flat(car.body.lift(TOP, arr(((-1.42, 0.53),)))[0])])
    slits = shut(car, (door, True), (bumper1, False), (bumper2, False), (gate, False), (oval(S(-1.27), 0.80, 0.065, 0.065, 18, 2.6), True))
    lines = flow(car, lambda x: hood(x) - 0.06, (-0.13, -0.09, -0.055, -0.02, 0.015), 1.25, -1.55) + well_edges(car, 0.27, 0.62, 0.76, 0.03, 0.015)
    lines += [resample(arr([(0, 0.40), (S(0.5), 0.40)]), 0.12, False), resample(arr([(S(-0.6), 0.40), (R(0), 0.40)]), 0.12, False)]
    lines += [resample(arr([(R(0), z), (R(0.9), z)]), 0.12, False) for z in (0.51, 0.545, 0.60)] + [resample(arr([(0, z), (0.9, z)]), 0.12, False) for z in (0.50, 0.53, 0.575)]
    shell = panel(car.on, outer, [opening, lamp, smile, mouth, lights, rear_glass], slits, lines)
    front = [(-0.1, 0.1), (S(0.95), 0.1), (S(0.95), 0.5), (S(ax[0] + arch * 0.78), 0.52), *bumper1[::-1][1:], (-0.1, 0.553)]
    back = [(S(-1.0), 0.1), (R(-0.1), 0.1), (R(-0.1), 0.572), *bumper2[::-1][1:], (S(-1.0), 0.5)]
    finish_shell(car, shell, [front, back])

    lid(car, TOP, np.concatenate([bonnet, rounded([(0.90, 0.665), (0.86, 0.62, 0.05), (0.91, 0.35, 0.3), (0.935, 0.0)], 0.07, False)[1:]]), bonnet)
    head = rounded([(0.345, 0.0), (0.325, 0.3, 0.3), (0.28, 0.48, 0.05)], 0.07, False)
    top_out = np.concatenate([head, ditch[ditch[:, 0] < 0.25] - (0, 0.012), header[1:]])
    lid(car, TOP, top_out, header, 0.003, 0.012, cell=0.25)
    car.add(*both([ribbon(car.over(TOP), ditch - (0, 0.006), 0.022, -0.006, col=BLACK)]))
    windscreen(car, glass, head, [(0.0, 0.935), (0.35, 0.945)])
    framed_glass(car, w, rear_glass, 0.04, -0.004)
    car.add(*both([panel(car.sunk(-0.02, TOP), rounded([(0.96, 0.0), (0.93, 0.36, 0.2), (0.89, 0.655), (0.72, 0.655), (0.80, 0.46, 0.2), (0.89, 0.0)], 0.08), mat="CarTrim", col=PLASTIC, cell=0.2)]))
    side_windows(car, opening, [door_pane, rear_pane])
    moulding(car, car.x([(0.60, 0.47), (-0.44, 0.478)]), 0.055, 0.008)
    moulding(car, car.x([(-0.53, 0.478), (-0.80, 0.48)]), 0.055, 0.008)

    classic_lamp(car, lamp, bulb=(0.70, 0.65))
    tail_lamp(car, lights, [(rounded([(R(0.6), 1.05), (R(0.9), 1.05), (R(0.9), 1.12), (R(0.6), 1.12)], 0.1), (0.5, 0.46, 0.45)), (rounded([(R(0.6), 1.12), (R(0.9), 1.12), (R(0.9), 1.20), (R(0.6), 1.20)], 0.1), (0.5, 0.10, 0.012))])
    grille(car, smile, 0.03, [resample(arr([(0, z), (0.36, z)]), 0.09, False) for z in (0.625, 0.645, 0.665)], bar=0.009)
    grille(car, mouth, 0.03, [resample(arr([(0, z), (0.45, z)]), 0.09, False) for z in (0.30, 0.335)])
    car.add(plate((1.80, 0, 0.44), 0), plate((-1.731, 0, 0.69), 3, True))
    car.add(mirror(car, 0.62, 1.01, 0.845, (0.12, 0.15, 0.11), "CarTrim", PLASTIC, False), handle(car, -0.36, 0.83, "CarTrim", PLASTIC, 0.16))
    for x in ax:
        car.add(wheel_well(car, x))
    wheels(car, cover(0.182, 0.17, 7), 0.182, 0)
    cockpit(car, 0.62, 0.91, 0.62, 0.32, [(-0.08, 0.34)], (-0.86, 1.1, 0.5))
    car.add(tub(car, -1.55, 0.9, 0.66, 0.3, 0.95))
    car.add(aerial(car, 0.18, 0, 0.026 / math.cos(math.radians(72)), 72))
    under(car, 3.2, 0.6)
    exhaust(car, -1.74, -0.38, 0.215)
    return car


def level(s0, s1, heights):
    """Level lines on the wrap drawing."""
    return [resample(arr([(s0, z), (s1, z)]), 0.12, False) for z in heights]


def arch_flare(car, x, width=0.055, height=0.03, z_end=0.36):
    """A black plastic lip round a wheel arch."""
    c, r = arr((car.wrap.side(x), car.tyre + 0.01)), car.arch
    a = math.asin((z_end - c[1]) / (r + width))
    ring = lambda q, a: np.array([c + q * arr((math.cos(t), math.sin(t))) for t in np.linspace(a, math.pi - a, 23)])
    edge = np.concatenate([ring(r + width, a), ring(r - 0.004, math.asin((z_end - c[1]) / r))[::-1]])
    p = panel(car.sunk(height), edge, mat="CarTrim", col=PLASTIC, cell=0.3, tol=14)
    car.add(*both([hem(p, height + 0.006, 0.006), p]))


def round_lamp(car, s, z, r, rim=CHROME):
    """A round headlamp on a flat front: a chrome ring and dish, a bulb and a domed clear glass."""
    dish = lathe("CarRim", [(r, 0.002), (r * 0.8, -0.022), (r * 0.45, -0.04), (0, -0.047)], 20, CHROME, 50)
    ring = lathe("CarRim", [(r * 1.16, -0.03), (r * 1.16, 0.004), (r * 1.08, 0.012), (r, 0.002)], 24, rim, 50)
    glass = lathe("CarGlass", [(r, 0.003), (r * 0.75, 0.014), (r * 0.4, 0.021), (0, 0.023)], 20, (0, 1, 1), 60)
    glass.uv = glass.co[:, :2] + (0, 9)
    bulb = lathe("CarLamp", [(0.014, -0.03), (0.014, 0.0), (0, 0.006)], 8, CLEAR, 40)
    p, n, _ = car.on(arr(((s, z),)))
    m = turn("z", 0.6 * math.degrees(math.atan2(n[0][1], n[0][0]))) @ turn("y", 90)
    return both([q.moved(m, p[0]) for q in (dish, ring, glass, bulb)])


def suv():
    """A small, upright three-door 4x4 with a spare wheel on its tail, 3.6 m."""
    ax, r_tyre, arch = (1.14, -1.06), 0.335, 0.395
    plan = soft([(2.0, 0.70), (1.5, 0.725), (1.0, 0.735), (0.0, 0.742), (-1.0, 0.742), (-1.7, 0.725)], 0.3)
    sec = soft([(0.2, -0.06), (0.36, -0.035), (0.45, -0.015), (0.6, -0.002), (0.78, 0.0), (0.88, -0.006), (0.95, -0.022), (1.05, -0.05)], 0.05)
    crease = lambda x: 0.80 + 0 * x
    side = lambda x, z: plan(x) + sec(z) + 0.007 * crest(z - 0.80, 0.02, 0.05)
    hood = soft([(2.0, 0.905), (1.6, 0.935), (1.2, 0.955), (0.6, 0.975), (0.0, 0.975), (-1.8, 0.985)], 0.2)
    deck = lambda x, y: hood(x) - 0.03 * (y / 0.7) ** 2 + 0.012 * ramp(0.47, 0.43, y) * ramp(1.75, 1.6, x) * (x > 0)
    nose = (soft([(0.2, 1.735), (0.5, 1.765), (0.75, 1.77), (0.88, 1.755), (1.0, 1.70)], 0.05), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.015), (0.65, 0.05), (0.8, 0.10)], 0.15))
    tail = (soft([(0.2, -1.59), (0.4, -1.615), (0.9, -1.615), (1.2, -1.60)], 0.05), soft([(-0.3, 0.0), (0.0, 0.0), (0.5, 0.012), (0.8, 0.05)], 0.15))
    low = Slab(side, deck, nose, tail, (0.10, 0.09, 0.045))
    belt = soft([(0.9, 0.66), (0.5, 0.688), (0.0, 0.70), (-1.0, 0.70), (-1.7, 0.685)], 0.25)
    flank = lambda x, z: belt(x) - 0.16 * (z - 0.97) - 0.05 * np.maximum(z - 0.97, 0) ** 2
    line = soft([(0.6, 1.44), (0.3, 1.475), (0.0, 1.488), (-0.8, 1.49), (-1.5, 1.475), (-1.8, 1.46)], 0.2)
    roof = lambda x, y: line(x) - 0.03 * (y / 0.6) ** 2 + 0.004 * np.cos(y * 2 * math.pi / 0.2) * ramp(0.5, 0.44, y) * ramp(0.2, 0.1, x) * ramp(-1.42, -1.3, x)
    screen = (soft([(0.8, 0.78), (0.97, 0.665), (1.45, 0.345), (1.6, 0.245)], 0.08), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.018), (0.7, 0.06)], 0.12))
    back = (soft([(0.8, -1.60), (1.0, -1.60), (1.45, -1.555), (1.6, -1.54)], 0.08), soft([(-0.3, 0.0), (0.0, 0.0), (0.5, 0.015), (0.8, 0.05)], 0.15))
    cab = Slab(flank, roof, screen, back, (0.05, 0.08, 0.055))
    car = Car(Body(low, cab, 0.025), Wrap(1.36, -1.22, 0.36, 0.36), ax, r_tyre, 0.195, 0.785, arch)
    w, S, R = car.wrap, car.wrap.side, car.wrap.rear

    bonnet = resample(rounded([(1.725, 0.0), (1.715, 0.35, 0.3), (1.68, 0.585, 0.05), (1.3, 0.625, 0.4), (0.70, 0.635)], 0.06, False), 0.06, False)
    glass = pillar_line(car, flank, screen, 0.995, 1.425, 0.04)
    ditch_x = np.linspace(0.29, -1.43, 22)
    ditch = np.stack([ditch_x, flank(ditch_x, line(ditch_x)) - 0.035], 1)
    header = rounded([(-1.43, ditch[-1][1]), (-1.47, ditch[-1][1] - 0.05, 0.03), (-1.48, 0.3, 0.3), (-1.483, 0.0)], 0.06, False)
    outer = np.concatenate([car.to_wrap(TOP, bonnet), w.flat(car.body.lift(FRONT, glass)[0]), car.to_wrap(TOP, ditch), car.to_wrap(TOP, header)[1:], lower_edge(car, 0.34, 0.345, 0.36)])

    opening = rounded(car.x([(0.55, 1.0, 0.03), (0.30, 1.392, 0.06), (-0.33, 1.402, 0.03), (-0.33, 1.0, 0.03)]), 0.08)
    opening2 = rounded(car.x([(-0.45, 1.0, 0.05), (-0.45, 1.402, 0.05), (-1.40, 1.395, 0.06), (-1.42, 1.0, 0.06)]), 0.08)
    pane = grow(opening, -0.018)
    pane2 = grow(opening2, -0.02)
    mouth = rounded([(0.0, 0.655), (0.42, 0.658, 0.03), (0.43, 0.845, 0.03), (0.0, 0.85)], 0.06)
    socket = oval(0.555, 0.752, 0.087, 0.086, 22)
    rear_glass = rounded([(R(0.0), 1.02), (R(0.50), 1.02, 0.06), (R(0.485), 1.385, 0.06), (R(0.0), 1.39)], 0.07)
    lights = rounded([(R(0.60), 0.62, 0.015), (R(0.71), 0.62, 0.015), (R(0.71), 0.89, 0.015), (R(0.60), 0.89, 0.015)], 0.06)
    signal = rounded([(0.70, 0.70, 0.012), (0.77, 0.70, 0.012), (0.77, 0.81, 0.012), (0.70, 0.81, 0.012)], 0.06)
    door = rounded(car.x([(0.62, 0.40, 0.04), (0.63, 0.96, 0.06), (0.60, 1.0, 0.02), (0.325, 1.422, 0.06), (-0.375, 1.432, 0.03), (-0.385, 0.40, 0.05)]), 0.08)
    gate = np.concatenate([rounded([(R(0.0), 0.485), (R(0.56), 0.485, 0.04), (R(0.565), 0.9, 0.3), (R(0.55), 1.415, 0.04)], 0.08, False), w.flat(car.body.lift(TOP, arr(((-1.476, 0.45),)))[0])])
    slits = shut(car, (door, True), (gate, False), (oval(S(-1.38), 0.72, 0.07, 0.07, 18, 2.4), True), (resample(arr([(0, 0.565), (S(ax[0] + arch * 0.8), 0.565)]), 0.1, False), False))
    lines = flow(car, lambda x: hood(x) - 0.03, (-0.10, -0.06, -0.03, 0.0, 0.03), 1.32, -1.2, 0.2) + level(S(1.32), S(-1.2), (0.75, 0.794, 0.806, 0.82)) + level(0, 0.9, (0.90,))
    shell = panel(car.on, outer, [opening, opening2, mouth, socket, rear_glass, lights, signal], slits, lines)
    finish_shell(car, shell)

    lid(car, TOP, np.concatenate([bonnet, rounded([(0.70, 0.635), (0.665, 0.60, 0.03), (0.70, 0.3, 0.3), (0.71, 0.0)], 0.08, False)[1:]]), bonnet)
    head = rounded([(0.335, 0.0), (0.325, 0.3, 0.3), (0.285, 0.53, 0.04)], 0.08, False)
    top_out = np.concatenate([head, ditch[ditch[:, 0] < 0.25] - (0, 0.01), header[1:]])
    lid(car, TOP, top_out, header, 0.003, 0.012, cell=0.25, tol=9)
    rail = car.body.lift(TOP, ditch - (0, 0.004))[0] + (0, 0, 0.006)
    car.add(*both(tube("CarPaint", rail[::2], 0.009, 6, (1, 1, 0))))
    windscreen(car, glass, head, [(0.0, 0.975), (0.4, 0.98)], 0.03)
    framed_glass(car, w, rear_glass, 0.03, -0.004, 0.2)
    cowl = rounded([(0.75, 0.0), (0.72, 0.4), (0.69, 0.62), (0.58, 0.62), (0.64, 0.4), (0.66, 0.0)], 0.1)
    car.add(*both([panel(car.sunk(-0.015, TOP), cowl, mat="CarTrim", col=PLASTIC, cell=0.25)]))
    for o, p in ((opening, pane), (opening2, pane2)):
        side_windows(car, o, [p])

    # front: slotted black grille, round lamps, separate bumpers, flares, steps
    grille(car, mouth, 0.03, bar_col=PLASTIC)
    for s in np.linspace(0.035, 0.385, 6):
        car.add(*both([pillow("CarPaint", (0.02, 0.026, 0.175), 0.008, (1, 1, 0), 1).moved(by=(1.757 - 0.10 * s**2, s, 0.753))]))
    car.add(*round_lamp(car, 0.555, 0.752, 0.078))
    tail_lamp(car, signal, [(grow(signal, 0.05), (0.6, 0.18, 0.01))], 0.002)
    tail_lamp(car, lights, [(arr([(R(0.5), 0.70), (R(0.9), 0.70), (R(0.9), 0.755), (R(0.5), 0.755)]), (0.5, 0.46, 0.45)), (arr([(R(0.5), 0.755), (R(0.9), 0.755), (R(0.9), 0.81), (R(0.5), 0.81)]), (0.6, 0.18, 0.01))])
    for x in ax:
        car.add(wheel_well(car, x))
        arch_flare(car, x)
    y = np.linspace(-1, 1, 11)
    bar = lambda x, half, z, h, bow: beam("CarTrim", np.stack([x - np.sign(x) * bow * np.abs(y) ** 3, half * y, 0 * y + z], 1), 0.11, h, 0.03, PLASTIC)
    car.add(bar(1.755, 0.755, 0.47, 0.17, 0.10), bar(-1.63, 0.735, 0.43, 0.13, 0.05))
    car.add(*both([pillow("CarTrim", (1.35, 0.09, 0.05), 0.02, BLACK, 1).moved(by=(0.03, 0.72, 0.345))]))
    spare = [p.moved(turn("y", -90) @ turn("z", 20), (-1.71, 0.06, 0.79)) for p in [tyre(0.325, 0.18, 0.19), *alloy(0.19, 0.18, 6)[:-3]]]
    car.add(*spare, pillow("CarTrim", (0.12, 0.2, 0.2), 0.03, BLACK, 1).moved(by=(-1.65, 0.06, 0.79)))
    car.add(plate((1.812, 0, 0.47), 0), plate((-1.69, -0.40, 0.565), 0, True))
    car.add(mirror(car, 0.52, 1.07, 0.862, (0.10, 0.145, 0.125), "CarTrim", PLASTIC, False), handle(car, -0.28, 0.86, "CarTrim", PLASTIC, 0.15))
    wheels(car, alloy(0.196, 0.195, 6), 0.196, 0)
    cockpit(car, 0.42, 1.0, 0.62, 0.46, [(-0.14, 0.33)], (-0.86, 1.05, 0.42))
    car.add(tub(car, -1.5, 0.68, 0.66, 0.42, 0.97))
    under(car, 3.1, 0.55, 0.36)
    exhaust(car, -1.66, -0.45, 0.30, 0.026, 0.35)
    return car


def bed_wall(car, line, z_floor, thick=0.05, top=0.93):
    """The rolled rim and inner side of an open bed, from the outer edge `line` (wrap drawing) inwards."""
    p, n, _ = car.on(arr(line))
    t = unit(np.gradient(p, axis=0))
    inwards = unit(np.cross(arr((0, 0, 1)), t))
    inwards *= np.sign(-(inwards * n).sum(1, keepdims=True))
    corner = 1 / np.clip(np.abs((inwards * n).sum(1, keepdims=True)), 0.8, 1)
    at = lambda d, z: np.column_stack([(p + inwards * d * corner)[:, :2], np.full(len(p), z)])
    rows = [at(0.0005, p[0][2] - 0.004), at(0.003, top - 0.005), at(0.009, top), at(thick - 0.008, top), at(thick, top - 0.008), at(thick, z_floor)]
    for r in rows:
        r[-1, 1] = 0
    wall = skin("CarPaint", rows, (1, 1, 0), closed=False)[0]
    up = wall.no[2 * len(p) : 3 * len(p), 2].mean() < 0
    wall.no = -wall.no if up else wall.no
    wall.tri = facing(wall.co, wall.no, wall.tri)
    return wall


def pickup():
    """An older small two-seat pickup with an open steel bed, 4.2 m."""
    ax, r_tyre, arch = (1.27, -1.20), 0.315, 0.372
    plan = soft([(2.2, 0.74), (1.6, 0.775), (1.1, 0.785), (0.0, 0.79), (-1.5, 0.79), (-2.2, 0.775)], 0.3)
    sec = soft([(0.2, -0.07), (0.3, -0.035), (0.42, -0.012), (0.55, -0.002), (0.72, 0.0), (0.82, -0.005), (0.92, -0.02), (1.0, -0.045), (1.1, -0.08)], 0.05)
    plain = old_car_sides(ax, r_tyre, plan, sec, 0.014, 0.10)
    side = lambda x, z: plain(x, z) + 0.007 * crest(z - 0.77, 0.02, 0.05)
    hood = soft([(2.3, 0.845), (1.9, 0.885), (1.5, 0.925), (1.1, 0.95), (0.7, 0.965), (0.0, 0.965), (-0.40, 0.955), (-0.5, 0.93), (-2.3, 0.93)], 0.12)
    deck = lambda x, y: hood(x) - np.where(x > -0.43, 0.035 * (y / 0.75) ** 2, 0) + 0.010 * ramp(0.36, 0.30, y) * ramp(1.95, 1.7, x) * ramp(0.6, 0.8, x)
    nose = (soft([(0.2, 1.97), (0.4, 1.995), (0.6, 2.0), (0.78, 1.995), (0.87, 1.965), (1.0, 1.90)], 0.05), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.015), (0.65, 0.05), (0.8, 0.11)], 0.15))
    tail = (soft([(0.2, -2.0), (0.5, -2.01), (1.2, -2.01)], 0.05), soft([(-0.3, 0.0), (0.0, 0.0), (0.6, 0.004), (0.8, 0.02)], 0.15))
    low = Slab(side, deck, nose, tail, (0.13, 0.06, lambda x: np.where(x < -0.44, 0.025, 0.05)))
    belt = soft([(1.2, 0.62), (0.8, 0.685), (0.4, 0.715), (0.0, 0.72), (-0.6, 0.715)], 0.2)
    flank = lambda x, z: belt(x) - 0.20 * (z - 0.95) - 0.15 * np.maximum(z - 0.95, 0) ** 2
    line = soft([(0.8, 1.42), (0.5, 1.455), (0.2, 1.482), (-0.1, 1.488), (-0.4, 1.475), (-0.6, 1.46)], 0.15)
    roof = lambda x, y: line(x) - 0.04 * (y / 0.6) ** 2
    screen = (soft([(0.8, 1.10), (0.95, 0.965), (1.2, 0.71), (1.43, 0.465), (1.6, 0.29)], 0.10), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.02), (0.5, 0.055), (0.7, 0.12)], 0.12))
    back = (soft([(0.8, -0.40), (1.0, -0.395), (1.4, -0.35), (1.6, -0.325)], 0.08), soft([(-0.3, 0.0), (0.0, 0.0), (0.5, 0.012), (0.8, 0.05)], 0.15))
    cab = Slab(flank, roof, screen, back, (0.055, 0.075, 0.075))
    car = Car(Body(low, cab, 0.028), Wrap(1.55, -1.60, 0.36, 0.40), ax, r_tyre, 0.185, 0.785, arch)
    w, S, R = car.wrap, car.wrap.side, car.wrap.rear

    bonnet = resample(rounded([(1.955, 0.0), (1.945, 0.35, 0.3), (1.905, 0.62, 0.05), (1.5, 0.675, 0.4), (0.99, 0.675)], 0.06, False), 0.06, False)
    glass = pillar_line(car, flank, screen, 0.985, 1.41, 0.042)
    ditch_x = np.linspace(0.45, -0.27, 12)
    ditch = np.stack([ditch_x, flank(ditch_x, line(ditch_x)) - 0.05], 1)
    corner = pillar_line(car, flank, back, 1.415, 0.975, 0.035)
    corner3 = car.body.lift(REAR, corner)[0]
    rail = np.array([(s, 0.917) for s in np.linspace(S(-0.462), w.end, 26)])
    outer = np.concatenate([car.to_wrap(TOP, bonnet), w.flat(car.body.lift(FRONT, glass)[0]), car.to_wrap(TOP, ditch), w.flat(corner3), rail, lower_edge(car, 0.34, 0.30, 0.34)])
    opening = rounded(car.x([(0.74, 0.985, 0.03), (0.40, 1.358, 0.07), (-0.05, 1.378, 0.3), (-0.225, 1.372, 0.04), (-0.255, 0.985, 0.03)]), 0.07)
    vent_pane = rounded(car.x([(0.655, 1.0, 0.02), (0.44, 1.255, 0.03), (0.44, 1.0, 0.02)]), 0.08)
    pane = rounded(car.x([(0.41, 1.0, 0.02), (0.41, 1.325, 0.03), (0.385, 1.34, 0.02), (-0.05, 1.36, 0.3), (-0.205, 1.354, 0.04), (-0.235, 1.0, 0.03)]), 0.08)
    face = rounded([(0.0, 0.645), (0.60, 0.648, 0.02), (0.83, 0.655, 0.03), (0.83, 0.80, 0.03), (0.60, 0.81, 0.02), (0.0, 0.815)], 0.06)
    lights = rounded([(R(0.655), 0.60, 0.012), (R(0.775), 0.60, 0.012), (R(0.775), 0.86, 0.012), (R(0.655), 0.86, 0.012)], 0.06)
    signal = rounded([(0.985, 0.66, 0.012), (1.075, 0.66, 0.012), (1.075, 0.785, 0.012), (0.985, 0.785, 0.012)], 0.06)
    door = rounded(car.x([(0.70, 0.355, 0.05), (0.74, 0.93, 0.1), (0.775, 0.985, 0.03), (0.42, 1.386, 0.08), (-0.05, 1.402, 0.3), (-0.265, 1.392, 0.03), (-0.29, 0.9, 0.3), (-0.285, 0.355, 0.05)]), 0.08)
    gap = resample(arr([(S(-0.437), 0.28), (S(-0.437), 0.99)]), 0.08, False)
    gate = rounded([(R(0.625), 0.95), (R(0.625), 0.50, 0.03), (R(0.0), 0.50)], 0.08, False)
    slits = shut(car, (door, True), (gate, False), (oval(S(-0.75), 0.74, 0.065, 0.065, 18, 2.4), True), (resample(arr([(0, 0.60), (S(ax[0] + arch * 0.75), 0.60)]), 0.1, False), False))
    slits += shut(car, (gap, False), width=0.022)
    lines = flow(car, lambda x: hood(x) - 0.03, (-0.09, -0.05, -0.02, 0.01), 1.5, -0.40, 0.18) + level(S(1.5), S(-1.55), (0.72, 0.764, 0.776, 0.79)) + level(S(-0.45), S(-1.55), (0.90,))
    lines += [resample(arr([(s, 0.54), (s, 0.87)]), 0.2, False) for s in ()]
    shell = panel(car.on, outer, [opening, face, lights, signal], slits, lines)
    corner_seam = lambda p: (p[:, 0] < -0.25) & (p[:, 0] > -0.45) & (p[:, 2] > 0.965) & (np.abs(p[:, 1]) < flank(p[:, 0], p[:, 2]) - 0.02) & (p[:, 2] < 1.41)
    finish_shell(car, shell, skip=lambda p: corner_seam(p) | (p[:, 0] < -0.45) & (p[:, 2] > 0.91))
    car.add(*both([bed_wall(car, rail, 0.55)]))

    lid(car, TOP, np.concatenate([bonnet, rounded([(0.99, 0.675), (0.95, 0.63, 0.04), (0.98, 0.3, 0.3), (0.99, 0.0)], 0.08, False)[1:]]), bonnet)
    head = rounded([(0.475, 0.0), (0.46, 0.3, 0.3), (0.405, 0.52, 0.05)], 0.07, False)
    tip = rounded([(-0.27, ditch[-1][1] - 0.01), (-0.29, 0.45, 0.04), (-0.295, 0.0)], 0.08, False)
    lid(car, TOP, np.concatenate([head, ditch[ditch[:, 0] < 0.38] - (0, 0.01), tip[1:]]), None, 0.003, 0.012, cell=0.25)
    car.add(*both([ribbon(car.over(TOP), ditch - (0, 0.005), 0.02, -0.006, col=BLACK), ribbon(car.over(TOP), tip, 0.03, -0.0125)]))
    windscreen(car, glass, head, [(0.0, 0.965), (0.4, 0.97)], 0.03)
    cowl = rounded([(1.03, 0.0), (1.01, 0.4), (0.97, 0.665), (0.80, 0.665), (0.87, 0.4), (0.93, 0.0)], 0.1)
    car.add(*both([panel(car.sunk(-0.018, TOP), cowl, mat="CarTrim", col=PLASTIC, cell=0.25)]))
    side_windows(car, opening, [vent_pane, pane])
    top_line = car.body.lift(TOP, tip - (0.004, 0))[0][:, 1:]
    wall = np.concatenate([corner + (0.006, 0), [(0.35, 0.96), (0.0, 0.96)], top_line[top_line[:, 0] < corner[0][0] - 0.03][::-1]])
    window = rounded([(0.0, 1.03), (0.53, 1.03, 0.05), (0.49, 1.34, 0.05), (0.0, 1.35)], 0.08)
    rear_wall = panel(car.over(REAR), wall, [window], cell=0.25)
    car.add(*both([hem(rear_wall, 0.012, skip=lambda p: np.abs(p[:, 1]) > 0.53), rear_wall]))
    framed_glass(car, REAR, half_inset(window, -0.002), 0.025, -0.005)

    # the bed: floor with ribs, front board, wheel boxes, a rack behind the cab
    steel = (1, 1, 0)
    z0, ribs = 0.56, np.linspace(-0.735, 0.735, 43)
    wave = z0 + 0.010 * np.clip(2.2 * np.cos(ribs * 2 * math.pi / 0.14), -1, 1)
    floor = skin("CarPaint", [np.stack([np.full(43, x), ribs, wave], 1) for x in (-0.47, -1.96)], (0.6, 1, 0), closed=False)[0]
    floor.no = np.where(floor.no[:, 2:] < 0, -floor.no, floor.no)
    floor.tri = facing(floor.co, floor.no, floor.tri)
    car.add(floor, pillow("CarPaint", (0.03, 1.50, 0.42), 0.012, steel, 1).moved(by=(-0.462, 0, 0.745)))
    car.add(*both([pillow("CarPaint", (0.84, 0.26, 0.24), 0.05, steel, 2).moved(by=(ax[1], 0.63, 0.62))]))
    post = [(-0.50, 0.70, 0.92), (-0.50, 0.68, 1.42), (-0.50, 0.62, 1.465), (-0.50, 0.0, 1.465)]
    car.add(*both(tube("CarTrim", bend(post, 3), 0.018, 8, (0.02, 0.02, 0.021))))
    car.add(*tube("CarTrim", [(-0.50, -0.68, 1.22), (-0.50, 0.68, 1.22)], 0.014, 8, (0.02, 0.02, 0.021)))
    car.add(*both([tube("CarTrim", [(-0.50, 0.3, 0.93), (-0.50, 0.3, 1.465)], 0.012, 6, (0.02, 0.02, 0.021))[0]]))
    car.add(*both([beam("CarTrim", [(-0.62 - 0.33 * k, 0.797, 0.875), (-0.70 - 0.33 * k, 0.797, 0.875)], 0.012, 0.012, 0.005, BLACK)[0] for k in range(4)]))

    # front: grille and lamps in one black frame, chrome bumper, signals
    grille(car, face, 0.028, [resample(arr([(0, z), (0.50, z)]), 0.1, False) for z in (0.675, 0.70, 0.73, 0.76, 0.788)], bar_col=(0.05, 0.05, 0.052), bar=0.011)
    classic_lamp(car, rounded([(0.545, 0.657, 0.015), (0.815, 0.665, 0.02), (0.815, 0.792, 0.02), (0.545, 0.802, 0.015)], 0.05), 0.02, (0.68, 0.728))
    tail_lamp(car, signal, [(grow(signal, 0.05), (0.6, 0.18, 0.01))], 0.002)
    band = lambda z0, z1: arr([(R(0.6), z0), (R(0.9), z0), (R(0.9), z1), (R(0.6), z1)])
    tail_lamp(car, lights, [(band(0.60, 0.665), (0.5, 0.46, 0.45)), (band(0.79, 0.90), (0.6, 0.18, 0.01))])
    y = np.linspace(-1, 1, 13)
    car.add(beam("CarRim", np.stack([2.035 - 0.13 * np.abs(y) ** 4, 0.785 * y, 0 * y + 0.485], 1), 0.05, 0.15, 0.02, (0.5, 0.5, 0.5)))
    car.add(beam("CarTrim", np.stack([2.0 - 0.13 * np.abs(y) ** 4, 0.75 * y, 0 * y + 0.36], 1), 0.05, 0.12, 0.02, PLASTIC))
    car.add(beam("CarTrim", np.stack([-2.035 + 0.02 * np.abs(y) ** 4, 0.77 * y, 0 * y + 0.42], 1), 0.08, 0.13, 0.02, (0.022, 0.022, 0.023)))
    car.add(plate((2.066, 0, 0.485), 0), plate((-2.08, 0, 0.42), 0, True))
    car.add(pillow("CarTrim", (0.012, 0.16, 0.05), 0.005, BLACK, 1).moved(by=(-2.015, 0, 0.80)))
    car.add(mirror(car, 0.62, 1.055, 0.874, (0.09, 0.14, 0.13), "CarTrim", PLASTIC, False), handle(car, -0.17, 0.86, "CarTrim", PLASTIC, 0.15))
    car.add(wheel_well(car, ax[0]), wheel_well(car, ax[1], 0.55))
    wheels(car, steel_wheel(0.184, 0.185), 0.184, 0)
    cockpit(car, 0.66, 0.955, 0.66, 0.42, [(0.06, 0.34)])
    car.add(tub(car, -0.36, 0.95, 0.70, 0.40, 0.95))
    under(car, 3.6, 0.55, 0.34)
    exhaust(car, -1.98, 0.50, 0.33, 0.028, 0.4)
    return car


def van():
    """A small white panel van, 4.45 m: short bonnet, tall square load box, double rear doors."""
    ax, r_tyre, arch = (1.42, -1.31), 0.315, 0.365
    plan = soft([(2.4, 0.78), (1.8, 0.85), (1.3, 0.872), (0.6, 0.876), (-1.6, 0.876), (-2.3, 0.862)], 0.3)
    sec = soft([(0.1, -0.10), (0.2, -0.055), (0.32, -0.02), (0.5, -0.004), (0.7, 0.0), (0.9, -0.006), (1.02, -0.022), (1.12, -0.05)], 0.07)
    plain = old_car_sides(ax, r_tyre, plan, sec, 0.010)
    side = lambda x, z: plain(x, z) + 0.008 * crest(z - 0.86, 0.03, 0.07) * ramp(1.7, 1.3, x)
    hood = soft([(2.4, 0.84), (2.05, 0.925), (1.7, 1.005), (1.4, 1.055), (1.1, 1.075), (0.4, 1.08), (-2.4, 1.08)], 0.15)
    deck = lambda x, y: hood(x) - 0.06 * (y / 0.8) ** 2 + 0.010 * crest(np.abs(y) - 0.45 + 0.1 * (2.0 - x), 0.05, 0.09) * ramp(2.15, 1.9, x) * (x > 1)
    nose = (soft([(0.1, 2.12), (0.25, 2.18), (0.45, 2.215), (0.60, 2.218), (0.63, 2.19), (0.75, 2.165), (0.85, 2.12), (0.95, 2.02), (1.1, 1.80)], 0.03), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.018), (0.5, 0.06), (0.7, 0.14), (0.85, 0.25)], 0.15))
    tail = (soft([(0.1, -2.15), (0.3, -2.19), (0.48, -2.205), (0.51, -2.165), (1.0, -2.165), (1.9, -2.10)], 0.03), soft([(-0.3, 0.0), (0.0, 0.0), (0.6, 0.01), (0.9, 0.05)], 0.15))
    low = Slab(side, deck, nose, tail, (0.18, 0.07, 0.07))
    belt = soft([(1.6, 0.70), (1.2, 0.785), (0.8, 0.825), (0.3, 0.845), (-0.3, 0.852), (-2.3, 0.845)], 0.25)
    flank = lambda x, z: belt(x) - (0.16 * ramp(0.0, 1.2, x) + 0.055) * (z - 1.05) - 0.04 * np.maximum(z - 1.05, 0) ** 2
    line = soft([(1.2, 1.66), (0.8, 1.79), (0.5, 1.845), (0.1, 1.868), (-1.0, 1.872), (-1.9, 1.862), (-2.3, 1.85)], 0.25)
    roof = lambda x, y: line(x) - 0.035 * (y / 0.7) ** 2 + 0.005 * np.cos(y * 2 * math.pi / 0.24) * ramp(0.62, 0.52, y) * ramp(0.3, -0.5, x) * ramp(-2.0, -1.5, x)
    screen = (soft([(0.9, 1.75), (1.05, 1.52), (1.4, 1.07), (1.75, 0.66), (1.95, 0.44)], 0.12), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.025), (0.5, 0.075), (0.8, 0.20)], 0.12))
    back = (soft([(0.9, -2.165), (1.1, -2.16), (1.8, -2.105), (2.0, -2.09)], 0.08), soft([(-0.3, 0.0), (0.0, 0.0), (0.6, 0.01), (0.9, 0.05)], 0.15))
    cab = Slab(flank, roof, screen, back, (0.07, 0.06, 0.09))
    dent = lambda x, y, z: -0.007 * ramp(-0.80, -0.83, x) * ramp(-2.0, -1.97, x) * ramp(1.10, 1.13, z) * ramp(1.66, 1.63, z) * (y > 0.6) - 0.02 * ramp(0.30, 0.27, y) * ramp(0.765, 0.78, z) * ramp(0.935, 0.92, z) * (x < -1.9)
    car = Car(Body(low, cab, 0.03, dent, 0.95), Wrap(1.62, -1.78, 0.38, 0.46), ax, r_tyre, 0.195, 0.862, arch)
    w, S, R = car.wrap, car.wrap.side, car.wrap.rear

    bonnet = resample(rounded([(2.085, 0.0), (2.075, 0.25, 0.3), (2.03, 0.48, 0.12), (1.90, 0.67, 0.12), (1.65, 0.745, 0.4), (1.36, 0.745)], 0.06, False), 0.06, False)
    glass = pillar_line(car, flank, screen, 1.085, 1.755, 0.045, 18)
    ditch_x = np.linspace(0.62, -2.0, 30)
    ditch = np.stack([ditch_x, flank(ditch_x, line(ditch_x)) - 0.055], 1)
    header = rounded([(-2.0, ditch[-1][1]), (-2.045, ditch[-1][1] - 0.05, 0.04), (-2.055, 0.3, 0.3), (-2.058, 0.0)], 0.06, False)
    outer = np.concatenate([car.to_wrap(TOP, bonnet), w.flat(car.body.lift(FRONT, glass)[0]), car.to_wrap(TOP, ditch), car.to_wrap(TOP, header)[1:], lower_edge(car, 0.18, 0.21, 0.27)])
    opening = rounded(car.x([(1.22, 1.055, 0.03), (0.73, 1.655, 0.08), (0.30, 1.675, 0.06), (0.255, 1.05, 0.04)]), 0.08)
    small = rounded(car.x([(1.13, 1.075, 0.02), (0.90, 1.365, 0.03), (0.90, 1.075, 0.02)]), 0.08)
    pane = rounded(car.x([(0.86, 1.075, 0.02), (0.86, 1.455, 0.03), (0.725, 1.63, 0.06), (0.32, 1.65, 0.05), (0.28, 1.072, 0.03)]), 0.08)
    lamp = rounded([(0.50, 0.70, 0.03), (0.86, 0.70, 0.08), (1.02, 0.76, 0.05), (1.07, 0.93, 0.05), (0.90, 0.915, 0.12), (0.62, 0.83, 0.2), (0.50, 0.795, 0.03)], 0.05)
    smile = rounded([(0.0, 0.68), (0.40, 0.685, 0.03), (0.44, 0.785, 0.03), (0.0, 0.80)], 0.06)
    mouth = rounded([(0.0, 0.27), (0.55, 0.275, 0.03), (0.60, 0.40, 0.03), (0.0, 0.405)], 0.06)
    lights = rounded([(R(0.79), 0.83, 0.02), (R(0.90), 0.83, 0.02), (R(0.915), 1.25, 0.03), (R(0.80), 1.27, 0.02)], 0.06)
    window = rounded([(R(0.10), 1.17, 0.04), (R(0.62), 1.17, 0.05), (R(0.585), 1.65, 0.05), (R(0.10), 1.66, 0.04)], 0.08)
    door = rounded(car.x([(1.02, 0.27, 0.05), (1.115, 0.62, 0.3), (1.16, 0.98, 0.1), (1.275, 1.06, 0.03), (0.75, 1.69, 0.09), (0.265, 1.712, 0.04), (0.205, 1.0, 0.4), (0.20, 0.27, 0.05)]), 0.08)
    slide = rounded(car.x([(0.175, 0.27, 0.05), (0.18, 1.0, 0.4), (0.235, 1.715, 0.04), (-0.68, 1.725, 0.05), (-0.755, 1.0, 0.4), (-0.74, 0.27, 0.05)]), 0.08)
    track_line = resample(arr(car.x([(-0.76, 1.03), (-1.92, 1.03)])), 0.1, False)
    bumper1 = rounded([(0, 0.625), (0.7, 0.625, 0.3), (1.15, 0.64, 0.1), (S(ax[0] + arch * 0.8), 0.55)], 0.07, False)
    bumper2 = rounded([(S(ax[1] - arch * 0.85), 0.505), (R(0), 0.505)], 0.08, False)
    gate = np.concatenate([rounded([(R(0.755), 0.508), (R(0.765), 1.0, 0.3), (R(0.735), 1.78, 0.05)], 0.08, False), w.flat(car.body.lift(TOP, arr(((-2.05, 0.60),)))[0])])
    slits = shut(car, (door, True), (slide, True), (bumper1, False), (bumper2, False), (gate, False), (oval(S(-1.85), 0.80, 0.075, 0.075, 18, 2.6), True))
    slits += shut(car, (track_line, False), width=0.018)
    lines = flow(car, lambda x: hood(x) - 0.06, (-0.13, -0.09, -0.05, -0.01, 0.03), 1.6, -1.75, 0.2) + level(S(1.6), S(-1.7), (0.79, 0.854, 0.866, 0.89)) + level(R(0), R(0.95), (0.43, 0.47, 0.525, 0.57)) + level(0, 0.95, (0.57, 0.605, 0.65)) + level(0, S(1.06), (0.46,))
    lines += well_edges(car, 0.27, 0.78, 0.92, 0.03, 0.015)
    for a, b in ((0.0, 0.0), (0.03, 0.03)):
        ring = arr(car.x([(-0.80 - a, 1.10 + b), (-2.0 + a, 1.10 + b), (-2.0 + a, 1.66 - b), (-0.80 - a, 1.66 - b)]))
        lines.append(resample(np.concatenate([ring, ring[:1]]), 0.1, False))
    shell = panel(car.on, outer, [opening, lamp, smile, mouth, lights, window], slits, lines)
    front = [(-0.1, 0.1), (S(1.06), 0.1), (S(1.06), 0.46), (-0.1, 0.46)]
    rear = [(S(-1.35), 0.1), (R(-0.1), 0.1), (R(-0.1), 0.505), (S(ax[1] - arch * 0.85), 0.505), (S(-1.35), 0.4)]
    finish_shell(car, shell, [front, rear])

    lid(car, TOP, np.concatenate([bonnet, rounded([(1.36, 0.745), (1.32, 0.70, 0.05), (1.40, 0.35, 0.3), (1.43, 0.0)], 0.08, False)[1:]]), bonnet)
    head = rounded([(0.675, 0.0), (0.655, 0.3, 0.3), (0.585, 0.60, 0.05)], 0.08, False)
    lid(car, TOP, np.concatenate([head, ditch[ditch[:, 0] < 0.53] - (0, 0.012), header[1:]]), header, 0.003, 0.012, cell=0.3, tol=9)
    car.add(*both([ribbon(car.over(TOP), ditch - (0, 0.006), 0.022, -0.006, col=BLACK)]))
    windscreen(car, glass, head, [(0.0, 1.06), (0.4, 1.07)])
    cowl = rounded([(1.49, 0.0), (1.46, 0.36, 0.2), (1.35, 0.735), (1.14, 0.735), (1.25, 0.5, 0.2), (1.37, 0.0)], 0.1)
    car.add(*both([panel(car.sunk(-0.02, TOP), cowl, mat="CarTrim", col=PLASTIC, cell=0.25)]))
    side_windows(car, opening, [small, pane])
    p = panel(car.sunk(-0.004), window, lines=[np.concatenate([q, q[:1]]) for q in [grow(window, -0.035)]], mat="CarGlass", col=(0, 0, 0.7), cell=0.3)
    clear = inside(grow(window, -0.035), p.flat[p.tri].mean(1))
    car.add(*both([p.where(clear), p.where(~clear, col=(1, 0, 0))]))
    seam = both([ribbon(car.on, resample(arr([(w.end - 0.0016, 0.51), (w.end - 0.0016, 1.83)]), 0.1, False), 0.0032, 0.001)])
    car.add(seam)
    for x0, x1 in ((0.96, 0.24), (0.13, -0.70), (-0.79, -0.95)):
        moulding(car, car.x([(x0, 0.505), (x1, 0.505)]), 0.09, 0.009)

    headlamp(car, lamp, [(0.62, 0.755, 0.040), (0.775, 0.785, 0.048)], (0.10, 0.10, 0.105))
    band = lambda z0, z1: arr([(R(0.7), z0), (R(1.0), z0), (R(1.0), z1), (R(0.7), z1)])
    tail_lamp(car, lights, [(band(0.93, 1.02), (0.5, 0.46, 0.45)), (band(1.02, 1.11), (0.55, 0.14, 0.012))])
    grille(car, smile, 0.03, [resample(arr([(0, z), (0.42, z)]), 0.1, False) for z in (0.71, 0.74, 0.77)], bar=0.010)
    grille(car, mouth, 0.03, [resample(arr([(0, z), (0.56, z)]), 0.1, False) for z in (0.31, 0.355)])
    car.add(plate((2.221, 0, 0.535), 1), plate((-2.150, 0, 0.85), 2, True))
    car.add(mirror(car, 1.05, 1.16, 0.927, (0.14, 0.17, 0.20), "CarTrim", PLASTIC, False), handle(car, 0.34, 0.93, "CarTrim", PLASTIC), handle(car, 0.08, 0.93, "CarTrim", PLASTIC))
    car.add(pillow("CarTrim", (0.03, 0.05, 0.16), 0.01, PLASTIC, 1).moved(by=(-2.17, 0.06, 0.98)))
    for x in ax:
        car.add(wheel_well(car, x, 0.5))
    wheels(car, cover(0.2, 0.195, 8), 0.2, 0)
    cockpit(car, 1.02, 1.04, 0.74, 0.42, [(0.30, 0.40)])
    car.add(tub(car, 0.02, 1.35, 0.78, 0.38, 1.05), pillow("CarTrim", (0.03, 1.56, 1.3), 0.01, (0.12, 0.12, 0.12), 1).moved(by=(0.0, 0, 1.08)))
    car.add(aerial(car, 0.40, 0, 0.05, 60))
    under(car, 4.0, 0.7, 0.25)
    exhaust(car, -2.10, 0.48, 0.24, 0.028)
    return car


def steel_wheel(rim, w, holes=8, col=(0.32, 0.32, 0.33)):
    """A plain pressed-steel wheel: dished disc with round holes, nuts and a hub cap."""
    top = w / 2 - 0.02
    rise = lambda p, a: np.interp(p, [0, 0.05, 0.075, 0.11, 0.14, rim * 0.93, rim], [top - 0.03, top - 0.03, top - 0.012, top - 0.006, top - 0.03, top - 0.04, top - 0.03])
    ports = [spun(oval(0.128, 0, 0.012, 0.014, 8), k, holes) for k in range(holes)]
    face = panel(Dish(rise), oval(0, 0, rim, rim, 28), ports, cell=0.06, least=0.018, tol=16, mat="CarRim", col=col)
    lip = lathe("CarRim", [(rim - 0.008, top - 0.03), (rim - 0.004, top + 0.004), (rim + 0.004, top + 0.012), (rim + 0.004, top)][::-1], 28, col, 50)
    hub = lathe("CarRim", [(0.0, top + 0.012), (0.024, top + 0.010), (0.03, top - 0.002), (0.031, top - 0.03)], 12, CHROME, 40)
    nuts = [lathe("CarRim", [(0.0, top - 0.008), (0.009, top - 0.010), (0.010, top - 0.03)], 6, GREY, 30).moved(by=(*spun(arr(((0.055, 0),)), k, 5)[0], 0)) for k in range(5)]
    return [face, hem(face, 0.01, 0.002, skip=lambda m: np.hypot(m[:, 0], m[:, 1]) > rim - 0.01), lip, hub, lathe("CarTrim", [(0.0, top - 0.07), (rim - 0.01, top - 0.07)], 14, VOID), *nuts]


def saloon():
    """A plain budget saloon with four doors and a short boot, 4.2 m."""
    ax, r_tyre, arch = (1.30, -1.24), 0.30, 0.347
    plan = soft([(2.2, 0.735), (1.7, 0.795), (1.2, 0.822), (0.5, 0.83), (-0.8, 0.83), (-1.3, 0.825), (-1.8, 0.80), (-2.2, 0.75)], 0.3)
    sec = soft([(0.1, -0.10), (0.2, -0.055), (0.3, -0.028), (0.45, -0.010), (0.6, 0.0), (0.75, -0.004), (0.86, -0.022), (0.94, -0.048), (1.05, -0.09)], 0.07)
    crease = lambda x: 0.80 + 0.02 * (0.9 - x) / 2.4
    plain = old_car_sides(ax, r_tyre, plan, sec, 0.010)
    side = lambda x, z: plain(x, z) + 0.006 * crest(z - crease(x), 0.03, 0.06) * ramp(1.9, 1.5, x)
    hood = soft([(2.3, 0.70), (1.9, 0.765), (1.5, 0.845), (1.15, 0.90), (0.85, 0.93), (0.2, 0.935), (-1.0, 0.955), (-1.5, 0.975), (-2.0, 0.978), (-2.2, 0.975)], 0.18)
    deck = lambda x, y: hood(x) - 0.05 * (y / 0.75) ** 2 + 0.008 * crest(np.abs(y) - 0.40 + 0.08 * (1.8 - x), 0.05, 0.08) * ramp(2.0, 1.6, x) * (x > 0)
    nose = (soft([(0.1, 1.99), (0.25, 2.055), (0.4, 2.09), (0.515, 2.095), (0.545, 2.065), (0.65, 2.045), (0.75, 1.995), (0.85, 1.88), (1.0, 1.65)], 0.03), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.02), (0.5, 0.07), (0.65, 0.15), (0.8, 0.27)], 0.15))
    tail = (soft([(0.1, -1.98), (0.3, -2.065), (0.45, -2.095), (0.575, -2.098), (0.605, -2.06), (0.75, -2.055), (0.92, -2.075), (1.0, -2.085), (1.2, -2.05)], 0.03), soft([(-0.3, 0.0), (0.0, 0.0), (0.4, 0.02), (0.6, 0.06), (0.8, 0.14)], 0.15))
    low = Slab(side, deck, nose, tail, (0.16, 0.13, lambda x: np.where(x < -1.2, 0.045, 0.07)))
    belt = soft([(1.3, 0.60), (1.0, 0.685), (0.6, 0.73), (0.0, 0.75), (-0.8, 0.745), (-1.3, 0.71), (-1.8, 0.64)], 0.25)
    flank = lambda x, z: belt(x) - 0.27 * (z - 0.93) - 0.2 * np.maximum(z - 0.93, 0) ** 2
    line = soft([(0.8, 1.35), (0.4, 1.405), (0.1, 1.435), (-0.3, 1.447), (-0.7, 1.438), (-1.1, 1.40), (-1.4, 1.34)], 0.25)
    roof = lambda x, y: line(x) - 0.05 * (y / 0.6) ** 2
    screen = (soft([(0.8, 1.22), (0.92, 1.02), (1.2, 0.60), (1.4, 0.30), (1.6, 0.02)], 0.12), soft([(-0.3, 0.0), (0.0, 0.0), (0.3, 0.03), (0.5, 0.085), (0.7, 0.18)], 0.12))
    back = (soft([(0.85, -1.70), (0.96, -1.56), (1.2, -1.23), (1.38, -0.98), (1.55, -0.75)], 0.10), lambda y: 0.13 * (y / 0.7) ** 2)
    cab = Slab(flank, roof, screen, back, (0.07, 0.07, 0.10))
    relief = lambda x, y, z: -0.02 * ramp(0.30, 0.27, y) * ramp(0.665, 0.68, z) * ramp(0.835, 0.82, z) * (x < -1.7)
    car = Car(Body(low, cab, 0.035, relief), Wrap(1.50, -1.50), ax, r_tyre, 0.18, 0.81, arch)
    w, S, R = car.wrap, car.wrap.side, car.wrap.rear

    bonnet = resample(rounded([(1.955, 0.0), (1.945, 0.25, 0.3), (1.89, 0.46, 0.12), (1.76, 0.63, 0.12), (1.4, 0.70, 0.4), (0.99, 0.70)], 0.06, False), 0.06, False)
    glass = pillar_line(car, flank, screen, 0.955, 1.355, 0.042)
    ditch_x = np.linspace(0.33, -0.98, 20)
    ditch = np.stack([ditch_x, flank(ditch_x, line(ditch_x)) - 0.058], 1)
    rear_edge = pillar_line(car, flank, (back[0], lambda y: -back[1](y)), 1.36, 0.985, 0.055)
    boot = rounded([(-1.60, 0.665), (-1.75, 0.665), (-1.99, 0.645, 0.08), (-2.045, 0.592)], 0.06, False)
    rim = lambda y, d: arr([(R(v), hood(-2.05) - 0.05 * (v / 0.75) ** 2 - d) for v in y])
    outer = np.concatenate([car.to_wrap(TOP, bonnet), w.flat(car.body.lift(FRONT, glass)[0]), car.to_wrap(TOP, ditch), w.flat(car.body.lift(REAR, rear_edge)[0]), car.to_wrap(TOP, boot), rim(np.linspace(0.58, 0, 9), 0.012), lower_edge(car, 0.175, 0.185, 0.235)])

    opening = rounded(car.x([(0.79, 0.95, 0.02), (0.275, 1.322, 0.10), (-0.25, 1.344, 0.5), (-0.80, 1.315, 0.3), (-1.10, 1.235, 0.1), (-1.36, 0.985, 0.03), (-0.6, 0.962, 0.6)]), 0.07)
    front_pane = rounded(car.x([(0.725, 0.965, 0.02), (0.27, 1.303, 0.07), (-0.165, 1.323, 0.02), (-0.195, 0.967, 0.015)]), 0.07)
    rear_pane = rounded(car.x([(-0.285, 0.972, 0.015), (-0.27, 1.324, 0.02), (-0.76, 1.30, 0.2), (-0.985, 1.24, 0.03), (-0.985, 0.985, 0.02)]), 0.07)
    quarter = rounded(car.x([(-1.03, 0.99, 0.015), (-1.03, 1.215, 0.03), (-1.09, 1.19, 0.03), (-1.285, 1.0, 0.025)]), 0.07)
    lamp = rounded([(0.47, 0.60, 0.02), (0.85, 0.598, 0.08), (1.12, 0.63, 0.04), (1.20, 0.735, 0.04), (0.95, 0.765, 0.15), (0.65, 0.755, 0.2), (0.48, 0.735, 0.03)], 0.05)
    smile = rounded([(0.0, 0.605), (0.36, 0.61, 0.03), (0.41, 0.725, 0.03), (0.0, 0.735)], 0.06)
    mouth = rounded([(0.0, 0.26), (0.46, 0.265, 0.03), (0.50, 0.375, 0.03), (0.0, 0.38)], 0.06)
    lights = rounded([(R(0.588), 0.70, 0.015), (R(0.82), 0.70, 0.04), (R(1.02), 0.73, 0.04), (R(1.05), 0.885, 0.04), (R(0.82), 0.905, 0.05), (R(0.59), 0.905, 0.015)], 0.05)
    door1 = rounded(car.x([(0.70, 0.235, 0.05), (0.77, 0.60, 0.4), (0.79, 0.90, 0.1), (0.835, 0.95, 0.03), (0.29, 1.347, 0.12), (-0.2, 1.368, 0.02), (-0.235, 0.92, 0.3), (-0.26, 0.6, 0.6), (-0.245, 0.235, 0.05)]), 0.07)
    door2 = rounded(car.x([(-0.21, 1.368, 0.0), (-0.79, 1.342, 0.3), (-1.035, 1.262, 0.03), (-1.04, 0.95, 0.2), (-0.97, 0.76, 0.2), (-0.88, 0.60, 0.15), (-0.82, 0.40, 0.2), (-0.81, 0.235, 0.05), (-0.24, 0.235, 0.0)]), 0.07, False)
    bumper1 = rounded([(0, 0.54), (0.6, 0.54, 0.3), (1.15, 0.545, 0.05), (S(ax[0] + arch * 0.78), 0.53)], 0.07, False)
    bumper2 = rounded([(S(ax[1] - arch * 0.75), 0.55), (R(1.05), 0.59, 0.1), (R(0), 0.592)], 0.07, False)
    gate = resample(arr([(R(0.585), 0.595), (R(0.588), 0.955)]), 0.08, False)
    slits = shut(car, (door1, True), (door2, False), (bumper1, False), (bumper2, False), (gate, False), (oval(S(-1.42), 0.80, 0.07, 0.068, 18, 3), True))
    level = lambda s0, s1, heights: [resample(arr([(s0, z), (s1, z)]), 0.12, False) for z in heights]
    lines = flow(car, lambda x: hood(x) - 0.05, (-0.12, -0.08, -0.045, -0.01, 0.025), 1.45, -1.55) + flow(car, crease, (-0.05, -0.006, 0.006, 0.03), 1.45, -1.55)
    lines += well_edges(car, 0.27, 0.68, 0.82, 0.03, 0.015) + level(R(0), R(0.95), (0.53, 0.57, 0.615, 0.65)) + level(0, 0.9, (0.49, 0.52, 0.565)) + level(0, S(1.0), (0.235,))
    shell = panel(car.on, outer, [opening, lamp, smile, mouth, lights], slits, lines)
    boot_end = lambda p: (p[:, 0] < -2.0) & (p[:, 2] > 0.91) & (np.abs(p[:, 1]) < 0.583)
    finish_shell(car, shell, [[(-0.1, 0.1), (S(1.0), 0.1), (S(1.0), 0.235), (-0.1, 0.235)]], skip=boot_end)

    lid(car, TOP, np.concatenate([bonnet, rounded([(0.99, 0.70), (0.94, 0.65, 0.05), (0.995, 0.35, 0.3), (1.02, 0.0)], 0.07, False)[1:]]), bonnet)
    ledge = rounded([(-1.60, 0.0), (-1.585, 0.3, 0.3), (-1.55, 0.58, 0.05), (-1.60, 0.665, 0.02)], 0.07, False)
    end = car.body.lift(w, rim(np.linspace(0.586, 0, 9), 0.017))[0][:, :2]
    lid(car, TOP, np.concatenate([ledge, boot[1:-1], end]), boot, 0.004, 0.014, skip=boot_end)
    head = rounded([(0.345, 0.0), (0.32, 0.3, 0.3), (0.265, 0.49, 0.05)], 0.07, False)
    last = rounded([(-0.98, ditch[-1][1] - 0.012), (-1.03, 0.45, 0.05), (-1.04, 0.0)], 0.07, False)
    top_out = np.concatenate([head, ditch[ditch[:, 0] < 0.25] - (0, 0.012), last[1:]])
    lid(car, TOP, top_out, None, 0.003, 0.012, cell=0.25)
    car.add(*both([ribbon(car.over(TOP), ditch - (0, 0.006), 0.022, -0.006, col=BLACK)]))
    windscreen(car, glass, head, [(0.0, 0.925), (0.35, 0.935)])
    brow = car.body.lift(TOP, last[last[:, 1] < rear_edge[0][0] - 0.03] - (0.009, 0))[0][:, 1:]
    rg = np.concatenate([np.stack([rear_edge[:, 0] - 0.008, rear_edge[:, 1]], 1), [(0.40, 0.992), (0.0, 1.0)], brow[::-1]])
    framed_glass(car, REAR, resample(rg, 0.08), 0.045, -0.003)
    gutter = rounded([(-1.5, 0.0), (-1.48, 0.4), (-1.42, 0.62), (-1.62, 0.62), (-1.62, 0.0)], 0.1)
    cowl = rounded([(1.05, 0.0), (1.02, 0.36, 0.2), (0.975, 0.69), (0.80, 0.69), (0.88, 0.5, 0.2), (0.97, 0.0)], 0.08)
    car.add(*both([ribbon(car.over(REAR), rear_edge - (0.004, 0), 0.02, -0.005, col=BLACK)]))
    car.add(*both([panel(car.sunk(-0.02, TOP), o, mat="CarTrim", col=c, cell=0.25) for o, c in ((gutter, BLACK), (cowl, PLASTIC))]))
    side_windows(car, opening, [front_pane, rear_pane, quarter])
    moulding(car, car.x([(0.68, 0.46), (-0.22, 0.465)]), 0.05, 0.007)
    moulding(car, car.x([(-0.28, 0.465), (-0.80, 0.47)]), 0.05, 0.007)

    classic_lamp(car, lamp, 0.055, (0.76, 0.675))
    band = lambda s0, s1, z0, z1: arr([(R(s0), z0), (R(s1), z0), (R(s1), z1), (R(s0), z1)])
    tail_lamp(car, lights, [(band(0.5, 1.2, 0.80, 0.85), (0.5, 0.46, 0.45)), (band(0.80, 1.2, 0.85, 1.0), (0.5, 0.10, 0.012))])
    grille(car, smile, 0.03, [resample(arr([(0, z), (0.37 + (z - 0.61) * 0.35, z)]), 0.09, False) for z in (0.64, 0.67, 0.70)], bar_col=(0.35, 0.35, 0.36), bar=0.008)
    grille(car, mouth, 0.03, [resample(arr([(0, z), (0.47, z)]), 0.09, False) for z in (0.30, 0.34)])
    car.add(plate((2.094, 0, 0.45), 2), plate((-2.043, 0, 0.75), 0, True))
    car.add(mirror(car, 0.69, 1.0, 0.884), handle(car, 0.0, 0.835), handle(car, -0.80, 0.845))
    for x in ax:
        car.add(wheel_well(car, x))
    wheels(car, cover(0.192, 0.18, 10), 0.192, 0)
    cockpit(car, 0.70, 0.89, 0.66, 0.30, [(0.0, 0.36)], (-0.78, 1.2, 0.48))
    car.add(tub(car, -1.45, 1.0, 0.70, 0.28, 0.93))
    car.add(aerial(car, -0.75))
    under(car, 3.8, 0.65)
    exhaust(car, -2.02, 0.44, 0.205)
    return car


# ---------------------------------------------------------------- two wheels, and four small ones


def net(points, ku=3, kv=3):
    """A smooth surface through a net of control points (rows x cols x 3)."""
    rows = np.stack([bend(r, kv) for r in arr(points)])
    return np.stack([bend(rows[:, j], ku) for j in range(rows.shape[1])], 1)


def sheet(mat, points, towards, ku=3, kv=3, col=(1, 1, 1), thick=0.006):
    """A moulded shell through a net of points, its good side facing `towards`, with an edge and a black back."""
    p = skin(mat, net(points, ku, kv), col, closed=False)[0]
    if (p.no * arr(towards)).sum() < 0:
        p.no = -p.no
    p.tri = facing(p.co, p.no, p.tri)
    back = Part("CarTrim", p.co - p.no * thick, -p.no, p.tri[:, ::-1], BLACK, p.uv)
    return [hem(p, thick, 0.0015), p, back]


def small_wheel(x, y, r, w, rim, spokes=5, sides=(1,), disc=True):
    """An upright wheel for a scooter or a quad: tyre and spokes seen from the given sides."""
    top = w / 2 - 0.012
    rise = lambda p, a: np.interp(p, [0, 0.03, rim], [top + 0.004, top, top - 0.004]) + 0.004 * np.cos(a * spokes)
    half = math.pi / spokes
    window = rounded([((rim - 0.012) * math.cos(half - 0.42), (rim - 0.012) * math.sin(half - 0.42), 0.01), (rim - 0.008, 0, 0)][:1] + [((rim - 0.012) * math.cos(half), (rim - 0.012) * math.sin(half)), ((rim - 0.012) * math.cos(half + 0.42), (rim - 0.012) * math.sin(half + 0.42), 0.01), (0.045 * math.cos(half), 0.045 * math.sin(half), 0.008)], 0.08, arc=60)
    face = panel(Dish(rise), oval(0, 0, rim, rim, 24), [spun(window, k, spokes) for k in range(spokes)], cell=0.08, least=0.03, tol=20, mat="CarRim", col=(0.45, 0.45, 0.46))
    parts = [face, hem(face, 0.03, 0.002, skip=lambda m: np.hypot(m[:, 0], m[:, 1]) > rim - 0.005)]
    if disc:
        parts.append(lathe("CarRim", [(0.05, top + 0.012), (0.095, top + 0.012), (0.095, top + 0.008)][::-1], 18, (0.6, 0.6, 0.6)))
    out = [stand(tyre(r + 0.003, w, rim, 26).moved(turn("x", 90), (x, y, r)), r)]
    out.append(lathe("CarRim", [(rim - 0.004, w / 2 - 0.014), (rim - 0.02, 0), (rim - 0.004, -w / 2 + 0.014)], 20, (0.3, 0.3, 0.3)).moved(turn("x", 90), (x, y, r)))
    return out + [p.moved(turn("x", -90 * s) @ turn("z", 25), (x, y, r)) for s in sides for p in parts]


def stalk_mirror(x, y, z, side, stem):
    """A round-cornered mirror on a stalk from the handlebar."""
    shell = pillow("CarTrim", (0.03, 0.11, 0.075), 0.014, PLASTIC, 2).moved(turn("z", -8 * side), (x, y, z))
    glass = pillow("CarTrim", (0.004, 0.095, 0.06), 0.0018, (0.3, 0.33, 0.36), 1).moved(turn("z", -8 * side), (x - 0.0155, y, z))
    return [shell, glass, *tube("CarTrim", bend([stem, (stem[0], stem[1] + 0.02 * side, stem[2] + 0.05), (x + 0.005, y, z - 0.03)], 3), 0.005, 6, BLACK)]


def scooter():
    """A 125 cc step-through scooter with a top box, standing on its centre stand."""
    car = Car(None, None, (0.655, -0.645), 0.232, 0.11, 0.055, 0.25)
    paint, dark = (1, 1, 1), PLASTIC
    apron = [[(x, y, z) for x, y in ((a, 0.0), (a - 0.012, w * 0.45), (a - 0.05, w * 0.85), (a - 0.11, w), (a - 0.155, w * 0.97))] for z, a, w in ((0.93, 0.455, 0.085), (0.86, 0.50, 0.125), (0.74, 0.555, 0.19), (0.60, 0.575, 0.215), (0.46, 0.55, 0.205), (0.34, 0.495, 0.175), (0.27, 0.42, 0.15))]
    car.add(*both(sheet("CarPaint", apron, (1, 0.4, 0))))
    knee = [[(x, y, z) for x, y in ((b - 0.03, 0.0), (b - 0.022, w * 0.5), (b, w * 0.93))] for z, b, w in ((0.92, 0.315, 0.085), (0.80, 0.375, 0.155), (0.62, 0.41, 0.21), (0.44, 0.385, 0.20), (0.33, 0.33, 0.175))]
    car.add(*both(sheet("CarTrim", knee, (-1, 0.2, 0), col=dark)))
    badge = [[(x + 0.012, y, z) for x, y in ((a, 0.0), (a - 0.010, 0.05))] for z, a in ((0.80, 0.533), (0.70, 0.565), (0.60, 0.577))]
    car.add(*both(sheet("CarTrim", badge, (1, 0, 0), 2, 2, dark)))
    # floor, tail body, side covers, seat
    car.add(pillow("CarTrim", (0.52, 0.33, 0.045), 0.015, dark, 1).moved(by=(0.15, 0, 0.30)))
    car.add(*both([beam("CarPaint", [(0.42, 0.165, 0.27), (0.1, 0.172, 0.262), (-0.12, 0.165, 0.28)], 0.03, 0.085, 0.012, paint)[0]]))
    flank = [[(x, y, z) for z, y in rows] for x, rows in (
        (-0.02, ((0.70, 0.085), (0.62, 0.115), (0.48, 0.125), (0.33, 0.12))), (-0.14, ((0.745, 0.115), (0.66, 0.155), (0.50, 0.165), (0.34, 0.15))),
        (-0.34, ((0.765, 0.13), (0.68, 0.18), (0.55, 0.185), (0.42, 0.165))), (-0.56, ((0.775, 0.12), (0.71, 0.165), (0.62, 0.165), (0.53, 0.14))), (-0.80, ((0.785, 0.07), (0.75, 0.095), (0.70, 0.095), (0.655, 0.075))))]
    car.add(*both(sheet("CarPaint", flank, (0, 1, 0))))
    front = [[(-0.02 + 0.012 * (1 - abs(k)), y * k, z) for k in (-1, 0, 1)] for z, y in ((0.70, 0.085), (0.62, 0.115), (0.48, 0.125), (0.33, 0.12))]
    car.add(*sheet("CarPaint", front, (1, 0, 0), 2, 3))
    tail = [[(-0.80 - 0.018 * (1 - abs(k)), y * k, z) for k in (-1, 0, 1)] for z, y in ((0.785, 0.07), (0.75, 0.095), (0.70, 0.095), (0.655, 0.075))]
    car.add(*sheet("CarTrim", tail, (-1, 0, 0), 2, 3, dark))
    def saddle(p):
        q = p.copy()
        u = (p[:, 0] + 0.36) / 0.72
        q[:, 1] *= 0.62 + 0.42 * ramp(0.95, 0.45, u) - 0.12 * ramp(0.3, 0.0, u)
        q[:, 2] = p[:, 2] * (1 - 0.25 * ramp(0.6, 1.0, u)) + 0.045 * ramp(0.46, 0.34, u) - 0.012 * ramp(0.7, 1.0, u)
        return q
    long = np.linspace(-0.36, 0.36, 13)
    sec = oval(0, 0, 0.145, 0.048, 14, 2.8)
    rings = [np.column_stack([np.full(14, x), sec]) * (1, k, k) for x, k in zip(long, np.clip(1.6 - 1.6 * np.abs(long / 0.37) ** 6, 0.35, 1))]
    seat_part = reshaped(skin("CarTrim", rings, (0.016, 0.016, 0.017))[0], saddle)
    car.add(seat_part.moved(by=(-0.375, 0, 0.80)))
    # steering: headset, lamp, bars, levers, mirrors, fork, mudguard
    head = skin("CarPaint", [np.column_stack([np.full(16, x), oval(0, z, w, h, 16, 2.4)]) for x, z, w, h in ((0.475, 0.985, 0.045, 0.03), (0.46, 0.985, 0.08, 0.05), (0.42, 0.985, 0.105, 0.062), (0.36, 0.985, 0.115, 0.058), (0.30, 0.99, 0.095, 0.045), (0.275, 0.99, 0.06, 0.028))], paint)
    car.add(head)
    car.add([p.moved(turn("y", 82), (0.472, 0, 0.985)) for p in (lathe("CarRim", [(0.052, 0.002), (0.035, -0.012), (0, -0.018)], 14, CHROME, 50), lathe("CarGlass", [(0.053, 0.002), (0.03, 0.012), (0, 0.015)], 14, (0, 1, 1), 60), lathe("CarTrim", [(0.06, -0.02), (0.06, 0.003), (0.052, 0.003)], 16, BLACK))])
    car.add(pillow("CarTrim", (0.07, 0.13, 0.012), 0.005, (0.03, 0.035, 0.035), 1).moved(turn("y", -35), (0.31, 0, 1.032)))
    for s in (1, -1):
        car.add(*tube("CarTrim", bend([(0.36, 0.09 * s, 0.99), (0.345, 0.17 * s, 1.0), (0.315, 0.24 * s, 1.0)], 3), 0.012, 7, dark))
        car.add(*tube("CarTrim", [(0.32, 0.225 * s, 1.0), (0.275, 0.342 * s, 0.998)], 0.017, 8, BLACK))
        car.add(*tube("CarRim", bend([(0.345, 0.20 * s, 1.0), (0.385, 0.235 * s, 0.998), (0.335, 0.335 * s, 0.992)], 3), 0.005, 5, (0.5, 0.5, 0.5)))
        car.add(stalk_mirror(0.30, 0.265 * s, 1.108, s, (0.335, 0.19 * s, 1.01)))
        car.add(*tube("CarRim", [(0.655, 0.085 * s, 0.225), (0.575, 0.085 * s, 0.50)], 0.017, 8, (0.35, 0.35, 0.36)))
        car.add(pillow("CarLamp", (0.075, 0.035, 0.03), 0.013, (0.62, 0.2, 0.01), 1).moved(turn("z", 25 * s), (0.485, 0.135 * s, 0.80)))
        car.add(pillow("CarLamp", (0.06, 0.03, 0.028), 0.012, (0.62, 0.2, 0.01), 1).moved(turn("z", -25 * s), (-0.775, 0.092 * s, 0.735)))
    guard = [[(0.655 + 0.262 * math.cos(math.radians(a)), y, 0.232 + (0.262 - 7 * y * y) * math.sin(math.radians(a))) for y in (-0.078, -0.055, 0.0, 0.055, 0.078)] for a in (-2, 25, 55, 85, 115, 145)]
    car.add(*sheet("CarPaint", guard, (0.3, 0, 1), 2, 2))
    # engine, belt case, exhaust, shocks, stand, tail lamp, plate, rack and box
    car.add(pillow("CarTrim", (0.52, 0.09, 0.15), 0.04, (0.06, 0.06, 0.062), 2).moved(turn("y", -4), (-0.46, 0.115, 0.265)))
    car.add(pillow("CarTrim", (0.30, 0.2, 0.2), 0.05, (0.05, 0.05, 0.05), 1).moved(by=(-0.27, 0, 0.31)))
    pipe = skin("CarTrim", [np.column_stack([np.full(12, x), oval(-0.145, z, k * 0.048, k * 0.058, 12)]) for x, z, k in ((-0.36, 0.27, 0.5), (-0.42, 0.275, 0.95), (-0.55, 0.29, 1.0), (-0.76, 0.32, 1.0), (-0.80, 0.325, 0.8))], (0.035, 0.035, 0.036))
    car.add(pipe, pillow("CarRim", (0.22, 0.012, 0.075), 0.005, (0.5, 0.5, 0.5), 1).moved(turn("y", 7), (-0.60, -0.198, 0.30)))
    for s in (1, -1):
        car.add(*tube("CarTrim", [(-0.645, 0.10 * s, 0.27), (-0.56, 0.115 * s, 0.56)], 0.022, 8, (0.03, 0.03, 0.03)))
        car.add(*tube("CarTrim", [(-0.22, 0.09 * s, 0.24), (-0.30, 0.16 * s, 0.008)], 0.011, 6, BLACK))
    car.add(*tube("CarTrim", [(-0.30, -0.16, 0.012), (-0.30, 0.16, 0.012)], 0.011, 6, BLACK))
    car.add(pillow("CarLamp", (0.04, 0.13, 0.055), 0.017, RED, 2).moved(turn("y", -12), (-0.815, 0, 0.735)))
    car.add(sheet("CarTrim", [[(-0.80, y, 0.66), (-0.86, y, 0.52), (-0.895, y, 0.40)] for y in (-0.075, 0.075)], (-1, 0, 0.5), 1, 2, dark))
    car.add(pillow("CarTrim", (0.004, 0.18, 0.15), 0.0015, (0.62, 0.62, 0.60), 1).moved(turn("y", -20), (-0.878, 0, 0.50)))
    car.add(*[pillow("CarTrim", (0.003, w, 0.035), 0.001, (0.02, 0.02, 0.02), 1).moved(turn("y", -20), (-0.8805 - (0.5 - z) * 0.36, y, z)) for w, y, z in ((0.03, 0.05, 0.535), (0.03, 0.01, 0.535), (0.03, -0.03, 0.535), (0.03, 0.055, 0.475), (0.03, 0.015, 0.475), (0.03, -0.025, 0.475), (0.012, -0.055, 0.475))])
    car.add(*both(tube("CarTrim", bend([(-0.55, 0.12, 0.79), (-0.72, 0.115, 0.845), (-0.86, 0.08, 0.86)], 3), 0.009, 6, BLACK)))
    car.add(pillow("CarTrim", (0.33, 0.38, 0.17), 0.05, dark, 2, lambda p: p * np.column_stack([1 + 0.25 * p[:, 2], 1 + 0.35 * p[:, 2], 1 + 0 * p[:, 0]])).moved(by=(-0.742, 0, 0.945)))
    car.add(pillow("CarTrim", (0.35, 0.40, 0.11), 0.05, (0.02, 0.02, 0.021), 2).moved(by=(-0.742, 0, 1.065)))
    car.add(pillow("CarLamp", (0.02, 0.2, 0.03), 0.008, RED, 1).moved(by=(-0.905, 0, 1.0)))
    for x, sides in ((0.655, (1, -1)), (-0.645, (-1, 1))):
        car.add(small_wheel(x, 0, 0.232, 0.11, 0.148, 5, sides, x > 0))
    for p in car.parts:
        p.co[:, 0] -= 0.0
    return car


def quad():
    """A rental quad bike: open wheels, moulded mudguards, racks front and rear."""
    r = 0.265
    car = Car(None, None, (0.62, -0.60), r, 0.19, 0.545, 0.3)
    dark = PLASTIC
    fore = [[(x, y, z) for y, z in row] for x, row in (
        (0.90, ((0.13, 0.60), (0.24, 0.585), (0.38, 0.555), (0.47, 0.52), (0.49, 0.49))), (0.80, ((0.14, 0.70), (0.25, 0.685), (0.42, 0.655), (0.52, 0.62), (0.535, 0.585))),
        (0.62, ((0.15, 0.765), (0.25, 0.735), (0.43, 0.70), (0.53, 0.665), (0.545, 0.63))), (0.44, ((0.15, 0.79), (0.25, 0.73), (0.42, 0.665), (0.52, 0.62), (0.535, 0.59))), (0.31, ((0.14, 0.79), (0.22, 0.68), (0.36, 0.56), (0.45, 0.48), (0.46, 0.45))))]
    aft = [[(x, y, z) for y, z in row] for x, row in (
        (-0.26, ((0.13, 0.70), (0.22, 0.62), (0.36, 0.52), (0.46, 0.46), (0.47, 0.43))), (-0.40, ((0.14, 0.75), (0.24, 0.71), (0.42, 0.655), (0.52, 0.62), (0.535, 0.585))),
        (-0.60, ((0.14, 0.765), (0.25, 0.745), (0.43, 0.71), (0.53, 0.675), (0.545, 0.64))), (-0.80, ((0.13, 0.745), (0.25, 0.73), (0.42, 0.695), (0.515, 0.655), (0.53, 0.62))), (-0.90, ((0.12, 0.69), (0.24, 0.675), (0.39, 0.64), (0.475, 0.60), (0.49, 0.57))))]
    hood = [[(x, y, z) for y, z in ((-w, h - 0.05), (-w * 0.6, h - 0.008), (0, h), (w * 0.6, h - 0.008), (w, h - 0.05))] for x, w, h in ((0.925, 0.14, 0.62), (0.80, 0.15, 0.735), (0.62, 0.155, 0.805), (0.44, 0.155, 0.85), (0.28, 0.15, 0.865), (0.16, 0.13, 0.82), (0.10, 0.11, 0.74))]
    for g in (fore, aft):
        car.add(*both(sheet("CarPaint", g, (0, 0.3, 1), 3, 2)))
    car.add(sheet("CarPaint", hood, (0, 0, 1), 3, 3))
    face = [[(x, y, z) for x, y in ((a - 0.02, -w), (a, 0), (a - 0.02, w))] for z, a, w in ((0.60, 0.925, 0.14), (0.52, 0.915, 0.19), (0.42, 0.87, 0.15))]
    car.add(sheet("CarTrim", face, (1, 0, 0), 2, 3, dark))
    long = np.linspace(-0.36, 0.36, 13)
    sec = oval(0, 0, 0.15, 0.052, 14, 2.8)
    rings = [np.column_stack([np.full(14, x), sec]) * (1, k, k) for x, k in zip(long, np.clip(1.6 - 1.6 * np.abs(long / 0.37) ** 6, 0.35, 1))]
    car.add(reshaped(skin("CarTrim", rings, (0.016, 0.016, 0.017))[0], lambda p: np.column_stack([p[:, 0], p[:, 1] * (1 - 0.35 * ramp(0.0, 0.36, p[:, 0])), p[:, 2] + 0.25 * p[:, 0] ** 2])).moved(by=(-0.27, 0, 0.785)))
    car.add(pillow("CarTrim", (0.95, 0.22, 0.30), 0.05, (0.02, 0.02, 0.02), 1).moved(by=(0.02, 0, 0.53)), pillow("CarRim", (0.28, 0.26, 0.24), 0.05, (0.16, 0.16, 0.165), 1).moved(by=(0.05, 0, 0.42)))
    car.add(*both([pillow("CarTrim", (0.46, 0.24, 0.035), 0.012, dark, 1).moved(by=(0.02, 0.34, 0.30))]))
    # lamps, bull bar, racks, bars, axles
    for s in (1, -1):
        m, at = turn("z", 12 * s) @ turn("y", 84), (0.895, 0.115 * s, 0.655)
        car.add([p.moved(m, at) for p in (lathe("CarRim", [(0.05, 0.002), (0.03, -0.014), (0, -0.02)], 14, CHROME, 50), lathe("CarGlass", [(0.051, 0.002), (0.03, 0.014), (0, 0.018)], 14, (0, 1, 1), 60), lathe("CarTrim", [(0.055, -0.08), (0.06, 0.004), (0.05, 0.004)], 16, BLACK))])
        car.add(*tube("CarTrim", bend([(0.86, 0.17 * s, 0.36), (0.935, 0.17 * s, 0.45), (0.93, 0.13 * s, 0.60), (0.90, 0.12 * s, 0.66)], 3), 0.013, 7, BLACK))
        car.add(*tube("CarRim", [(0.40, 0.07 * s, 0.84), (0.33, 0.14 * s, 0.985), (0.29, 0.28 * s, 1.0)], 0.012, 7, (0.25, 0.25, 0.25)))
        car.add(*tube("CarTrim", [(0.295, 0.265 * s, 1.0), (0.255, 0.385 * s, 0.99)], 0.018, 8, BLACK))
        car.add(*tube("CarTrim", bend([(0.32, 0.23 * s, 1.0), (0.36, 0.27 * s, 0.998), (0.315, 0.37 * s, 0.99)], 3), 0.005, 5, BLACK))
        car.add(stalk_mirror(0.29, 0.33 * s, 1.108, s, (0.31, 0.21 * s, 1.0)))
        car.add(*tube("CarTrim", [(0.62, 0.0, 0.33), (0.62, 0.46 * s, r)], 0.02, 6, BLACK), *tube("CarTrim", [(-0.60, 0.0, r), (-0.60, 0.46 * s, r)], 0.028, 6, BLACK))
        car.add(*tube("CarTrim", [(0.60, 0.32 * s, 0.29), (0.52, 0.17 * s, 0.66)], 0.026, 8, (0.35, 0.02, 0.02)), *tube("CarTrim", [(-0.58, 0.30 * s, 0.29), (-0.46, 0.13 * s, 0.66)], 0.026, 8, (0.35, 0.02, 0.02)))
        car.add(pillow("CarLamp", (0.04, 0.10, 0.06), 0.015, RED, 1).moved(by=(-0.915, 0.30 * s, 0.63)))
    car.add(*tube("CarTrim", [(0.935, -0.17, 0.45), (0.935, 0.17, 0.45)], 0.013, 7, BLACK))
    for x0, x1, z, wide in ((0.50, 0.88, 0.845, 0.36), (-0.50, -0.90, 0.835, 0.38)):
        ring = rounded([(x0, -wide, 0.06), (x1, -wide, 0.06), (x1, wide, 0.06), (x0, wide, 0.06)], 0.5, arc=45)
        ring = np.concatenate([ring, ring[:1]])
        car.add(*tube("CarTrim", np.column_stack([ring, np.full(len(ring), z)]), 0.010, 6, BLACK, (False, False)))
        for y in np.linspace(-wide, wide, 6)[1:-1]:
            car.add(*tube("CarTrim", [(x0, y, z), (x1, y, z)], 0.007, 5, BLACK))
        car.add(*both([tube("CarTrim", [((x0 + x1) / 2 + k, 0.22, z), ((x0 + x1) / 2 + k, 0.22, z - 0.12)], 0.009, 5, BLACK)[0] for k in (-0.1, 0.1)]))
    car.add(pillow("CarTrim", (0.004, 0.20, 0.15), 0.0015, (0.62, 0.62, 0.60), 1).moved(turn("y", -8), (-0.922, 0, 0.56)), pillow("CarTrim", (0.03, 0.22, 0.18), 0.01, dark, 1).moved(turn("y", -8), (-0.905, 0, 0.565)))
    pipe = skin("CarTrim", [np.column_stack([np.full(12, x), oval(-0.21, 0.50, k * 0.05, k * 0.05, 12)]) for x, k in ((-0.42, 0.5), (-0.46, 1.0), (-0.80, 1.0), (-0.84, 0.7))], (0.04, 0.04, 0.041))
    car.add(pipe)
    for x in car.axles:
        for s in (1, -1):
            car.add(knobbly(x, s * 0.435, r, 0.20, 0.13, s))
    for p in car.parts:
        p.co[:, 0] -= 0.009
    return car


def knobbly(x, y, r, w, rim, side):
    """A fat off-road tyre with tread blocks on a small steel rim."""
    h = w / 2
    rubber = lathe("CarTyre", [(rim, h - 0.03), (rim + 0.02, h - 0.012), (rim + 0.06, h), (r - 0.04, h - 0.004), (r - 0.018, h - 0.02), (r - 0.012, h - 0.045), (r - 0.010, 0.0), (r - 0.012, -h + 0.045), (r - 0.018, -h + 0.02), (r - 0.06, -h), (rim, -h + 0.03)][::-1], 26, (1, 1, 1))
    top5 = [(0, 1), (1, 2), (2, 3), (3, 0)]
    lo, hi = arr(((-1, -1), (1, -1), (1, 1), (-1, 1))) * (0.027, 0.025), arr(((-1, -1), (1, -1), (1, 1), (-1, 1))) * (0.023, 0.020)
    base, tip = np.column_stack([np.full(4, -0.008), lo]), np.column_stack([np.full(4, 0.010), hi])
    co = np.concatenate([base, tip])
    block = flat_shaded(Part("CarTyre", co, unit(co - (-0.03, 0, 0)), [t for a, b in top5 for t in ((a, b, b + 4), (a, b + 4, a + 4))] + [(4, 5, 6), (4, 6, 7)], (1, 1, 1)))
    block.tri = facing(block.co, unit(block.co + (0.05, 0, 0)), block.tri)
    blocks = []
    for k in range(18):
        for j, (z, lean) in enumerate(((0.062, 24), (0.0, 0), (-0.062, -24))):
            a = 2 * math.pi * (k + 0.5 * (j == 1)) / 18
            b = block
            blocks.append(b.moved(turn("z", math.degrees(a)) @ turn("y", -lean), ((r - 0.012 - abs(z) * 0.08) * math.cos(a), (r - 0.012 - abs(z) * 0.08) * math.sin(a), z)))
    top = h - 0.05
    disc = lathe("CarRim", [(0, top + 0.02), (0.03, top + 0.018), (0.04, top), (0.09, top - 0.012), (rim - 0.012, top + 0.02), (rim + 0.004, h - 0.022), (rim + 0.008, h - 0.03)], 20, (0.12, 0.12, 0.12), 40)
    lay = turn("x", -90 * side)
    return [stand(p.moved(lay, (x, y, r)), r) for p in [rubber, *blocks]] + [disc.moved(lay, (x, y, r))]


MODELS = {"hatch_a": ("car", hatch_a), "hatch_b": ("car", hatch_b), "saloon": ("car", saloon), "suv": ("car", suv), "pickup": ("car", pickup), "van": ("van", van), "scooter": ("scooter", scooter), "quad": ("quad", quad)}


def triangles(parts):
    return sum(len(p.tri) for p in parts)


def build(name, out):
    kind, make = MODELS[name]
    car = make()
    co = np.concatenate([p.co for p in car.parts])
    lo, hi = co.min(0), co.max(0)
    size = arr(BOX[kind])
    print(f"{name}: {triangles(car.parts)} triangles, {tuple(round(float(v), 3) for v in hi - lo)} m, from {np.round(lo, 3)} to {np.round(hi, 3)}", flush=True)
    by = {}
    for p in car.parts:
        by[p.mat] = by.get(p.mat, 0) + len(p.tri)
    print("   ", by, flush=True)
    if (np.abs(np.stack([lo, hi]))[:, :2] > size[:2] / 2 + 1e-3).any() or hi[2] > size[2] + 1e-3 or abs(lo[2]) > 1e-3:
        raise SystemExit(f"{name} leaves its box {tuple(size)}")
    save(to_object(name, car.parts), Path(out) / f"{name}.glb")


def main():
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    out = Path(args.pop(args.index("--out") + 1)) if "--out" in args else OUT
    names = [a for a in args if a != "--out"] or list(MODELS)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in names:
        build(name, out)


if __name__ == "__main__":
    main()
