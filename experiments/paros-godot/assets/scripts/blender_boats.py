"""Moored boats for Parikia, modelled by script and written to godot/models/boats/<name>.glb: two
varkes (small wooden fishing boats), a caique (trechantiri), a RIB, a sailing yacht, a motor cruiser.

    blender -b -P assets/scripts/blender_boats.py -- [--out DIR] [name ...]

Frame: metres, z up, bow along +x. The origin is amidships ON THE WATERLINE: put an afloat boat at sea
level; a boat hauled out stands with its origin CRADLE + draft x scale above the ground. Each model has
its kind's reference length (BoatKind::hull in crates/core/src/world.rs, HULL here), so its scale is
the boat's `length` / that. The hull's outline at the rail follows the core's seven-point outline, and
the deck lies where the rules stand the player: at HULL's deck height; `build` checks both.

The mesh kit (Part, skin, tube, lathe, ...) is shared with blender_vehicles.py, which sits next to it.

Vertex colours (COLOR_0, linear) are the colour itself; alpha says what a boat's own paint does to it
(boat_paint.gdshader): 1 leaves it, 0.5 multiplies it by the hull colour, 0 by the stripe colour.
UV0: metres, except on planked hulls: x = metres along, y = plank number (a seam at every whole number);
unplanked paint has y > 90.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blender_vehicles as kit
from blender_vehicles import Part, arr, beam, bend, both, bump, cap, facing, join, lathe, oval, pillow, ramp, reshaped, resample, rgba, rounded, sheet, skin, soft, tube, turn, unit

OUT = kit.ROOT / "godot" / "models" / "boats"
# length, beam, deck, draft, stern: BoatKind::hull
HULL = {"varka": (5.5, 2.0, 0.6, 0.4, 0.55), "caique": (9.0, 3.0, 0.85, 1.0, 0.3), "rib": (6.0, 2.4, 0.65, 0.35, 0.9), "yacht": (13.0, 4.0, 1.1, 2.0, 0.85), "cruiser": (11.0, 3.6, 1.3, 0.9, 0.9)}
COLOURS = {k: (0.5, 0.5, 0.5, 1) for k in ("BoatHull", "BoatWood", "BoatRope", "BoatMetal", "BoatGlass", "BoatCanvas")}

WHITE = (0.75, 0.75, 0.72)
OWN = (1.0, 1.0, 1.0, 0.5)  # the hull colour of this boat
STRIPE = (1.0, 1.0, 1.0, 0.0)  # its stripe colour
GEL = (0.74, 0.74, 0.71)
RED_LEAD = (0.20, 0.035, 0.022)
BLUE = (0.02, 0.10, 0.30)
OCHRE = (0.55, 0.30, 0.075)
DARK = (0.018, 0.018, 0.02)
STEEL = (0.72, 0.73, 0.74)
WOOD = (0.62, 0.44, 0.27)
OLD_WOOD = (0.50, 0.42, 0.33)
ROPE = (0.42, 0.36, 0.26)
BLUE_ROPE = (0.03, 0.12, 0.30)
NET = (0.62, 0.36, 0.05)
CORK = (0.60, 0.42, 0.10)


# ---------------------------------------------------------------- hulls


class Hull:
    """A hull as a function of (u, v): u from the stern (0) to the bow (1), v from the keel (0) to the
    rail (1). `plan` and `sheer`, `keel` are curves over u; `sections` are (u, curve over v) to blend;
    `rake` = (stern, bow) give how far the ends lean in, over v."""

    def __init__(self, kind, plan, sheer, keel, sections, rake):
        self.length, self.beam, self.deck, self.draft, self.stern = HULL[kind]
        self.plan, self.sheer, self.keel, self.sections, self.rake = plan, sheer, keel, sections, rake

    def half(self, u, v):
        us = arr([s for s, _ in self.sections])
        k = np.clip(np.searchsorted(us, u, side="right") - 1, 0, len(us) - 2)
        t = np.clip((u - us[k]) / (us[k + 1] - us[k]), 0, 1)
        t = t * t * (3 - 2 * t)
        every = np.stack([f(v) for _, f in self.sections])
        i = np.arange(len(u))
        return self.plan(u) * (every[k, i] * (1 - t) + every[k + 1, i] * t) * self.beam / 2

    def at(self, u, v):
        u, v = np.broadcast_arrays(arr(u), arr(v))
        a, b = -self.length / 2 + self.rake[0](v), self.length / 2 - self.rake[1](v)
        return np.stack([a + (b - a) * u, np.maximum(self.half(u.ravel(), v.ravel()).reshape(u.shape), 0.0), self.keel(u) + (self.sheer(u) - self.keel(u)) * v], -1)

    def normal(self, u, v, e=0.004):
        n = np.cross(self.at(np.clip(u + e, 0, 1), v) - self.at(np.clip(u - e, 0, 1), v), self.at(u, np.clip(v + e, 0, 1)) - self.at(u, np.clip(v - e, 0, 1)))
        n = unit(n)
        return np.where(n[..., 1:2] < 0, -n, n)

    def level(self, u, z):
        """v of a height z at u."""
        return np.clip((z - self.keel(u)) / (self.sheer(u) - self.keel(u)), 0, 1)

    def band(self, us, v0, v1, rows, colour, planks=0.0, mat="BoatHull", out=0.0):
        """The skin between two v (arrays over us), as one half."""
        t = np.linspace(0, 1, rows + 1)[:, None]
        v = v0 + (v1 - v0) * t
        u = np.broadcast_to(us, v.shape)
        co, no = self.at(u, v), self.normal(u, v)
        uv = np.stack([co[..., 0], v * planks if planks else 99.0 + v], -1)
        co, no = (co + no * out).reshape(-1, 3), no.reshape(-1, 3)
        return Part(mat, co, no, facing(co, no, kit.grid_tris(rows + 1, len(us), False)), colour, uv.reshape(-1, 2))

    def line(self, us, z, inset=0.0):
        """Points along the hull's side at height z(u), moved inwards by `inset`."""
        p = self.at(us, self.level(us, z(us)))
        p[:, 1] = np.maximum(p[:, 1] - inset, 0)
        return p


def ends(n, sharp=1.0):
    """n stations, closer together near the bow and stern."""
    t = np.linspace(0, 1, n)
    return t + 0.35 * sharp * (np.sin(2 * np.pi * t) / (-2 * np.pi))


def shell(h, us, zones, planks):
    """The outside of a hull from the keel up: zones are (top height over u, rows, colour)."""
    parts, low = [], 0 * us
    for top, rows, colour in zones:
        high = h.level(us, top(us)) if top else 0 * us + 1
        parts += both([h.band(us, low, high, rows, colour, planks)]) + stem(h, low[-1], high[-1], rows, colour)
        low = high
    return parts


def stem(h, low, high, rows, colour):
    """The rounded front edge that joins the two halves of the hull, between two v."""
    v = np.linspace(low, high, rows + 1)
    side, ahead = h.at(0 * v + 1, v), unit(h.normal(0 * v + 1, v) * (1, 0, 1) + (0.3, 0, 0))
    out = side[:, 1:2] * 0.8
    co = np.stack([side, side * (1, 0.55, 1) + ahead * out * 0.75, side * (1, 0, 1) + ahead * out, side * (1, -0.55, 1) + ahead * out * 0.75, side * (1, -1, 1)], 1)
    no = unit(np.stack([ahead * k + (0, w, 0) for k, w in ((0.3, 1), (0.8, 0.6), (1, 0), (0.8, -0.6), (0.3, -1))], 1)).reshape(-1, 3)
    co = co.reshape(-1, 3)
    return painted([Part("BoatHull", co, no, facing(co, no, kit.grid_tris(rows + 1, 5, False)), colour, np.zeros((len(co), 2)))])


def transom(h, colour, z_split=None, below=RED_LEAD, mat="BoatHull"):
    """The flat (or leaning) board that closes a square stern."""
    v = np.linspace(0, 1, 15)
    p = h.at(0 * v, v)
    ring = np.concatenate([p, p[::-1] * (1, -1, 1)])
    parts = []
    if z_split is not None:
        cut = np.array([[np.interp(z_split, p[:, 2], p[:, k]) for k in range(3)]])
        lo = np.concatenate([p[p[:, 2] < z_split], cut])
        hi = np.concatenate([cut, p[p[:, 2] >= z_split]])
        parts = [cap(mat, np.concatenate([q, q[::-1] * (1, -1, 1)]), arr((-1, 0, 0)), c) for q, c in ((lo, below), (hi, colour))]
    else:
        parts = [cap(mat, ring, arr((-1, 0, 0)), colour)]
    for q in parts:
        q.uv = q.co[:, [1, 2]] + (0, 99)
    return parts


def deck(h, us, z, mat="BoatWood", colour=OLD_WOOD, inset=0.03, camber=0.02):
    """A deck from side to side at height z(u); UV runs along the boat in metres."""
    p = h.line(us, z, inset)
    k = np.linspace(-1, 1, 5)
    co = np.stack([np.column_stack([p[:, 0], p[:, 1] * s, z(us) + camber * (1 - s * s) * np.minimum(1, p[:, 1] / 0.5)]) for s in k])
    part = skin(mat, co, colour, closed=False)[0]
    part.no = np.where(part.no[:, 2:] < 0, -part.no, part.no)
    part.tri = facing(part.co, part.no, part.tri)
    part.uv = part.co[:, :2].copy() if mat == "BoatWood" else part.co[:, :2] + (0, 200)
    return part


def bulwark(h, us, z_deck, colour, inset=0.05):
    """The inside of the sides, from the rail down to the deck."""
    top, low = h.line(us, h.sheer, inset), h.line(us, z_deck, inset)
    p = skin("BoatHull", [top, low], colour, closed=False)[0]
    p.no = np.where(p.no[:, 1:2] > 0, -p.no, p.no)
    p.tri = facing(p.co, p.no, p.tri)
    p.uv = p.uv * 0 + 99
    return both([p])


def rail(h, w=0.09, t=0.035, mat="BoatWood", colour=WOOD, inset=0.02, lift=0.0, z=None):
    """A capping along the rail (or along any height line), both sides."""
    line = h.line(ends(17), z or h.sheer, inset) + (0, 0, lift)
    return both(beam(mat, line, w, t, min(w, t) * 0.35, colour, arc=90))


# ---------------------------------------------------------------- fittings


def coil(x, y, z, r=0.16, turns=4, colour=ROPE, thick=0.011):
    """A rope coiled flat."""
    a = np.linspace(0, 2 * np.pi * turns, turns * 8)
    k = r * (0.35 + 0.65 * a / a[-1])
    path = np.stack([x + k * np.cos(a), y + k * np.sin(a), z + thick * (1 + 0.5 * np.sin(a * 0.7))], 1)
    return tube("BoatRope", path, thick, 4, colour)


def line_to(a, b, sag=0.1, r=0.009, colour=ROPE, n=9):
    """A hanging rope from a to b."""
    a, b = arr(a), arr(b)
    t = np.linspace(0, 1, n)[:, None]
    return tube("BoatRope", a + (b - a) * t - (0, 0, 1) * (4 * sag * t * (1 - t)), r, 5, colour)


def cleat(x, y, z, along=0.0, size=0.14):
    """A two-horned cleat."""
    bar = tube("BoatMetal", [(-size / 2, 0, 0.042), (-size / 4, 0, 0.036), (size / 4, 0, 0.036), (size / 2, 0, 0.042)], [0.006, 0.010, 0.010, 0.006], 5, STEEL)
    feet = [q for k in (-0.18, 0.18) for q in tube("BoatMetal", [(k * size, 0, -0.005), (k * size, 0, 0.036)], 0.012, 5, STEEL, (False, False))]
    return [p.moved(turn("z", along), (x, y, z)) for p in [*bar, *feet]]


def fender(x, y, z_top, length=0.5, r=0.085, colour=WHITE, ends_colour=BLUE, rope_to=None):
    """A hanging inflatable fender with coloured ends and its line."""
    prof = [(0.02, 0.0), (0.03, -0.035), (r * 0.55, -0.055), (r * 0.9, -0.09), (r, -0.14), (r, -length + 0.14), (r * 0.9, -length + 0.09), (r * 0.55, -length + 0.055), (0.03, -length + 0.035), (0.0, -length + 0.03)]
    tint = [ends_colour] * 4 + [colour] * 2 + [ends_colour] * 4
    body = lathe("BoatHull", prof[::-1], 8, colours=tint[::-1], crease=50).moved(by=(x, y, z_top))
    body.uv = body.uv * 0 + 99
    top = rope_to or (x, y * 0.97, z_top + 0.25)
    return [body, *tube("BoatRope", [(x, y, z_top - 0.01), top], 0.006, 5, WHITE)]


def buoy(x, y, z, r=0.13, colour=(0.62, 0.10, 0.015)):
    """A round net buoy with its eye."""
    a = np.linspace(-np.pi / 2, np.pi / 2, 8)
    small = r < 0.06
    ball = lathe("BoatHull", np.stack([r * np.cos(a), r * np.sin(a)], 1)[:: 2 if small else 1], 7 if small else 12, colour, 80)
    eye = lathe("BoatHull", [(0.03, r * 0.9), (0.03, r * 1.2), (0.0, r * 1.22)], 6, DARK)
    for p in (ball, eye):
        p.uv = p.uv * 0 + 99
    return [p.moved(turn("y", 35), (x, y, z + r)) for p in (ball, eye)]


def heap(x, y, z, lx, ly, h, colour=NET, seed=1.0, corks=14):
    """A heap of fishing net with its cork line lying over it."""
    n, m = 20, 7
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    rings = []
    for k in np.linspace(0, 1, m):
        r = 1 - k**1.6
        wob = 1 + 0.10 * np.sin(3 * a + seed) + 0.08 * np.sin(5 * a + seed * 2.3 + 4 * k) + 0.05 * np.sin(11 * a + 9 * k + seed)
        top = h * (1 - r**2.4) * (1 + 0.13 * np.sin(2 * a + seed + 3 * k)) + 0.018 * np.sin(9 * a + 14 * k)
        rings.append(np.stack([x + lx / 2 * r * wob * np.cos(a), y + ly / 2 * r * wob * np.sin(a), z + np.maximum(top, 0) * (1 if k else 0)], 1))
    mound = skin("BoatRope", rings, colour, (False, True))
    for p in mound:
        p.uv = np.column_stack([p.co[:, 0] + 0.6 * p.co[:, 2], p.co[:, 1] + 0.4 * p.co[:, 2] + 50])
    near = arr(rings).reshape(-1, 3)
    def on_top(t):
        """A point of the line that wanders over the heap."""
        want = arr((x + lx / 2 * (0.25 + 0.6 * t) * math.cos(seed + 8.5 * t), y + ly / 2 * (0.25 + 0.6 * t) * math.sin(seed + 8.5 * t)))
        w = 1 / (((near[:, :2] - want) ** 2).sum(1) + 1e-4) ** 2
        return np.append(want, (near[:, 2] * w).sum() / w.sum() + 0.012)
    way = np.stack([on_top(t) for t in np.linspace(0, 1, 40)])
    mound += tube("BoatRope", way, 0.007, 4, (0.25, 0.22, 0.15))
    cork = []
    for k in np.linspace(1, 38, corks).astype(int):
        d = way[k + 1] - way[k - 1]
        cork.append(lathe("BoatHull", [(0.0, 0.032), (0.020, 0.024), (0.020, -0.024), (0, -0.032)], 5, CORK, 95).moved(turn("z", math.degrees(math.atan2(d[1], d[0]))) @ turn("y", 90 - math.degrees(math.atan2(d[2], math.hypot(d[0], d[1])))), way[k] + (0, 0, 0.004)))
    for p in cork:
        p.uv = p.uv * 0 + 99
    return mound + cork


def crate(x, y, z, turned=0, colour=(0.02, 0.10, 0.28), size=(0.55, 0.36, 0.17)):
    """A plastic fish crate, open at the top."""
    lx, ly, h = size
    ring = lambda k, zz: np.column_stack([rounded([(-lx / 2 * k, -ly / 2 * k, 0.03), (lx / 2 * k, -ly / 2 * k, 0.03), (lx / 2 * k, ly / 2 * k, 0.03), (-lx / 2 * k, ly / 2 * k, 0.03)], 1, arc=90), np.full(8, zz)])
    out = skin("BoatHull", [ring(0.92, 0), ring(0.99, h - 0.03), ring(1.04, h - 0.028), ring(1.04, h)], colour, (False, False), sharp=True)
    inn = skin("BoatHull", [ring(1.04, h), ring(0.96, h), ring(0.89, 0.02)], colour, (False, False), sharp=True)[0]
    inn = Part("BoatHull", inn.co, -inn.no, inn.tri[:, ::-1], colour)
    floor = cap("BoatHull", ring(0.9, 0.02), arr((0, 0, 1)), colour)
    parts = [*out, inn, floor]
    for p in parts:
        p.uv = p.uv * 0 + 99
    return [p.moved(turn("z", turned), (x, y, z)) for p in parts]


def outboard(x, z, s=1.0, cowl=(0.02, 0.022, 0.026), tilt=0.0, tiller=True, y=0.0):
    """An outboard engine clamped to a transom at (x, z): cowl, leg, plate, gearcase, propeller."""
    ring = lambda k, lx, ly, zz, dx=0.0: np.column_stack([oval(dx, 0, lx / 2 * k, ly / 2 * k, 16, 2.8), np.full(16, zz)])
    cap_ = skin("BoatHull", [ring(1, 0.36, 0.25, 0.10, -0.03), ring(1, 0.42, 0.29, 0.14, -0.04), ring(1, 0.43, 0.30, 0.30, -0.05), ring(1, 0.39, 0.28, 0.40, -0.06), ring(1, 0.28, 0.22, 0.455, -0.08), ring(1, 0.12, 0.10, 0.47, -0.09)], cowl)
    stripe = skin("BoatHull", [ring(1.012, 0.422, 0.292, 0.155, -0.04), ring(1.012, 0.43, 0.30, 0.20, -0.045)], (0.5, 0.5, 0.5), (False, False))
    leg = skin("BoatHull", [ring(1, 0.30, 0.20, 0.11, -0.02), ring(1, 0.22, 0.13, 0.0, -0.03), ring(1, 0.19, 0.09, -0.30, -0.06), ring(1, 0.20, 0.07, -0.42, -0.07)], (0.03, 0.032, 0.036))
    plate = pillow("BoatHull", (0.34, 0.17, 0.018), 0.008, (0.03, 0.032, 0.036), 1).moved(by=(-0.12, 0, -0.40))
    gear = skin("BoatHull", [np.column_stack([np.full(10, xx), oval(0, -0.54, r, r, 10)]) for xx, r in ((0.10, 0.008), (0.04, 0.038), (-0.12, 0.045), (-0.20, 0.03))], (0.03, 0.032, 0.036))
    skeg = skin("BoatHull", [np.stack([(0.02, w, -0.44), (-0.14, w, -0.44), (-0.16, w, -0.66), (-0.10, w, -0.69)]) for w in (0.012, -0.012)], (0.03, 0.032, 0.036), sharp=True)
    prop = [pillow("BoatMetal", (0.012, 0.075, 0.10), 0.005, (0.4, 0.36, 0.28), 1).moved(turn("x", 120 * k) @ turn("y", 0) @ turn("z", 28), (-0.215, -0.075 * math.sin(math.radians(120 * k)), -0.54 + 0.075 * math.cos(math.radians(120 * k)))) for k in range(3)]
    clamp = pillow("BoatHull", (0.10, 0.20, 0.24), 0.02, (0.03, 0.032, 0.036), 1).moved(by=(0.10, 0, 0.02))
    parts = [*cap_, *stripe, *leg, plate, *gear, *skeg, *prop, clamp]
    if tiller:
        parts += tube("BoatHull", [(0.12, 0, 0.12), (0.30, 0.02, 0.17), (0.55, 0.03, 0.20)], [0.02, 0.016, 0.019], 7, DARK)
    for p in parts:
        p.uv = p.uv * 0 + 99
    low = turn("y", -tilt)
    return [p.moved(low * s, (x, y, z)) for p in parts]


def window_box(x0, x1, y0, y1, z0, z1, wall, glass, frame=0.05, colour=WHITE):
    """A cabin wall between two corners (seen from above), with a row of glass let into it."""
    a, b = arr((x0, y0)), arr((x1, y1))
    d = b - a
    long = np.linalg.norm(d)
    u, n = d / long, arr((d[1], -d[0])) / long
    place = lambda s, z, o: np.column_stack([a[0] + u[0] * s + n[0] * o, a[1] + u[1] * s + n[1] * o, z])
    outer = arr([(0, z0), (long, z0), (long, z1), (0, z1)])
    def lift(q):
        return place(q[:, 0], q[:, 1], 0.0), np.tile((*n, 0.0), (len(q), 1)), np.ones(len(q), bool)
    holes = [rounded([(s0, h0, 0.03), (s1, h0, 0.03), (s1, h1, 0.03), (s0, h1, 0.03)], 0.5, arc=45) for s0, s1, h0, h1 in glass]
    p = kit.panel(lift, outer, holes, mat="BoatHull", col=wall, cell=0.6, step=9)
    parts = [p, kit.hem(p, 0.045, 0.002, skip=lambda m: (np.abs(m[:, 2] - z0) < 1e-3) | (np.abs(m[:, 2] - z1) < 1e-3) | (np.linalg.norm(m[:, :2] - a, axis=1) < 1e-3) | (np.linalg.norm(m[:, :2] - b, axis=1) < 1e-3))]
    for q in parts:
        q.col[:, 3] = rgba(wall, 1)[0][3]
        q.uv = q.uv + (0, 99)
    for h in holes:
        g = cap("BoatGlass", place(h[:, 0], h[:, 1], -0.03), arr((*n, 0)), (0, 0, 0.2))
        g.uv = g.uv * 0 + (0, 9)
        rim = kit.grow(h, 0.012)
        line = place(np.append(rim[:, 0], rim[0, 0]), np.append(rim[:, 1], rim[0, 1]), 0.003)
        parts += [g, *tube("BoatHull", line, 0.008, 4, colour, (False, False))]
        parts[-1].uv = parts[-1].uv * 0 + 99
    return parts


def cabin(corners, z0, z1, wall, windows, colour=WHITE):
    """Walls round a plan (corners counter-clockwise from above seen, last joins first); windows[i] for wall i."""
    parts = []
    for i, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1])):
        parts += window_box(a[0], b[0], a[1], b[1], z0, z1, wall, windows.get(i, []), colour=colour)
    return parts


def roof(corners, z, over=0.08, thick=0.05, colour=WHITE, camber=0.05, r=0.08):
    """A cambered roof slab over a plan, with rounded corners and a fascia."""
    c = arr(corners)
    mid = c.mean(0)
    ring = rounded([(*(p + unit(p - mid) * over * 1.4), r) for p in c], 0.5, arc=30)
    half = np.abs(ring[:, 1]).max()
    dome = lambda q: camber * (1 - (q[:, 1] / half) ** 2)
    rows = [np.column_stack([mid + (ring - mid) * k, z + (dome(mid + (ring - mid) * k) if top else 0 * ring[:, 0]) + h]) for k, h, top in ((0.96, 0.0, False), (1.0, 0.012, False), (1.0, thick, True), (0.985, thick + 0.012, True), (0.6, thick + 0.012, True), (0.2, thick + 0.012, True))]
    parts = skin("BoatHull", rows, colour, (True, True))
    for p in parts:
        p.uv = p.uv * 0 + 99
    return parts


def mooring(points, colour=ROPE):
    """Lines made fast on board and hanging over the side."""
    return [q for a, b, sag in points for q in line_to(a, b, sag, 0.011, colour)]


# ---------------------------------------------------------------- the boats


def small_hull():
    """The wooden hull both varkes share: full bow, rising sheer, a small square stern."""
    plan = soft([(0, 0.55), (0.2, 0.86), (0.42, 1.0), (0.62, 0.965), (0.78, 0.83), (0.90, 0.56), (0.965, 0.28), (1.0, 0.0)], 0.05)
    plan_ = lambda u: np.where(u > 0.999, 0.018, np.maximum(plan(u) * (1 / 0.995), 0.018))
    sheer = soft([(0, 0.76), (0.25, 0.655), (0.45, 0.65), (0.7, 0.77), (0.9, 0.98), (1.0, 1.10)], 0.15)
    keel = soft([(0, -0.30), (0.3, -0.40), (0.8, -0.36), (0.93, -0.22), (1.0, 0.10)], 0.08)
    mid = soft([(0, 0.03), (0.05, 0.05), (0.16, 0.50), (0.30, 0.80), (0.5, 0.945), (0.75, 1.0), (1.0, 1.0)], 0.10)
    bow = soft([(0, 0.04), (0.1, 0.10), (0.3, 0.32), (0.55, 0.60), (0.8, 0.84), (1.0, 1.0)], 0.12)
    aft = soft([(0, 0.05), (0.12, 0.10), (0.35, 0.50), (0.55, 0.80), (0.8, 0.96), (1.0, 1.0)], 0.12)
    rake = (lambda v: 0.10 * (1 - v), lambda v: 0.46 * (1 - v) ** 1.6)
    return Hull("varka", plan_, sheer, keel, [(0, aft), (0.42, mid), (0.72, mid), (1.0, bow)], rake)


def wooden_boat(h, us, z_deck, low=RED_LEAD, planks=11, stripe_w=0.13, inside=OWN):
    """The parts common to the varkes: painted planked hull, stripe, boot top, rail, deck, stem, keel."""
    zones = [(lambda u: 0.05 + 0.05 * u, 4, low), (lambda u: 0.085 + 0.05 * u, 1, STRIPE), (lambda u: h.sheer(u) - stripe_w, 5, OWN), (None, 1, STRIPE)]
    parts = shell(h, us, zones, planks) + transom(h, OWN, 0.05, low)
    parts += bulwark(h, us, z_deck, inside)
    parts += rail(h, 0.085, 0.032) + rail(h, 0.03, 0.035, colour=WOOD, inset=-0.008, z=lambda u: h.sheer(u) - stripe_w)
    v = np.linspace(0.0, 1.0, 12)
    front = h.at(0 * v + 1, v)
    front[:, 1] = 0
    stem = np.concatenate([front, front[-1:] + [(0.045, 0, 0.13)]])
    parts += beam("BoatWood", stem + (0.012, 0, 0), 0.055, 0.07, 0.012, WOOD, (1, 0, 0.3))
    u = np.linspace(0.02, 0.97, 14)
    low_line = h.at(u, 0 * u)
    low_line[:, 1] = 0
    keel = beam("BoatHull", low_line - (0, 0, 0.035), 0.06, 0.09, 0.01, low)
    for p in keel:
        p.uv = p.uv * 0 + 99
    parts += keel
    t = h.at(arr((0.0, 0.0)), arr((1.0, 1.0)))[0]
    parts += beam("BoatWood", [(t[0], -t[1], t[2]), (t[0], 0, t[2] + 0.015), (t[0], t[1], t[2])], 0.05, 0.05, 0.012, WOOD)
    return parts


def varka_a():
    """An open varka with an outboard, a canvas awning on hoops, nets, crates and a buoy."""
    h, us = small_hull(), ends(26)
    floor = lambda u: 0.575 + 0.10 * ramp(0.70, 1.0, u) + 0 * u
    parts = wooden_boat(h, us, floor)
    parts += [deck(h, ends(16), floor, colour=OLD_WOOD)]
    # foredeck, thwarts, engine board
    f = np.linspace(0.70, 0.985, 8)
    parts += [deck(h, f, lambda u: h.sheer(u) - 0.035, "BoatHull", OWN, 0.02, 0.03)]
    y = h.line(arr((0.70,)), h.sheer, 0.05)[0]
    parts += beam("BoatHull", [(y[0], -y[1], 0.69), (y[0], y[1], 0.69)], 0.03, 0.17, 0.008, STRIPE)
    for u, w in ((0.20, 0.24), (0.50, 0.22)):
        p = h.line(arr((u,)), lambda v: 0 * v + 0.66, 0.05)[0]
        parts += beam("BoatWood", [(p[0], -p[1], 0.665), (p[0], p[1], 0.665)], w, 0.03, 0.008, WOOD)
    parts += outboard(-2.80, 0.66, 0.92, tilt=4)
    # awning: three hoops and a sagging canvas
    hoops, cloth = [], []
    for x, top in ((0.95, 1.86), (0.05, 1.93), (-0.85, 1.88)):
        p = h.line(arr(((x + 2.75) / 5.5,)), h.sheer, 0.05)[0]
        side = [(p[0], p[1], p[2]), (x, p[1] * 0.99, top - 0.25), (x, p[1] * 0.90, top - 0.06), (x, p[1] * 0.5, top), (x, 0, top + 0.02)]
        hoops += both(tube("BoatMetal", bend(side, 3), 0.012, 6, STEEL))
        cloth.append((x, p[1], top))
    rows = []
    for x in np.linspace(1.05, -0.95, 9):
        w = np.interp(x, [c[0] for c in cloth[::-1]], [c[1] for c in cloth[::-1]])
        t = np.interp(x, [c[0] for c in cloth[::-1]], [c[2] for c in cloth[::-1]]) - 0.03 * abs(math.sin(x * math.pi / 0.9 - 0.17))
        rows.append(bend([(x, -w * 1.0, t - 0.20), (x, -w * 0.92, t - 0.04), (x, -w * 0.5, t + 0.018), (x, 0, t + 0.036), (x, w * 0.5, t + 0.018), (x, w * 0.92, t - 0.04), (x, w * 1.0, t - 0.20)], 2))
    top = skin("BoatCanvas", rows, STRIPE, closed=False)[0]
    top.no = np.where(top.no[:, 2:] < 0, -top.no, top.no)
    top.tri = facing(top.co, top.no, top.tri)
    parts += [top, *hoops]
    # gear
    parts += heap(-1.25, 0.12, 0.575, 1.15, 0.85, 0.34, NET, 1.3) + crate(0.45, 0.42, 0.58, 8) + crate(0.48, 0.41, 0.75, -4, (0.55, 0.55, 0.52)) + crate(0.42, -0.45, 0.58, 95, (0.35, 0.03, 0.02))
    parts += buoy(1.55, 0.35, 0.80, 0.14) + buoy(1.38, -0.32, 0.78, 0.12, (0.60, 0.42, 0.03)) + coil(1.75, -0.1, 0.875, 0.17) + coil(-2.15, -0.42, 0.59, 0.15, 4, BLUE_ROPE)
    for s in (1, -1):
        oar = [(-1.5, 0.72 * s, 0.70), (0.4, 0.80 * s, 0.735), (1.2, 0.70 * s, 0.80)]
        parts += tube("BoatWood", oar, 0.019, 6, WOOD) + [pillow("BoatWood", (0.52, 0.11, 0.018), 0.007, WOOD, 1).moved(turn("z", 3 * s), (-1.72, 0.71 * s, 0.70))]
    p = h.line(arr((0.16, 0.44, 0.62)), h.sheer, 0)
    parts += cleat(-2.35, 0.40, h.sheer(arr(0.07)) + 0.0) + cleat(-2.35, -0.40, h.sheer(arr(0.07)) + 0.0)
    parts += [q for x, s in ((-1.2, 1), (0.6, 1), (-1.2, -1), (0.6, -1)) for q in fender(x, s * (h.line(arr(((x + 2.75) / 5.5,)), h.sheer, 0)[0][1] + 0.075), 0.52, 0.42, 0.075, WHITE, BLUE, (x, s * (h.line(arr(((x + 2.75) / 5.5,)), h.sheer, 0)[0][1] - 0.02), h.sheer(arr((x + 2.75) / 5.5)) + 0.02))]
    parts += lathe_post(2.05, 0, 0.98, 0.22) + coil(2.05, 0, 1.02, 0.055, 3, ROPE, 0.012)
    parts += mooring([((2.05, 0, 1.08), (2.72, 0.05, 1.12), 0.02), ((2.72, 0.05, 1.12), (2.80, 0.10, -0.25), 0.0)])
    return "varka", h, parts


def lathe_post(x, y, z, high, r=0.035):
    """A samson post with its cross pin."""
    post = lathe("BoatWood", [(r, -0.15), (r, high - 0.02), (r * 0.8, high), (0, high)], 8, WOOD, 40).moved(by=(x, y, z))
    return [post, *tube("BoatMetal", [(x, y - 0.09, z + high * 0.6), (x, y + 0.09, z + high * 0.6)], 0.009, 6, STEEL)]


def varka_b():
    """A varka with a small wheelhouse forward, a net roller, a lamp mast and an inboard engine box."""
    h, us = small_hull(), ends(30)
    floor = lambda u: 0.575 + 0.10 * ramp(0.70, 1.0, u) + 0 * u
    parts = wooden_boat(h, us, floor, (0.03, 0.09, 0.14), 11, 0.10, (0.10, 0.30, 0.36))
    parts += [deck(h, ends(16), floor, "BoatHull", (0.30, 0.36, 0.36))]
    f = np.linspace(0.76, 0.985, 7)
    parts += [deck(h, f, lambda u: h.sheer(u) - 0.035, "BoatHull", OWN, 0.02, 0.03)]
    y = h.line(arr((0.76,)), h.sheer, 0.04)[0]
    parts += beam("BoatHull", [(y[0], -y[1], 0.72), (y[0], y[1], 0.72)], 0.03, 0.24, 0.006, OWN)
    # wheelhouse
    corners = [(1.42, 0.44), (0.35, 0.60), (0.35, -0.60), (1.42, -0.44)]
    side = [(0.10, 0.52, 1.28, 1.70), (0.60, 0.98, 1.28, 1.70)]
    parts += cabin(corners, 0.58, 1.86, OWN, {0: side, 2: side, 3: [(0.06, 0.41, 1.30, 1.70), (0.47, 0.82, 1.30, 1.70)], 1: [(0.10, 0.42, 1.28, 1.70)]}, STRIPE)
    parts += roof(corners, 1.85, 0.10, 0.045, STRIPE, 0.05)
    door = pillow("BoatHull", (0.02, 0.46, 1.10), 0.006, (0.10, 0.30, 0.36), 1).moved(by=(0.345, -0.28, 1.15))
    door.uv = door.uv * 0 + 99
    parts += [door]
    # mast with lamp and flag line, engine box, roller, gear
    parts += tube("BoatMetal", [(0.55, 0, 1.92), (0.55, 0, 2.75)], [0.022, 0.016], 7, WHITE) + buoy(0.55, 0, 2.74, 0.035, WHITE) + tube("BoatMetal", [(0.55, -0.22, 2.45), (0.55, 0.22, 2.45)], 0.009, 5, WHITE)
    box = pillow("BoatHull", (0.85, 0.62, 0.32), 0.03, OWN, 1).moved(by=(-0.75, 0, 0.72))
    lid = pillow("BoatWood", (0.92, 0.68, 0.035), 0.012, WOOD, 1).moved(by=(-0.75, 0, 0.895))
    box.uv = box.uv * 0 + 99
    parts += [box, lid] + tube("BoatMetal", [(-0.45, 0.2, 0.9), (-0.45, 0.2, 1.35)], 0.022, 7, (0.25, 0.2, 0.17))
    drum = lathe("BoatHull", [(0.0, -0.17), (0.15, -0.17), (0.16, -0.15), (0.07, -0.12), (0.055, 0.0), (0.07, 0.12), (0.16, 0.15), (0.15, 0.17), (0, 0.17)], 16, (0.10, 0.30, 0.36), 40).moved(turn("x", 90), (-1.75, 0.62, 0.98))
    drum.uv = drum.uv * 0 + 99
    parts += [drum] + both(tube("BoatMetal", [(-1.75, 0.42, 0.58), (-1.75, 0.42, 0.98), (-1.75, 0.44, 1.0)], 0.02, 6, (0.3, 0.3, 0.31)))[:1] + tube("BoatMetal", [(-1.75, 0.82, 0.66), (-1.75, 0.82, 1.0)], 0.018, 6, (0.3, 0.3, 0.31))
    parts += heap(-1.65, -0.25, 0.575, 0.95, 0.75, 0.30, (0.60, 0.40, 0.09), 2.6, 12) + crate(-0.15, 0.52, 0.58, 90, (0.55, 0.55, 0.52)) + crate(-0.15, 0.50, 0.75, 84, (0.02, 0.10, 0.28))
    parts += buoy(-2.25, 0.25, 0.58, 0.13, (0.62, 0.10, 0.015)) + buoy(-2.3, -0.02, 0.58, 0.11, (0.60, 0.42, 0.03)) + coil(1.85, 0.0, 0.93, 0.16) + coil(0.75, 0.2, 1.955, 0.15, 3, BLUE_ROPE)
    post = tube("BoatWood", [(-2.62, 0.0, 0.70), (-2.30, 0.0, 0.98), (-1.95, 0.0, 1.02)], [0.03, 0.024, 0.018], 7, WOOD)
    rudder = skin("BoatHull", [np.stack([(-2.68, w, 0.78), (-2.62, w, -0.35), (-2.90, w, -0.35), (-2.88, w, 0.2), (-2.80, w, 0.78)]) for w in (0.016, -0.016)], (0.03, 0.09, 0.14), sharp=True)
    for p in rudder:
        p.uv = p.uv * 0 + 99
    parts += post + rudder
    edge = lambda x, d=0.0: h.line(arr(((x + 2.75) / 5.5,)), h.sheer, 0)[0][1] + d
    for x, s in ((-1.0, 1), (0.9, 1), (-1.0, -1), (0.9, -1)):
        parts += tyre_fender(x, s * edge(x, 0.05), 0.42, s) + tube("BoatRope", [(x, s * edge(x, 0.05), 0.60), (x, s * edge(x, -0.03), float(h.sheer(arr((x + 2.75) / 5.5))) + 0.02)], 0.008, 5, ROPE)
    parts += cleat(-2.35, 0.40, 0.72) + cleat(-2.35, -0.40, 0.72) + lathe_post(2.05, 0, 0.98, 0.22)
    parts += mooring([((2.05, 0, 1.08), (2.72, -0.05, 1.12), 0.02), ((2.72, -0.05, 1.12), (2.80, -0.10, -0.25), 0.0)], (0.45, 0.43, 0.38))
    return "varka", h, parts


def tyre_fender(x, y, z, side, r=0.24):
    """An old scooter tyre hung over the side."""
    a = np.linspace(0, 2 * np.pi, 7, endpoint=False)
    ring = [(r - 0.045 + 0.045 * math.cos(t), 0.04 * math.sin(t)) for t in a]
    t = lathe("BoatHull", ring + ring[:1], 14, (0.016, 0.016, 0.017), 60).moved(turn("x", 90 + 8 * side), (x, y, z))
    t.uv = t.uv * 0 + 99
    return [t]


def caique():
    """A trechantiri: pointed at both ends, blue below and white above, wheelhouse aft, nets forward."""
    plan = soft([(0, 0.0), (0.04, 0.30), (0.12, 0.60), (0.25, 0.87), (0.44, 1.0), (0.60, 0.985), (0.76, 0.86), (0.88, 0.60), (0.96, 0.27), (1.0, 0.0)], 0.03)
    plan_ = lambda u: np.maximum(plan(u) / 0.993, 0.024)
    sheer = soft([(0, 1.32), (0.12, 1.08), (0.3, 0.92), (0.46, 0.90), (0.7, 1.06), (0.88, 1.38), (1.0, 1.66)], 0.15)
    keel = soft([(0, -0.80), (0.05, -0.92), (0.4, -0.93), (0.85, -0.80), (0.95, -0.55), (1.0, -0.20)], 0.05)
    mid = soft([(0, 0.02), (0.18, 0.035), (0.26, 0.20), (0.38, 0.62), (0.5, 0.84), (0.66, 0.96), (0.82, 1.0), (1.0, 0.995)], 0.09)
    tip = soft([(0, 0.02), (0.2, 0.06), (0.4, 0.30), (0.6, 0.58), (0.8, 0.82), (1.0, 1.0)], 0.12)
    h = Hull("caique", plan_, sheer, keel, [(0, tip), (0.36, mid), (0.66, mid), (1.0, tip)], (lambda v: 0.34 * (1 - v) ** 1.5, lambda v: 0.75 * (1 - v) ** 1.6))
    us = ends(24)
    floor = lambda u: 0.80 + 0.10 * ramp(0.30, 0.0, u) + 0.24 * ramp(0.62, 1.0, u)
    wale = lambda u: h.sheer(u) - 0.40
    parts = shell(h, us, [(lambda u: 0.05 + 0.06 * u, 5, RED_LEAD), (lambda u: 0.10 + 0.06 * u, 1, WHITE), (wale, 4, (0.02, 0.13, 0.36)), (lambda u: h.sheer(u) - 0.09, 3, OWN), (None, 1, OCHRE)], 15)
    parts += bulwark(h, us, floor, (0.10, 0.30, 0.36))
    parts += rail(h, 0.12, 0.045) + rail(h, 0.05, 0.05, colour=WOOD, inset=-0.012, z=wale)
    v = np.linspace(0, 1, 12)
    for u, out, top in ((1, 1, 0.30), (0, -1, 0.20)):
        post = h.at(0 * v + u, v) * (1, 0, 1)
        parts += beam("BoatWood", np.concatenate([post, post[-1:] + [(0.10 * out, 0, top)]]) + (0.02 * out, 0, 0), 0.075, 0.10, 0.015, WOOD, (out, 0, 0.3))
    k = h.at(np.linspace(0.02, 0.97, 12), np.zeros(12)) * (1, 0, 1)
    keel_ = beam("BoatHull", k - (0, 0, 0.03), 0.08, 0.10, 0.01, RED_LEAD)
    parts += keel_ + [deck(h, ends(18), floor)]
    # wheelhouse aft, ochre, with a white roof
    corners = [(-1.05, 0.62), (-2.75, 0.66), (-2.75, -0.66), (-1.05, -0.62)]
    side = [(0.14, 0.72, 1.72, 2.20), (0.84, 1.46, 1.72, 2.20)]
    parts += cabin(corners, 0.80, 2.42, OCHRE, {0: side, 2: side, 1: [(0.12, 0.44, 1.75, 2.20)], 3: [(0.08, 0.60, 1.70, 2.22), (0.67, 1.18, 1.70, 2.22)]})
    parts += roof(corners, 2.41, 0.13, 0.055)
    door = pillow("BoatWood", (0.03, 0.56, 1.36), 0.008, (0.30, 0.17, 0.08), 1).moved(by=(-2.765, -0.24, 1.52))
    parts += [door] + tube("BoatMetal", [(-2.80, -0.02, 1.45), (-2.80, -0.02, 1.60)], 0.011, 6, STEEL)
    parts += both(tube("BoatMetal", [(-1.15, 0.52, 2.60), (-1.9, 0.54, 2.60), (-2.65, 0.52, 2.60)], 0.013, 6, WHITE) + [q for x in (-1.2, -1.9, -2.6) for q in tube("BoatMetal", [(x, 0.53, 2.46), (x, 0.53, 2.60)], 0.010, 5, WHITE)])
    pipe = tube("BoatMetal", [(-2.4, 0.25, 2.46), (-2.4, 0.25, 2.95), (-2.47, 0.25, 3.05)], 0.045, 10, (0.20, 0.13, 0.09))
    parts += pipe
    # mast with a boom, stays and a lamp
    mast = (0.25, 0.0)
    parts += tube("BoatWood", [(*mast, 0.75), (*mast, 2.6), (*mast, 4.35)], [0.062, 0.055, 0.036], 10, WOOD) + tube("BoatWood", [(0.20, 0, 1.75), (-0.95, 0.0, 2.75)], [0.038, 0.030], 8, WOOD)
    parts += tube("BoatWood", [(0.25, -0.42, 3.62), (0.25, 0.42, 3.62)], 0.022, 6, WOOD) + buoy(0.25, 0, 4.33, 0.05, WHITE)
    stay = lambda a, b: tube("BoatRope", [a, b], 0.006, 4, (0.10, 0.10, 0.10))
    y = lambda x, d=0.06: float(h.line(arr(((x + 4.5) / 9.0,)), h.sheer, d)[0][1])
    z = lambda x: float(h.sheer(arr((x + 4.5) / 9.0)))
    parts += stay((*mast, 4.20), (4.35, 0, 1.80)) + stay((*mast, 4.20), (-4.35, 0, 1.45)) + both(stay((*mast, 4.05), (-0.25, y(-0.25), z(-0.25))) + stay((*mast, 4.05), (0.65, y(0.65), z(0.65)))) + stay((*mast, 3.6), (-0.95, 0, 2.75))
    # net winch forward: two drums on a frame
    def drum(x, y_, z_, r=0.27, w=0.34, colour=(0.10, 0.30, 0.36)):
        d = lathe("BoatHull", [(0.0, -w), (r, -w), (r + 0.01, -w + 0.012), (r, -w + 0.03), (r * 0.36, -w + 0.05), (r * 0.30, 0.0), (r * 0.36, w - 0.05), (r, w - 0.03), (r + 0.01, w - 0.012), (r, w), (0, w)], 16, colour, 40)
        d.uv = d.uv * 0 + 99
        net_ = lathe("BoatRope", [(r * 0.3, -w + 0.05), (r * 0.72, -w + 0.055), (r * 0.80, -0.1), (r * 0.76, 0.05), (r * 0.82, 0.16), (r * 0.70, w - 0.055), (r * 0.3, w - 0.05)], 16, NET, 50)
        return [q.moved(turn("x", 90), (x, y_, z_)) for q in (d, net_)]
    parts += drum(1.95, 0.02, 1.42, 0.30, 0.42)
    parts += both([pillow("BoatHull", (0.10, 0.05, 0.62), 0.01, (0.10, 0.30, 0.36), 1).moved(by=(1.95, 0.49, 1.18))]) + tube("BoatMetal", [(1.95, -0.66, 1.42), (1.95, 0.66, 1.42)], 0.024, 8, (0.4, 0.4, 0.4))
    roller = lathe("BoatHull", [(0, -0.22), (0.12, -0.22), (0.05, -0.1), (0.045, 0.1), (0.12, 0.22), (0, 0.22)], 14, (0.45, 0.45, 0.43), 40).moved(turn("x", 90) @ turn("y", 0), (2.55, 0.98, 1.36))
    roller.uv = roller.uv * 0 + 99
    parts += [roller]
    # gear on deck
    parts += heap(0.95, 0.45, 0.83, 1.35, 0.95, 0.46, NET, 0.6, 12) + heap(0.85, -0.55, 0.83, 1.10, 0.80, 0.34, (0.62, 0.42, 0.10), 2.1, 9)
    parts += heap(-3.35, 0.05, 0.86, 0.80, 0.90, 0.30, (0.45, 0.10, 0.05), 3.4, 6)
    parts += crate(-0.45, 0.78, 0.81, 4) + crate(-0.45, 0.77, 0.98, -3, (0.55, 0.55, 0.52)) + crate(-0.45, -0.80, 0.81, 2, (0.55, 0.55, 0.52))
    for x, yy, c, r in ((2.75, 0.30, (0.62, 0.10, 0.015), 0.16), (2.95, -0.05, (0.60, 0.42, 0.03), 0.14), (2.70, -0.32, (0.62, 0.10, 0.015), 0.13)):
        parts += buoy(x, yy, float(floor(arr((x + 4.5) / 9.0))) + 0.01, r, c)
    parts += coil(1.45, -0.05, 0.88, 0.20, 4) + coil(-3.0, -0.62, 0.86, 0.16, 4, BLUE_ROPE)
    parts += lathe_post(3.70, 0, 1.05, 0.62, 0.05) + coil(3.70, 0, 1.36, 0.075, 4, ROPE, 0.014)
    parts += [q for x in (-3.3, 2.9) for s in (1, -1) for q in cleat(x, s * y(x, 0.05), z(x) + 0.02, 0, 0.2)]
    for x, s in ((-2.4, 1), (0.0, 1), (2.2, 1), (-2.4, -1), (0.0, -1), (2.2, -1)):
        out = y(x, -0.09)
        parts += (tyre_fender(x, s * out, 0.50, s, 0.27) + tube("BoatRope", [(x, s * out, 0.74), (x, s * y(x, 0.02), z(x) + 0.03)], 0.009, 5, ROPE)) if x < 1 else fender(x, s * (out + 0.03), 0.80, 0.60, 0.10, (0.62, 0.10, 0.015), DARK, (x, s * y(x, 0.02), z(x) + 0.03))
    # rudder and tiller
    rudder = skin("BoatHull", [np.stack([(-4.52, w, 1.25), (-4.38, w, 0.3), (-4.22, w, -0.80), (-4.72, w, -0.80), (-4.80, w, -0.1), (-4.66, w, 0.5), (-4.62, w, 1.25)]) for w in (0.025, -0.025)], (0.02, 0.13, 0.36), sharp=True)
    for p in rudder:
        p.uv = p.uv * 0 + 99
    parts += rudder + tube("BoatWood", [(-4.60, 0, 1.24), (-4.1, 0, 1.56), (-3.45, 0, 1.60)], [0.04, 0.032, 0.024], 8, WOOD)
    parts += mooring([((3.70, 0, 1.45), (4.40, 0.10, 1.72), 0.03), ((4.40, 0.10, 1.72), (4.62, 0.22, -0.25), 0.0), ((3.70, 0, 1.42), (4.38, -0.10, 1.71), 0.03), ((4.38, -0.10, 1.71), (4.66, -0.18, -0.25), 0.0)])
    return "caique", h, parts


def painted(parts):
    """Marks parts as plain paint: no planks (see UV0 above)."""
    for p in parts:
        p.uv = p.uv * 0 + 99
    return parts


class House:
    """A superstructure: a rounded plan that changes with height. keys: (z, front x, back x, half width
    at the front, at the back). `side` runs 0 = middle of the front, 1 = front corner, 2 = back corner,
    3 = middle of the back, on the port half; `bow` bulges the front, `r` rounds the corners."""

    def __init__(self, keys, r=0.18, bow=0.12):
        self.keys, self.r, self.bow = arr(keys), r, bow

    def at(self, side, z):
        side, z = np.broadcast_arrays(arr(side), arr(z))
        xf, xb, wf, wb = (np.interp(z, self.keys[:, 0], self.keys[:, k]) for k in range(1, 5))
        legs = [(np.stack([xf, 0 * z], -1), np.stack([xf, wf], -1)), (np.stack([xf, wf], -1), np.stack([xb, wb], -1)), (np.stack([xb, wb], -1), np.stack([xb, 0 * z], -1))]
        long = [np.maximum(np.linalg.norm(b - a, axis=-1), 1e-6) for a, b in legs]
        p = np.zeros((*z.shape, 2))
        for k, (a, b) in enumerate(legs):
            on = (side >= k) & (side <= k + 1)
            p = np.where(on[..., None], a + (b - a) * np.clip(side - k, 0, 1)[..., None], p)
        for k in (1, 2):
            a, c, b = legs[k - 1][0], legs[k - 1][1], legs[k][1]
            d = np.where(side < k, (side - k) * long[k - 1], (side - k) * long[k])
            t = np.clip((d + self.r) / (2 * self.r), 0, 1)[..., None]
            p0, p1 = c + (a - c) * (self.r / long[k - 1])[..., None], c + (b - c) * (self.r / long[k])[..., None]
            p = np.where((np.abs(d) < self.r)[..., None], (1 - t) ** 2 * p0 + 2 * t * (1 - t) * c + t**2 * p1, p)
        front = self.bow * (1 - np.clip(p[..., 1] / np.maximum(wf, 1e-6), 0, 1) ** 2) * (side < 1.5)
        return np.stack([p[..., 0] + front, p[..., 1], z], -1)

    def patch(self, side, z, mat, colour, out=0.0):
        """A piece of the wall: `side` and `z` are grids (rows x cols); both halves of the boat."""
        side, z = np.broadcast_arrays(arr(side), arr(z))
        e = 0.01
        n = unit(np.cross(self.at(np.clip(side + e, 0, 3), z) - self.at(np.clip(side - e, 0, 3), z), self.at(side, z + e) - self.at(side, z - e)))
        p = self.at(side, z)
        n = np.where((n * (p - (self.keys[:, 1:3].mean(), 0, self.keys[0, 0] - 0.5))).sum(-1, keepdims=True) < 0, -n, n)
        co, no = (p + n * out).reshape(-1, 3), n.reshape(-1, 3)
        return both([Part(mat, co, no, facing(co, no, kit.grid_tris(*side.shape, False)), colour, np.stack([z, side * 0 + 99], -1).reshape(-1, 2))])

    def walls(self, colour):
        zs = self.keys[:, 0]
        corner = lambda k: [k - 0.12, k - 0.05, k, k + 0.03, k + 0.07]
        side = arr([0, 0.3, 0.6, *corner(1), 1.35, 1.65, 1.93, 1.97, 2, 2.05, 2.12, 2.5, 3])
        return self.patch(side[None, :], np.repeat(zs, 1)[:, None], "BoatHull", colour)

    def lid(self, colour, camber=0.06, over=0.0, thick=0.0):
        """The roof: the top ring pulled in to the middle over a camber, with an optional eave."""
        side = np.concatenate([np.linspace(0, 0.85, 4), np.linspace(0.92, 1.08, 5), np.linspace(1.3, 1.9, 4), np.linspace(1.96, 2.1, 4), [2.5, 3.0]])
        z = self.keys[-1, 0]
        half = self.at(side, z + 0 * side)
        ring = np.concatenate([half, half[1:-1][::-1] * (1, -1, 1)])
        mid = arr((ring[:, 0].mean(), 0, z))
        wide = np.abs(ring[:, 1]).max()
        rows = []
        for k, h in ([(1.0, 0.0), (1 + over, 0.004), (1 + over * 1.05, thick * 0.5), (1 + over, thick)] if over else [(1.0, 0.0)]) + [(0.97, thick + 0.018), (0.6, thick + 0.022), (0.2, thick + 0.022)]:
            q = mid + (ring - mid) * k
            q[:, 2] = z + h + camber * (1 - (q[:, 1] / wide / (1 + over)) ** 2) * (1 if k < 1 else 0)
            rows.append(q)
        return painted(skin("BoatHull", rows, colour, (False, True)))

    def glass(self, s0, s1, z0, z1, n=8, slant=(0.0, 0.0), mat="BoatGlass"):
        """A dark window lying flush in the wall, with leaning ends."""
        t = np.linspace(0, 1, 4)[:, None]
        side = s0 + slant[0] * t + (s1 + slant[1] * t - s0 - slant[0] * t) * np.linspace(0, 1, n)[None, :]
        z = z0 + (z1 - z0) * t + 0 * side
        seal = 0.02
        rim = self.patch(s0 - seal * 0.6 + slant[0] * t + (s1 + slant[1] * t - s0 - slant[0] * t + 1.2 * seal) * np.linspace(0, 1, n)[None, :], z0 - seal + (z1 - z0 + 2 * seal) * t + 0 * side, "BoatHull", DARK, 0.004)
        return self.patch(side, z, mat, (0, 0, 0.2), 0.008) + rim


def port(h, u0, u1, low, high, n=8):
    """A long dark window in the hull side between two heights."""
    us = np.linspace(u0, u1, n)
    return both([h.band(us, h.level(us, low(us)), h.level(us, high(us)), 2, (0, 0, 0.2), 0, "BoatGlass", 0.006)])


def lifeline(h, us, high, inset=0.09, wires=(1.0, 0.52), gate=None, r=0.011):
    """Stanchions along the rail with wires between them, both sides."""
    foot = h.line(us, h.sheer, inset)
    parts = [q for p in foot for q in tube("BoatMetal", [p, p + (0, 0, high)], r, 5, STEEL, (False, True))]
    for k in wires:
        parts += tube("BoatMetal", foot + (0, 0, high * k), 0.005, 4, STEEL)
    return both(parts)


def canopy(xs, half, top, drop, colour, sag=0.03):
    """A canvas roof stretched over hoops: `half`, `top` are curves over x."""
    rows = []
    for i, x in enumerate(xs):
        w, t = half(x), top(x) - sag * (i % 2)
        rows.append(bend([(x, -w, t - drop), (x, -w * 0.93, t - drop * 0.22), (x, -w * 0.5, t), (x, 0, t + 0.03), (x, w * 0.5, t), (x, w * 0.93, t - drop * 0.22), (x, w, t - drop)], 2))
    p = skin("BoatCanvas", rows, colour, closed=False)[0]
    p.no = np.where(p.no[:, 2:] < 0, -p.no, p.no)
    p.tri = facing(p.co, p.no, p.tri)
    return [p]


def hoop(x_foot, x, w, z_foot, top, r=0.013):
    """One bent steel tube from side to side."""
    side = [(x_foot, w, z_foot), (x, w * 0.99, top - 0.22), (x, w * 0.90, top - 0.05), (x, w * 0.5, top - 0.012), (x, 0, top + 0.015)]
    return both(tube("BoatMetal", bend(side, 3), r, 6, STEEL))


def cushion(size, at, colour=(0.55, 0.52, 0.45), turned=0):
    return [pillow("BoatCanvas", size, min(size) * 0.35, colour, 1).moved(turn("y", turned), at)]


def helm(x, y, z, r=0.2, lean=65):
    """A steering wheel."""
    a = np.linspace(0, 2 * np.pi, 17)
    m = turn("y", lean)
    rim = tube("BoatMetal", np.stack([r * np.cos(a), r * np.sin(a), 0 * a], 1), 0.011, 5, (0.05, 0.05, 0.05), (False, False))
    spokes = [q for k in range(3) for q in tube("BoatMetal", [(0, 0, -0.03), (r * math.cos(2.1 * k), r * math.sin(2.1 * k), 0)], 0.007, 4, STEEL)]
    return [p.moved(m, (x, y, z)) for p in rim + spokes]


def rib():
    """A six-metre rigid inflatable: grey tubes on a white hull, a console, a bench and an outboard."""
    plan = soft([(0, 0.84), (0.3, 0.88), (0.6, 0.86), (0.8, 0.66), (0.92, 0.36), (1.0, 0.03)], 0.06)
    low = Hull("rib", lambda u: np.maximum(plan(u) * 0.80, 0.02), soft([(0, 0.40), (0.6, 0.42), (0.85, 0.52), (1.0, 0.62)], 0.1), soft([(0, -0.34), (0.6, -0.34), (0.85, -0.18), (1.0, 0.34)], 0.08),
               [(0, lambda v: 0.05 + 0.95 * np.clip(v / 0.72, 0, 1) ** 0.9), (1.0, lambda v: 0.05 + 0.95 * np.clip(v, 0, 1) ** 0.9)], (lambda v: 0.55 + 0 * v, lambda v: 0.30 + 0.12 * (1 - v)))
    us = ends(20)
    parts = shell(low, us, [(None, 6, WHITE)], 0) + transom(low, WHITE)
    floor = lambda u: 0.36 + 0 * u
    parts += [deck(low, ends(10), floor, "BoatHull", (0.42, 0.42, 0.40), -0.02, 0.0)]
    # the tube: one long bent sausage per side, meeting at the bow, with cones at the stern
    r = 0.235
    way = bend([(-3.0, 0.955, 0.42), (-2.72, 0.96, 0.42), (-1.6, 0.965, 0.42), (0.0, 0.965, 0.425), (1.15, 0.90, 0.45), (1.95, 0.66, 0.50), (2.56, 0.34, 0.552), (2.745, 0.13, 0.572), (2.765, 0.0, 0.575)], 4)
    size = r * np.clip(0.25 + (way[:, 0] + 2.99) / 0.36, 0.25, 1)
    grey, dark = (0.34, 0.35, 0.36), (0.045, 0.047, 0.05)
    tube_ = tube("BoatHull", way, size, 14, grey, (True, False))
    parts += painted(both(tube_))
    outer = lambda q, k, z: q + np.column_stack([-np.gradient(q[:, 1]) / np.linalg.norm(np.gradient(q, axis=0), axis=1), np.gradient(q[:, 0]) / np.linalg.norm(np.gradient(q, axis=0), axis=1), 0 * q[:, 0]]) * k * np.sign(np.gradient(q[:, 0]).sum()) + (0, 0, z)
    run = way[4:]
    parts += painted(both(beam("BoatHull", outer(run, r - 0.004, 0.0), 0.03, 0.085, 0.012, dark)))
    for x in (-2.2, -0.9, 0.45):
        parts += painted(both(tube("BoatHull", [(x - 0.05, 0.9655, 0.4235), (x + 0.05, 0.9655, 0.4235)], r + 0.004, 14, dark, (False, False))))
    t = np.linspace(0, 1, 15)
    grab = np.column_stack([-2.0 + 2.9 * t, 0.965 + 0.13 + 0 * t, 0.42 + 0.215 - 0.025 * np.abs(np.sin(t * np.pi * 5))])
    parts += both(tube("BoatRope", grab, 0.010, 5, (0.05, 0.05, 0.05)))
    # console, windscreen, wheel, seat, arch
    con = House([(0.36, 0.42, -0.10, 0.30, 0.33), (0.95, 0.34, -0.12, 0.28, 0.32), (1.10, 0.20, -0.14, 0.26, 0.31)], 0.07, 0.05)
    parts += con.walls(WHITE) + con.lid(WHITE, 0.0)
    shield = House([(1.10, 0.20, -0.30, 0.27, 0.32), (1.42, 0.02, -0.34, 0.22, 0.30)], 0.08, 0.06)
    parts += shield.patch(np.linspace(0, 1.55, 10)[None, :], np.linspace(1.10, 1.42, 3)[:, None], "BoatGlass", (0, 0, 0.2))
    parts += both(tube("BoatMetal", shield.at(np.linspace(0, 1.55, 10), 0 * np.linspace(0, 1, 10) + 1.425), 0.010, 5, STEEL)) + helm(-0.20, 0.0, 1.02, 0.17, -60)
    parts += painted([pillow("BoatHull", (0.42, 0.78, 0.42), 0.03, WHITE, 1).moved(by=(-0.95, 0, 0.57))]) + cushion((0.44, 0.80, 0.10), (-0.95, 0, 0.83), (0.05, 0.055, 0.065)) + cushion((0.09, 0.78, 0.34), (-1.17, 0, 1.03), (0.05, 0.055, 0.065), -8)
    parts += painted([pillow("BoatHull", (0.45, 1.3, 0.30), 0.03, WHITE, 1).moved(by=(-1.98, 0, 0.50))]) + cushion((0.45, 1.3, 0.09), (-1.98, 0, 0.69), (0.05, 0.055, 0.065))
    parts += both(tube("BoatMetal", bend([(-2.25, 0.62, 0.40), (-2.36, 0.60, 1.30), (-2.38, 0.42, 1.62), (-2.38, 0.0, 1.66)], 4), 0.021, 7, STEEL)) + buoy(-2.38, 0, 1.66, 0.035, WHITE)
    parts += outboard(-2.52, 0.72, 1.12, (0.02, 0.022, 0.026), 0, False)
    parts += cushion((0.95, 0.95, 0.09), (1.35, 0, 0.47), (0.05, 0.055, 0.065))
    parts += coil(1.95, 0.0, 0.52, 0.13, 4, BLUE_ROPE) + cleat(2.35, 0, 0.80, 0, 0.13) + coil(-1.55, -0.45, 0.375, 0.13, 3, ROPE)
    parts += mooring([((2.35, 0, 0.84), (2.92, 0.06, 0.60), 0.03), ((2.92, 0.06, 0.60), (3.02, 0.10, -0.25), 0.0)], BLUE_ROPE)
    edge = np.concatenate([outer(way, r, 0), way[-1:] + [(r, 0, 0)]])
    return "rib", edge, parts


def yacht():
    """A thirteen-metre sloop at its berth: sails furled, boom in its blue bag, spray hood, bimini."""
    plan = soft([(0, 0.85), (0.15, 0.93), (0.38, 1.0), (0.55, 0.965), (0.72, 0.79), (0.86, 0.50), (0.95, 0.21), (1.0, 0.0)], 0.06)
    sheer = soft([(0, 1.12), (0.4, 1.12), (0.75, 1.25), (1.0, 1.42)], 0.2)
    keel = soft([(0, 0.06), (0.12, -0.08), (0.4, -0.48), (0.65, -0.50), (0.9, -0.22), (1.0, 0.0)], 0.1)
    mid = soft([(0, 0.0), (0.08, 0.36), (0.22, 0.72), (0.4, 0.90), (0.65, 0.985), (1.0, 1.0)], 0.10)
    bow = soft([(0, 0.02), (0.2, 0.30), (0.5, 0.64), (0.8, 0.90), (1.0, 1.0)], 0.14)
    aft = soft([(0, 0.0), (0.06, 0.38), (0.2, 0.74), (0.45, 0.93), (0.7, 0.99), (1.0, 1.0)], 0.10)
    h = Hull("yacht", lambda u: np.maximum(plan(u) / 0.994, 0.02), sheer, keel, [(0, aft), (0.4, mid), (0.68, mid), (1.0, bow)], (lambda v: 0.0 * v, lambda v: 0.42 * (1 - v) ** 1.3))
    us, navy = ends(26), (0.012, 0.03, 0.10)
    parts = shell(h, us, [(lambda u: 0.05 + 0 * u, 4, navy), (lambda u: 0.11 + 0 * u, 1, WHITE), (lambda u: 0.16 + 0 * u, 1, STRIPE), (lambda u: h.sheer(u) - 0.17, 4, OWN), (lambda u: h.sheer(u) - 0.12, 1, STRIPE), (None, 1, OWN)], 0)
    parts += transom(h, OWN, None) + port(h, 0.42, 0.52, lambda u: 0.62 + 0 * u, lambda u: 0.80 + 0 * u) + port(h, 0.60, 0.70, lambda u: 0.68 + 0 * u, lambda u: 0.86 + 0 * u)
    top = lambda u: h.sheer(u) - 0.005
    parts += [deck(h, ends(16), top, "BoatHull", (0.62, 0.62, 0.59), 0.03, 0.05)] + rail(h, 0.045, 0.05, "BoatMetal", (0.5, 0.5, 0.5), 0.03, 0.015)
    fin = skin("BoatHull", [np.column_stack([x0 + (x1 - x0) * np.array([0, 0.15, 0.4, 0.7, 1, 0.7, 0.4, 0.15]), w * np.array([0, 0.7, 1, 0.6, 0, -0.6, -1, -0.7]), np.full(8, z)]) for x0, x1, w, z in ((1.3, -0.7, 0.10, -0.42), (0.9, -0.6, 0.09, -1.75), (1.1, -0.9, 0.16, -1.82), (1.0, -0.8, 0.12, -2.0))], navy)
    rudder = skin("BoatHull", [np.column_stack([x0 + (x1 - x0) * np.array([0, 0.2, 0.5, 1, 0.5, 0.2]), 0.04 * np.array([0, 1, 0.9, 0, -0.9, -1]), np.full(6, z)]) for x0, x1, z in ((-5.0, -5.6, -0.02), (-5.1, -5.5, -1.55))], navy)
    parts += painted(fin + rudder)
    # coachroof with its long windows, hatches, handrails
    roof_ = House([(1.10, 3.35, -1.55, 0.55, 1.22), (1.30, 3.05, -1.55, 0.52, 1.17), (1.50, 2.35, -1.55, 0.50, 1.10), (1.58, 2.05, -1.55, 0.46, 1.04)], 0.30, 0.10)
    parts += roof_.walls(GEL) + roof_.lid(GEL, 0.09) + roof_.glass(1.12, 1.52, 1.31, 1.46, 8, (0.08, 0.0)) + roof_.glass(1.56, 1.90, 1.31, 1.47, 6)
    for x, w in ((3.95, 0.52), (1.55, 0.46), (0.05, 0.40)):
        z = 1.36 if x > 3 else 1.695
        parts += [pillow("BoatGlass", (w, w, 0.035), 0.012, (0, 0, 0.2), 1).moved(by=(x, 0, z))] + painted([pillow("BoatHull", (w + 0.07, w + 0.07, 0.025), 0.01, (0.4, 0.4, 0.4), 1).moved(by=(x, 0, z - 0.012))])
    parts += both(tube("BoatWood", bend([(1.6, 0.52, 1.66), (1.5, 0.54, 1.73), (0.2, 0.74, 1.73), (-0.9, 0.86, 1.71), (-1.0, 0.86, 1.63)], 2), 0.016, 5, WOOD))
    # cockpit: benches and coamings standing on the deck, wheels, table
    parts += [Part("BoatWood", arr([(-1.60, 0.62, 1.185), (-6.2, 0.62, 1.175), (-6.2, -0.62, 1.175), (-1.60, -0.62, 1.185)]), np.tile((0, 0, 1.0), (4, 1)), arr([(0, 1, 2), (0, 2, 3)]).astype(int), OLD_WOOD, arr([(-1.6, 0.62), (-6.2, 0.62), (-6.2, -0.62), (-1.6, -0.62)]) + (0, 500))]
    parts += painted(both([pillow("BoatHull", (2.7, 0.52, 0.36), 0.04, GEL, 1).moved(by=(-2.95, 0.90, 1.31)), pillow("BoatHull", (3.6, 0.16, 0.56), 0.06, GEL, 1).moved(by=(-3.35, 1.22, 1.40))]))
    parts += both(cushion((2.6, 0.48, 0.07), (-2.95, 0.88, 1.525), STRIPE))
    parts += both([q for q in helm(-4.72, 0.62, 1.95, 0.40, 78)] + painted([pillow("BoatHull", (0.20, 0.26, 0.80), 0.05, GEL, 1).moved(by=(-4.55, 0.62, 1.56))]))
    parts += painted([pillow("BoatHull", (1.1, 0.12, 0.62), 0.03, GEL, 1).moved(by=(-3.0, 0, 1.48))]) + [pillow("BoatWood", (1.15, 0.34, 0.03), 0.01, WOOD, 1).moved(by=(-3.0, 0, 1.80))]
    parts += [pillow("BoatWood", (0.03, 0.62, 0.62), 0.008, (0.30, 0.17, 0.08), 1).moved(by=(-1.57, 0, 1.40))]
    # spray hood and bimini
    k = np.linspace(0, 1, 7)
    arcs = []
    for t in k:
        w, z, x = 0.98 + 0.12 * t, 1.62 + 0.72 * math.sin(t * 1.35), -0.55 - 1.15 * t
        a = np.linspace(-1, 1, 11)
        arcs.append(np.stack([x + 0.10 * a**2 * (1 - t), w * np.sign(a) * np.abs(a) ** 0.8, 1.55 + (z - 1.55) * (1 - np.abs(a) ** 4.5)], 1))
    hood = skin("BoatCanvas", arcs, STRIPE, closed=False)[0]
    hood.no = np.where((hood.no * (hood.co - (-1.6, 0, 1.2))).sum(1, keepdims=True) < 0, -hood.no, hood.no)
    hood.tri = facing(hood.co, hood.no, hood.tri)
    g = arr(arcs)[1:5, 1:-1]
    for a, b in ((0, 3), (3, 6), (6, 9)):
        pane = skin("BoatGlass", (g[:, a:b] if b < 9 else g[:, a:]) * (1, 0.94, 1) + (0.012, 0, 0.012), (0, 0, 0.2), closed=False)[0]
        pane.no = np.where((pane.no * (pane.co - (-1.6, 0, 1.2))).sum(1, keepdims=True) < 0, -pane.no, pane.no)
        pane.tri = facing(pane.co, pane.no, pane.tri)
        parts.append(pane)
    parts += [hood] + canopy(np.linspace(-2.75, -5.2, 7), lambda x: 1.12, lambda x: 2.98 - 0.05 * abs(x + 4), 0.16, STRIPE, sag=0.012) + hoop(-3.9, -2.80, 1.10, 1.62, 2.93) + hoop(-3.9, -5.15, 1.10, 1.62, 2.93) + hoop(-3.9, -3.98, 1.10, 1.62, 2.98)
    # rig
    mx = 0.75
    parts += tube("BoatMetal", [(mx, 0, 1.6), (mx, 0, 9), (mx - 0.05, 0, 17.0)], [0.10, 0.095, 0.07], 10, (0.62, 0.63, 0.64), squash=0.72)
    wire = lambda a, b, r=0.0065: tube("BoatMetal", [a, b], r, 4, (0.45, 0.46, 0.47))
    for z, w in ((6.4, 1.10), (11.2, 0.85)):
        parts += both(tube("BoatMetal", [(mx, 0, z), (mx - 0.28, w, z + 0.10)], [0.035, 0.018], 6, (0.62, 0.63, 0.64)))
    side = float(h.line(arr((0.545,)), h.sheer, 0.16)[0][1])
    foot = (mx - 0.35, side, 1.14)
    parts += both(wire(foot, (mx - 0.28, 1.10, 6.5)) + wire((mx - 0.28, 1.10, 6.5), (mx - 0.28, 0.85, 11.3)) + wire((mx - 0.28, 0.85, 11.3), (mx, 0.02, 16.4)) + wire((foot[0] + 0.25, side, 1.14), (mx, 0.04, 6.3)) + wire((mx - 0.28, 1.10, 6.5), (mx, 0.03, 11.1)) + wire((-6.3, 1.15, 1.15), (-5.2, 0.05, 4.8)))
    parts += wire((-5.2, 0, 4.8), (mx - 0.05, 0, 16.9)) + wire((mx - 0.05, 0.0, 17.0), (mx - 0.05, 0, 17.6), 0.008) + buoy(mx - 0.05, 0, 17.0, 0.045, WHITE)
    stay0, stay1 = arr((6.25, 0, 1.55)), arr((mx + 0.08, 0, 15.9))
    n = 36
    t = np.linspace(0, 1, n)[:, None]
    roll = tube("BoatCanvas", stay0 + (stay1 - stay0) * (0.035 + 0.93 * t), np.interp(t[:, 0], [0, 0.1, 0.5, 1], [0.055, 0.10, 0.085, 0.035]), 8, WHITE)
    row, col = np.divmod(np.arange(n * 8), 8)
    roll[0].col[: n * 8] = np.where((((row + col) % 8) < 2)[:, None], rgba(STRIPE, 1), rgba((0.68, 0.67, 0.62), 1))
    parts += roll + wire(stay0, stay1, 0.006) + painted([lathe("BoatHull", [(0.0, -0.05), (0.10, -0.05), (0.10, 0.05), (0, 0.05)], 12, (0.05, 0.05, 0.05), 30).moved(by=(6.20, 0, 1.66))])
    # boom with the mainsail in its bag
    boom0, boom1 = arr((mx - 0.12, 0, 2.98)), arr((-4.35, 0, 3.30))
    parts += tube("BoatMetal", [boom0, boom1], 0.072, 8, (0.62, 0.63, 0.64), squash=1.3)
    bag = []
    for t in np.linspace(0, 1, 9):
        p, high, wide = boom0 + (boom1 - boom0) * (0.02 + 0.95 * t), np.interp(t, [0, 0.1, 0.6, 1], [0.95, 0.80, 0.42, 0.22]), np.interp(t, [0, 0.1, 0.7, 1], [0.08, 0.17, 0.14, 0.09])
        a = np.linspace(0, 2 * np.pi, 10, endpoint=False)
        bag.append(np.stack([np.full(10, p[0]), wide * np.sin(a) * (1 - 0.35 * np.cos(a)), p[2] + 0.02 + high * (0.5 + 0.5 * np.cos(a)) + 0.012 * np.sin(5 * t * np.pi)], 1))
    parts += skin("BoatCanvas", bag, STRIPE) + wire(boom1 + (0.2, 0, 0.1), (mx - 0.05, 0, 16.8), 0.005) + wire((-2.3, 0, 3.1), (-1.9, 0.0, 2.40), 0.012)
    parts += both([q for x in (-1.0, -3.0) for q in wire((x, 0.10, 3.7 if x > -2 else 3.5), (mx, 0.05, 9.5), 0.004)])
    # rails, deck gear
    parts += lifeline(h, arr((0.10, 0.26, 0.40, 0.54, 0.68, 0.82)), 0.62)
    tip = h.line(arr((0.82, 0.90, 0.955)), h.sheer, 0.09)
    pulpit = np.concatenate([tip + (0, 0, 0.62), [(6.45, 0.0, 2.08)]])
    parts += both(tube("BoatMetal", bend(pulpit, 3), 0.013, 6, STEEL) + tube("BoatMetal", bend(pulpit - (0, 0, 0.30), 3), 0.010, 5, STEEL) + [q for p in tip[1:] for q in tube("BoatMetal", [p, p + (0, 0, 0.62)], 0.012, 5, STEEL)])
    parts += both(tube("BoatMetal", bend([(-5.2, 1.68, 1.75), (-6.0, 1.62, 1.75), (-6.38, 1.45, 1.75), (-6.40, 0.55, 1.75), (-6.40, 0.55, 1.15)], 3), 0.013, 6, STEEL) + tube("BoatMetal", [(-6.36, 1.5, 1.13), (-6.36, 1.5, 1.75)], 0.012, 5, STEEL))
    winch = lambda x, y, z, r=0.07: [lathe("BoatMetal", [(r, 0), (r * 0.8, 0.05), (r * 0.72, 0.10), (r * 0.95, 0.15), (r * 0.6, 0.17), (0, 0.17)], 12, STEEL, 40).moved(by=(x, y, z))]
    parts += both(winch(-3.4, 1.22, 1.68) + winch(-1.25, 0.72, 1.65, 0.055) + cleat(-5.9, 1.55, 1.15, 0, 0.26) + cleat(5.1, 0.62, 1.32, 12, 0.26) + cleat(-0.2, 1.80, 1.13, 0, 0.22))
    parts += tube("BoatMetal", bend([(6.05, 0, 1.44), (6.75, 0, 1.42), (6.80, 0, 1.30)], 2), 0.022, 6, STEEL) + both(tube("BoatMetal", [(6.72, 0.0, 1.22), (6.60, 0.16, 1.05), (6.42, 0.24, 1.10)], [0.02, 0.028, 0.008], 5, STEEL))
    parts += coil(5.3, 0.0, 1.38, 0.18, 4, ROPE) + coil(-5.6, -0.95, 1.19, 0.18, 4, BLUE_ROPE) + coil(mx + 0.4, 0.22, 1.70, 0.12, 3, BLUE_ROPE)
    for x, s in ((-4.4, 1), (-1.8, 1), (1.0, 1), (-4.4, -1), (-1.8, -1), (1.0, -1)):
        u = arr(((x + 6.5) / 13.0,))
        y = float(h.line(u, lambda q: 0 * q + 0.6, 0)[0][1])
        parts += fender(x, s * (y + 0.125), 0.92, 0.72, 0.115, WHITE, navy, (x, s * (y - 0.06), 1.72))
    parts += mooring([((-5.9, 1.55, 1.20), (-6.50, 1.62, 1.16), 0.0), ((-6.50, 1.62, 1.16), (-6.85, 1.55, -0.25), 0.0), ((-5.9, -1.55, 1.20), (-6.50, -1.62, 1.16), 0.0), ((-6.50, -1.62, 1.16), (-6.90, -1.50, -0.25), 0.0), ((5.1, 0.62, 1.36), (6.3, 0.30, 1.42), 0.0), ((6.3, 0.30, 1.42), (6.9, 0.35, -0.25), 0.0)])
    return "yacht", h, parts


def cruiser():
    """An eleven-metre motor cruiser with a flying bridge, dark windows, rails and a bathing platform."""
    plan = soft([(0, 0.90), (0.2, 0.97), (0.42, 1.0), (0.6, 0.965), (0.76, 0.80), (0.88, 0.54), (0.96, 0.24), (1.0, 0.0)], 0.06)
    sheer = soft([(0, 1.28), (0.35, 1.30), (0.6, 1.46), (0.85, 1.76), (1.0, 1.92)], 0.15)
    keel = soft([(0, -0.62), (0.4, -0.70), (0.7, -0.62), (0.88, -0.30), (1.0, 0.45)], 0.08)
    mid = soft([(0, 0.01), (0.10, 0.30), (0.26, 0.80), (0.33, 0.90), (0.45, 0.93), (0.75, 0.98), (1.0, 1.0)], 0.05)
    bow = soft([(0, 0.02), (0.2, 0.20), (0.36, 0.42), (0.6, 0.60), (0.85, 0.86), (1.0, 1.0)], 0.08)
    h = Hull("cruiser", lambda u: np.maximum(plan(u) / 0.994, 0.02), sheer, keel, [(0, mid), (0.62, mid), (0.95, bow), (1.0, bow)], (lambda v: 0.10 * (1 - v), lambda v: 0.95 * (1 - v) ** 1.2))
    us, navy, grey = ends(26), (0.012, 0.03, 0.10), (0.60, 0.60, 0.57)
    parts = shell(h, us, [(lambda u: 0.06 + 0.05 * u, 4, navy), (lambda u: 0.13 + 0.07 * u, 1, STRIPE), (lambda u: h.sheer(u) - 0.30, 5, OWN), (lambda u: h.sheer(u) - 0.24, 1, STRIPE), (None, 2, OWN)], 0)
    parts += transom(h, OWN, 0.10, navy) + port(h, 0.52, 0.62, lambda u: 0.80 + 0.5 * (u - 0.5), lambda u: 0.98 + 0.5 * (u - 0.5)) + port(h, 0.66, 0.75, lambda u: 0.90 + 0.5 * (u - 0.5), lambda u: 1.07 + 0.5 * (u - 0.5))
    parts += [deck(h, ends(16), lambda u: h.sheer(u) - 0.01, "BoatHull", grey, 0.03, 0.04)] + rail(h, 0.07, 0.06, "BoatMetal", (0.5, 0.5, 0.5), -0.005, -0.02)
    # bathing platform
    parts += painted([pillow("BoatHull", (0.75, 2.9, 0.09), 0.03, GEL, 1).moved(by=(-5.72, 0, 0.32))]) + [Part("BoatWood", arr([(-5.42, 1.36, 0.368), (-6.05, 1.36, 0.368), (-6.05, -1.36, 0.368), (-5.42, -1.36, 0.368)]), np.tile((0, 0, 1.0), (4, 1)), arr([(0, 1, 2), (0, 2, 3)]).astype(int), OLD_WOOD, arr([(1.36, -5.4), (1.36, -6.05), (-1.36, -6.05), (-1.36, -5.4)]) + (0, 500))]
    parts += [q for y in (0.95, 1.2) for q in tube("BoatMetal", bend([(-6.12, y, -0.25), (-6.14, y, 0.42), (-6.02, y, 0.50)], 2), 0.014, 6, STEEL)] + [q for z in (-0.1, 0.15) for q in tube("BoatMetal", [(-6.13, 0.95, z), (-6.13, 1.2, z)], 0.013, 5, STEEL)]
    # fore cabin, deckhouse, flying bridge
    fore = House([(1.30, 4.15, 0.6, 0.50, 1.24), (1.62, 3.95, 0.6, 0.48, 1.20), (1.86, 3.0, 0.6, 0.46, 1.12), (1.96, 2.4, 0.6, 0.42, 1.05)], 0.34, 0.14)
    house = House([(1.28, 1.85, -2.35, 1.12, 1.34), (1.85, 1.75, -2.35, 1.10, 1.33), (1.98, 1.62, -2.36, 1.08, 1.31), (2.66, 0.55, -2.42, 0.98, 1.22), (2.74, 0.40, -2.42, 0.96, 1.20)], 0.24, 0.20)
    parts += fore.walls(GEL) + fore.lid(GEL, 0.07) + fore.glass(1.18, 1.75, 1.56, 1.74, 8, (0.10, 0.05))
    parts += house.walls(GEL) + house.glass(0.02, 0.86, 2.0, 2.62, 8) + house.glass(1.08, 1.42, 2.02, 2.58, 6, (0.0, 0.0)) + house.glass(1.46, 1.90, 2.02, 2.58, 6)
    parts += [q for y in (-0.42, 0.42) for q in tube("BoatMetal", [(1.86, y, 1.99), (1.62, y + 0.10, 2.32)], 0.010, 5, DARK)]
    deck_ = House([(2.74, 0.62, -3.95, 1.06, 1.34), (2.84, 0.62, -3.98, 1.08, 1.36)], 0.26, 0.20)
    parts += deck_.walls(GEL) + deck_.lid(grey, 0.02, 0.012, 0.03) + painted([Part("BoatHull", *(lambda q: (q, np.tile((0, 0, -1.0), (len(q), 1)), facing(q, np.tile((0, 0, -1.0), (len(q), 1)), arr([(0, i, i + 1) for i in range(1, len(q) - 1)]).astype(int))))(np.concatenate([deck_.at(np.linspace(0, 3, 16), 0 * np.linspace(0, 3, 16) + 2.74), deck_.at(np.linspace(0, 3, 16), 0 * np.linspace(0, 3, 16) + 2.74)[1:-1][::-1] * (1, -1, 1)])), GEL)])
    parts += both(tube("BoatHull", bend([(-3.75, 1.24, 1.30), (-3.82, 1.25, 2.1), (-3.70, 1.24, 2.76)], 3), 0.05, 8, WHITE))
    bridge = House([(2.84, 0.10, -1.90, 0.94, 1.16), (3.20, -0.10, -1.86, 0.92, 1.18), (3.36, -0.22, -1.80, 0.88, 1.16)], 0.26, 0.20)
    inner = House([(2.86, 0.0, -1.80, 0.86, 1.08), (3.36, -0.30, -1.74, 0.80, 1.09)], 0.24, 0.20)
    rim = arr([0, 0.4, 0.8, 0.93, 1, 1.05, 1.4, 1.8, 1.95])
    parts += bridge.patch(rim[None, :], bridge.keys[:, 0][:, None], "BoatHull", GEL) + bridge.patch(rim[None, :], arr((3.35, 3.37))[:, None], "BoatHull", GEL)
    lining_ = inner.patch(rim[None, :], arr((2.86, 3.1, 3.36))[:, None], "BoatHull", grey)
    for p in lining_:
        p.no, p.tri = -p.no, p.tri[:, ::-1]
    lip = both(tube("BoatHull", (bridge.at(rim, 0 * rim + 3.36) + inner.at(rim, 0 * rim + 3.36)) / 2, 0.055, 6, GEL))
    screen = House([(3.38, -0.24, -1.8, 0.86, 1.14), (3.66, -0.48, -1.8, 0.80, 1.10)], 0.26, 0.20)
    parts += lining_ + lip + screen.patch(np.linspace(0, 1.25, 10)[None, :], np.linspace(3.38, 3.66, 3)[:, None], "BoatGlass", (0, 0, 0.2)) + both(tube("BoatMetal", screen.at(np.linspace(0, 1.25, 10), 0 * np.linspace(0, 1, 10) + 3.665), 0.012, 5, STEEL))
    parts += painted([pillow("BoatHull", (0.35, 0.75, 0.50), 0.06, GEL, 1).moved(by=(-0.42, 0.42, 3.10))]) + helm(-0.64, 0.42, 3.30, 0.19, -50) + cushion((0.48, 1.0, 0.42), (-1.15, 0.38, 3.08)) + cushion((0.10, 1.0, 0.42), (-1.40, 0.38, 3.42), turned=-8) + cushion((0.5, 1.9, 0.38), (-1.66, 0, 3.05))
    # arch with aerials, bimini, dinghy cradle left out
    arch = bend([(-2.35, 1.22, 2.86), (-2.75, 1.16, 3.65), (-2.88, 0.95, 3.98), (-2.92, 0.0, 4.06)], 3)
    parts += painted(both(beam("BoatHull", arch, 0.08, 0.26, 0.03, GEL, (1, 0, 0.25)))) + painted([lathe("BoatHull", [(0.0, -0.09), (0.24, -0.09), (0.27, -0.03), (0.27, 0.04), (0.22, 0.09), (0, 0.10)], 16, WHITE, 40).moved(by=(-2.92, 0, 4.24))])
    parts += [q for y in (-0.7, 0.7) for q in tube("BoatMetal", [(-2.9, y, 4.02), (-3.25, y, 6.0)], [0.012, 0.005], 5, WHITE)] + buoy(-2.92, 0.35, 4.08, 0.05, WHITE)
    parts += canopy(np.linspace(-0.45, -2.6, 5), lambda x: 1.05, lambda x: 4.72 - 0.05 * abs(x + 1.5), 0.14, STRIPE, sag=0.012) + hoop(-1.6, -0.5, 1.04, 3.38, 4.71) + hoop(-1.6, -2.55, 1.04, 3.38, 4.66)
    parts += both(tube("BoatMetal", bend([(-1.9, 1.20, 3.32), (-3.2, 1.28, 3.40), (-3.86, 1.24, 3.40), (-3.92, 0.9, 3.40), (-3.92, 0.0, 3.40)], 3), 0.014, 6, STEEL) + [q for x, y in ((-2.9, 1.26), (-3.88, 1.16), (-3.92, 0.4)) for q in tube("BoatMetal", [(x, y, 2.86), (x, y, 3.40)], 0.012, 5, STEEL)])
    # cockpit: glass door, bench, ladder
    parts += [pillow("BoatGlass", (0.03, 1.5, 1.22), 0.008, (0, 0, 0.2), 1).moved(by=(-2.40, 0, 1.98))] + painted(both([pillow("BoatHull", (0.05, 0.05, 1.3), 0.01, (0.5, 0.5, 0.5), 1).moved(by=(-2.42, 0.77, 1.97))]))
    parts += painted([pillow("BoatHull", (0.5, 2.5, 0.40), 0.05, GEL, 1).moved(by=(-5.05, 0, 1.48))] + both([pillow("BoatHull", (2.7, 0.14, 0.42), 0.05, GEL, 1).moved(by=(-4.0, 1.60, 1.46))])) + cushion((0.5, 2.4, 0.10), (-5.02, 0, 1.72)) + cushion((0.11, 2.4, 0.36), (-5.26, 0, 1.90))
    parts += [Part("BoatWood", arr([(-2.45, 1.45, 1.352), (-4.85, 1.45, 1.348), (-4.85, -1.45, 1.348), (-2.45, -1.45, 1.352)]), np.tile((0, 0, 1.0), (4, 1)), arr([(0, 1, 2), (0, 2, 3)]).astype(int), OLD_WOOD, arr([(-2.45, 1.45), (-4.85, 1.45), (-4.85, -1.45), (-2.45, -1.45)]) + (0, 500))]
    parts += [q for y in (-1.0, -0.65) for q in tube("BoatMetal", [(-3.3, y, 1.35), (-3.0, y, 2.86)], 0.017, 6, STEEL)] + [q for t in np.linspace(0.15, 0.9, 5) for q in tube("BoatMetal", [(-3.3 + 0.3 * t, -1.0, 1.35 + 1.51 * t), (-3.3 + 0.3 * t, -0.65, 1.35 + 1.51 * t)], 0.014, 5, STEEL)]
    # bow rail, sun bed, hatch, anchor, cleats
    top = h.line(arr((0.50, 0.60, 0.72, 0.84, 0.93)), h.sheer, 0.10)
    line = np.concatenate([top[:1] + (0, 0, 0.05), top + (0, 0, 0.68), [(5.35, 0, 2.62)]])
    parts += both(tube("BoatMetal", bend(line, 3), 0.015, 6, STEEL) + tube("BoatMetal", bend(np.concatenate([top + (0, 0, 0.36), [(5.32, 0, 2.30)]]), 2), 0.009, 5, STEEL) + [q for p in top for q in tube("BoatMetal", [p, p + (0, 0, 0.68)], 0.013, 5, STEEL)])
    parts += both(cushion((1.35, 0.62, 0.08), (1.85, 0.36, 2.03), turned=5)) + [pillow("BoatGlass", (0.5, 0.5, 0.04), 0.012, (0, 0, 0.2), 1).moved(turn("y", 8), (3.0, 0, 1.955))]
    parts += tube("BoatMetal", bend([(4.95, 0, 1.92), (5.65, 0, 1.90), (5.74, 0, 1.76)], 2), 0.03, 6, STEEL) + both(tube("BoatMetal", [(5.60, 0.0, 1.62), (5.42, 0.17, 1.42), (5.22, 0.25, 1.50)], [0.022, 0.03, 0.01], 5, STEEL)) + painted([pillow("BoatHull", (0.30, 0.20, 0.16), 0.04, (0.4, 0.4, 0.4), 1).moved(by=(4.6, 0, 1.92))])
    parts += both(cleat(-5.0, 1.62, 1.30, 0, 0.26) + cleat(4.0, 0.95, 1.80, 14, 0.26) + cleat(0.2, 1.70, 1.42, 0, 0.24)) + coil(-4.65, -1.15, 1.36, 0.17, 4, BLUE_ROPE)
    for x, s in ((-3.9, 1), (-1.4, 1), (1.0, 1), (-3.9, -1), (-1.4, -1), (1.0, -1)):
        u = arr(((x + 5.5) / 11.0,))
        y = float(h.line(u, lambda q: 0 * q + 0.7, 0)[0][1])
        parts += fender(x, s * (y + 0.13), 0.98, 0.75, 0.125, (0.02, 0.03, 0.07), navy, (x, s * (y + 0.02), float(h.sheer(u)[0]) + 0.02))
    parts += mooring([((-5.0, 1.62, 1.35), (-5.5, 1.66, 1.30), 0.0), ((-5.5, 1.66, 1.30), (-5.95, 1.72, -0.25), 0.0), ((-5.0, -1.62, 1.35), (-5.5, -1.66, 1.30), 0.0), ((-5.5, -1.66, 1.30), (-6.0, -1.74, -0.25), 0.0), ((4.0, 0.95, 1.86), (4.7, 0.62, 1.86), 0.0), ((4.7, 0.62, 1.86), (5.3, 0.75, -0.25), 0.0)])
    return "cruiser", h, parts


MODELS = {"rib": rib, "yacht": yacht, "cruiser": cruiser, "caique": caique, "varka_a": varka_a, "varka_b": varka_b}


def build(name, out):
    kind, h, parts = MODELS[name]()
    co = np.concatenate([p.co for p in parts])
    lo, hi = co.min(0), co.max(0)
    length, beam = HULL[kind][:2]
    rail_ = h.at(np.linspace(0, 1, 101), np.ones(101)) if isinstance(h, Hull) else h
    print(f"{name}: {sum(len(p.tri) for p in parts)} triangles, hull {np.ptp(rail_[:, 0]):.2f} x {2 * rail_[:, 1].max():.2f}, draft {-co[:, 2].min():.2f}, all of it {np.round(lo, 2)} to {np.round(hi, 2)}", flush=True)
    by = {}
    for p in parts:
        by[p.mat] = by.get(p.mat, 0) + len(p.tri)
    print("   ", by, flush=True)
    if abs(np.ptp(rail_[:, 0]) - length) > 0.03 or abs(2 * rail_[:, 1].max() - beam) > 0.03:
        raise SystemExit(f"{name}: the hull is not {length} x {beam}")
    kit.save(kit.to_object(name, parts, COLOURS), Path(out) / f"{name}.glb")


def main():
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    out = Path(args.pop(args.index("--out") + 1)) if "--out" in args else OUT
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for name in [a for a in args if a != "--out"] or list(MODELS):
        build(name, out)


if __name__ == "__main__":
    main()
