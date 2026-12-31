"""The outside of the home, from its own description (`detail` of its building in world.json).

Its windows that belong to rooms you can enter are holes in the wall ("cuts"): the frame, the glass
and the room behind come from the inside model (blender_home.py). Everything else is drawn here.
"""

import math

from shapely.geometry import Polygon

from . import parts
from .houses import WALLS, Style, Wall, ccw, clean, draw_wall, flat, inset, mid_balcony, mid_opening, tone
from .mesh import Chart, Dice, Frame, Mesh, standing
from .parts import paint

BLUE = "blue"
WEAR = 0.25


def on_wall(w: Wall, pos, facing) -> float | None:
    """How far along the wall a described opening sits, or nothing if it is on another one."""
    if math.cos(facing) * w.n[0] + math.sin(facing) * w.n[1] < 0.9:
        return None
    d = (pos[0] - w.a[0], pos[1] - w.a[1])
    s, out = d[0] * w.u[0] + d[1] * w.u[1], d[0] * w.n[0] + d[1] * w.n[1]
    return s if abs(out) < 0.35 and -0.2 < s < w.length + 0.2 else None


def recess(m: Mesh, w: Wall, s0, s1, z0, z1, deep, colour, floor_mat="TownMarble"):
    """The inside of a hollow behind an opening: side walls, back, ceiling and floor."""
    f, ch = w.f, w.chart
    m.face("TownStucco", f, [(s0, 0, z0), (s0, -deep, z0), (s0, -deep, z1), (s0, 0, z1)], (1, 0, 0), ch, colour)
    m.face("TownStucco", f, [(s1, 0, z0), (s1, -deep, z0), (s1, -deep, z1), (s1, 0, z1)], (-1, 0, 0), ch, colour)
    m.face("TownStucco", f, [(s0, -deep, z0), (s1, -deep, z0), (s1, -deep, z1), (s0, -deep, z1)], (0, 1, 0), ch, colour)
    m.face("TownStucco", f, [(s0, 0, z1), (s1, 0, z1), (s1, -deep, z1), (s0, -deep, z1)], (0, 0, -1), ch, colour)
    if floor_mat:
        m.face(floor_mat, f, [(s0, 0, z0), (s1, 0, z0), (s1, -deep, z0), (s0, -deep, z0)], (0, 0, 1), ch, (0.8, 0.78, 0.74, 1))


def draw_home(m: Mesh, detail: Mesh, mid: Mesh, town, b: dict, density: float):
    d, dice = b["detail"], Dice(4.2)
    ring = clean(ccw([tuple(p) for p in b["footprint"]]), 0.05)
    roof, high = d["roof"], d["parapet"]["height"]
    top = roof + high
    street = d["street"]
    white = lambda s, z: tone(WALLS["white"], z, street, top, WEAR)
    grey = lambda s, z: tone(WALLS["grey_white"], z, street, top, 0.6)
    walls = [Wall(town, b, a, c, top, density) for a, c in zip(ring, ring[1:] + ring[:1])]
    style = Style(b, Dice(1))
    style.joinery, style.shade, style.window_kind, style.rail, style.rail_style = BLUE, 1.1, "louvre", "white", "bars"
    ends = lambda q: {tuple(round(v, 1) for v in e) for e in q}
    plain = [ends(e) for e in d["plain"]]
    for w in walls:
        smooth = ends([w.a, w.c]) in plain
        colour = white if smooth else grey
        openings, fill = [], []
        for c in d["cuts"]:
            q = sorted((e[0] - w.a[0]) * w.u[0] + (e[1] - w.a[1]) * w.u[1] for e in c["ends"])
            off = max(abs((e[0] - w.a[0]) * w.n[0] + (e[1] - w.a[1]) * w.n[1]) for e in c["ends"])
            if off < 0.3 and q[0] > -0.1 and q[1] < w.length + 0.1:
                openings.append({"s": (q[0], q[1]), "z": tuple(c["z"]), "depth": 0.03, "kind": "cut"})
        for o in d["openings"]:
            if o["z"] > roof - 0.5:
                continue
            s = on_wall(w, o["pos"], o["facing"])
            if s is None:
                continue
            half = o["width"] / 2
            if o["kind"] == "Window":
                q = {"s": (s - half, s + half), "z": (o["z"], o["z"] + o["height"]), "depth": 0.16, "kind": "window", "seed": dice()}
                openings.append(q)
                fill.append(q)
            elif o["kind"] == "Entrance":
                openings.append({"s": (12.45 - 6.95, 12.45 - 5.6), "z": (street - 0.4, 5.42), "depth": 0.0, "kind": "passage", "bare": True})
            elif o["kind"] == "Veranda":
                openings.append({"s": (s - half, s + half), "z": (street + o["sill"], street + o["height"]), "depth": 0.0, "kind": "veranda", "bare": True})
                veranda(m, detail, w, s, o, street, white)
        for q in d["balconies"]:
            s = on_wall(w, q["pos"], q["facing"])
            if s is None:
                continue
            if not q["open"]:
                x = s + q["door"]
                o = {"s": (x - 0.6, x + 0.6), "z": (q["z"] + 0.02, q["z"] + 2.2), "depth": 0.18, "kind": "balcony", "seed": dice()}
                openings.append(o)
                fill.append(o)
            balcony(m, detail, w, s, q, white)
            mid_balcony(mid, w, max(0.03, s - q["width"] / 2), min(w.length, s + q["width"] / 2), q["z"], q["depth"], white(0, q["z"]), style)
        draw_wall(m, w, openings, colour, mat="TownStucco" if smooth else "TownRender", bottom=max(w.low, 0.5))
        for o in fill:
            window(detail, w, o, dice)
            mid_opening(mid, w, o, style, Dice(o["seed"] * 97))
        if w is walls[0]:
            entrance(detail, w, street, dice)
    for p in d["downpipes"]:
        for w in walls:
            s = on_wall(w, p["pos"], p["facing"])
            if s is not None:
                parts.downpipe(detail, w.f, s, street + 0.3, roof - 0.1, w.chart, paint("white", 0.5))
    lean_to(m, detail, d["lean_to"], density)
    terrace(m, detail, b, d, ring, roof, top, density, dice)


def window(m: Mesh, w: Wall, o, dice):
    (s0, s1), (z0, z1), f, ch = o["s"], o["z"], w.f, w.chart
    if o["kind"] == "balcony":
        m.box("TownMarble", f, (s0, -o["depth"], z0 - 0.02), (s1, 0.01, z0 + 0.012), ch, (0.86, 0.85, 0.82, 1), "yz")
        parts.casement(m, f, s0, s1, z0 + 0.012, z1, -0.13, ch, paint("white", 0.35), o["seed"], 0.7, 2, 0.36)
    else:
        m.box("TownMarble", f, (s0 - 0.05, -o["depth"], z0 - 0.03), (s1 + 0.05, 0.045, z0 + 0.004), ch, (0.88, 0.87, 0.84, 1), "y")
        parts.casement(m, f, s0, s1, z0 + 0.004, z1, -0.12, ch, paint("white", 0.35), o["seed"], 0.8, 1 if s1 - s0 < 0.8 else 2)
    parts.shutters(m, f, s0, s1, z0 + 0.012, z1, o["depth"], ch, paint(BLUE, 0.42, 1.1), dice, True, True, (0.75, 0.75))


def entrance(m: Mesh, w: Wall, street, dice):
    """What stands by the street door: a meter box, a lamp over the passage, a number plate."""
    s0, s1 = 12.45 - 6.95, 12.45 - 5.6
    parts.meter_box(m, w.f, s1 + 0.42, street + 1.3, w.chart, 0.4)
    parts.meter_box(m, w.f, s1 + 0.80, street + 1.3, w.chart, 0.8)
    parts.wall_lamp(m, w.f, (s0 + s1) / 2, 5.42 + 0.2, w.chart)
    m.box("TownPaint", w.f, (s0 - 0.36, 0, street + 1.75), (s0 - 0.16, 0.012, street + 1.91), w.chart, paint("blue", 0.25), "y")


def veranda(m: Mesh, detail: Mesh, w: Wall, s, o, street, white):
    """A sunken sitting place behind an opening in the street wall, with an arched head, a tiled
    floor and somebody's washing."""
    half, deep = o["width"] / 2, o["depth"]
    left, right = s + o["inner"][0], s + o["inner"][1]
    floor, sill, head = street + o["floor"], street + o["sill"], street + o["height"]
    ceiling = head + 0.12
    f, ch = w.f, w.chart
    recess(m, w, max(0.2, left), right, floor, ceiling, deep, white(0, floor + 1), "TownTiles")
    # The wall's inner face, seen from the street through the opening only as its thickness.
    for x, n in ((s - half, 1), (s + half, -1)):
        m.face("TownStucco", f, [(x, 0, sill), (x, -0.2, sill), (x, -0.2, head), (x, 0, head)], (n, 0, 0), ch, white(0, sill))
    m.box("TownMarble", f, (s - half - 0.03, -0.23, sill - 0.03), (s + half + 0.03, 0.03, sill + 0.005), ch, (0.88, 0.87, 0.84, 1))
    # The arch: two spandrels that round the corners of the opening.
    r = 0.55
    for side in (-1, 1):
        cx = s + side * (half - r)
        arc = [(cx + side * r * math.sin(a), head - r + r * math.cos(a)) for a in (k * math.pi / 2 / 8 for k in range(9))]
        for (x0, z0), (x1, z1) in zip(arc, arc[1:]):
            corner = (s + side * half, head)
            for y, n in ((0.0, 1), (-0.2, -1)):
                m.face("TownStucco", f, [(x0, y, z0), (x1, y, z1), (corner[0], y, corner[1])], (0, n, 0), ch, white(0, head))
            m.face("TownStucco", f, [(x0, 0, z0), (x1, 0, z1), (x1, -0.2, z1), (x0, -0.2, z0)], (-side * 0.7, 0, -0.7), ch, white(0, head))
    # A door at the back and washing on a line.
    parts.casement(detail, f, s - 0.45, s + 0.45, floor + 0.02, floor + 2.02, -deep + 0.06, ch, paint("white", 0.4), 0.33, 0.8, 2, 0.4)
    line = [f.p(left + 0.1 + (right - left - 0.2) * k / 8, -0.45, head - 0.32 - 0.05 * math.sin(math.pi * k / 8)) for k in range(9)]
    detail.tube("TownPaint", line, 0.003, 3, ch, paint("white", 0.6))
    cloths = [((0.16, 0.24, 0.36), 0.34, 0.5), ((0.72, 0.70, 0.66), 0.42, 0.62), ((0.42, 0.10, 0.09), 0.22, 0.34), ((0.74, 0.72, 0.68), 0.30, 0.46)]
    x = s - half + 0.15
    for (col, wide, long) in cloths:
        z = head - 0.36
        for side in (1, -1):
            for k in range(4):
                x0, x1 = x + wide * k / 4, x + wide * (k + 1) / 4
                bulge = lambda q: -0.45 + 0.018 * math.sin(q * 25)
                detail.face("TownFabric", f, [(x0, bulge(x0) + 0.002 * side, z - long), (x1, bulge(x1) + 0.002 * side, z - long), (x1, -0.45 + 0.002 * side, z), (x0, -0.45 + 0.002 * side, z)], (0, side, 0), ch, (*col, 1))
        x += wide + 0.05


def balcony(m: Mesh, detail: Mesh, w: Wall, s, q, white):
    """A concrete slab with a blue railing under a concrete canopy; one has a canvas awning and a
    broken roller blind."""
    s0, s1, z = s - q["width"] / 2, s + q["width"] / 2, q["z"]
    s0, s1 = max(0.03, s0), min(w.length - 0.03 if not q["open"] else w.length, s1)
    parts.balcony(detail, w.f, s0, s1, z, q["depth"], w.chart, white(0, z), paint("white", 0.35), "bars", True, 0.2)
    if q["canopy"]:
        c = z + 2.62
        m.box("TownStucco", w.f, (s0, 0, c), (s1, q["depth"] + 0.05, c + 0.14), w.chart, white(0, c), "y")
    if q["awning"]:
        parts.awning(detail, w.f, s0 + 0.05, s1 - 0.05, z + 2.55, q["depth"] + 0.15, w.chart, (0.66, 0.60, 0.47, 1.0), None)
    if q["blind"]:
        cane = paint("beige", 0.7, 0.9)
        y = q["depth"] - 0.12
        for k in range(26):
            a, c = z + 2.5 - k * 0.04, z + 2.5 - k * 0.04
            tilt = 0.10 * (k / 26) ** 1.5
            detail.face("TownPaint", w.f, [(s0 + 0.15, y, a - 0.036 - tilt * 0.3), (s0 + 1.25, y + 0.02, c - 0.036 - tilt * 4), (s0 + 1.25, y + 0.02, c - tilt * 4), (s0 + 0.15, y, a - tilt * 0.3)], (0, 1, 0), w.chart, cane)
            detail.face("TownPaint", w.f, [(s0 + 0.15, y - 0.004, a - 0.036 - tilt * 0.3), (s0 + 1.25, y + 0.016, c - 0.036 - tilt * 4), (s0 + 1.25, y + 0.016, c - tilt * 4), (s0 + 0.15, y - 0.004, a - tilt * 0.3)], (0, -1, 0), w.chart, cane)


def lean_to(m: Mesh, detail: Mesh, q, density):
    """The timber and reed roof over the yard by the house's south corner."""
    ring = [tuple(p) for p in q["ring"]]
    wood = (0.55, 0.50, 0.44, 1)
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    chart = Chart((min(xs), min(ys), 0), (1, 0, 0), (0, 1, 0), max(xs) - min(xs), max(ys) - min(ys), density)
    under = Chart((min(xs), min(ys), 0), (1, 0, 0), (0, 1, 0), max(xs) - min(xs), max(ys) - min(ys), density * 0.6)
    a, b, c = (tuple(ring[0][k] - ring[1][k] for k in range(3)), tuple(ring[2][k] - ring[1][k] for k in range(3)), None)
    n = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    r = math.sqrt(sum(v * v for v in n))
    n = tuple(v / r * (1 if n[2] > 0 else -1) for v in n)
    u = (ring[1][0] - ring[2][0], ring[1][1] - ring[2][1])
    k = math.hypot(*u)
    u = (u[0] / k, u[1] / k)
    uv = [((p[0] - ring[2][0]) * u[0] + (p[1] - ring[2][1]) * u[1], -(p[0] - ring[2][0]) * u[1] + (p[1] - ring[2][1]) * u[0]) for p in ring]
    f = Frame((0, 0, 0))
    m.face("TownReed", f, [(p[0], p[1], p[2] + 0.09) for p in ring], n, chart, (1, 1, 1, 1), uv)
    m.face("TownReed", f, [(p[0], p[1], p[2] + 0.05) for p in ring], tuple(-v for v in n), under, (0.9, 0.9, 0.9, 1), uv)
    beam = lambda p, q_, r_: detail.tube("TownWood", [p, q_], r_, 6, under, wood, caps=True)
    for a, c in q["rafters"]:
        beam(tuple(a), tuple(c), 0.045)
    for a, c in ((ring[3], ring[2]), (ring[0], ring[1])):
        beam((a[0], a[1], a[2] - 0.05), (c[0], c[1], c[2] - 0.05), 0.055)
    for p in q["posts"]:
        beam((p[0], p[1], q["z"] - 0.3), tuple(p), 0.06)


def terrace(m: Mesh, detail: Mesh, b, d, ring, roof, top, density, dice):
    """The roof: tiles and screed inside a parapet, the studio and the stair head, and the things
    people keep up there."""
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    lie = Frame((0, 0, 0))
    chart = Chart((min(xs), min(ys), 0), (1, 0, 0), (0, 1, 0), max(xs) - min(xs), max(ys) - min(ys), density * 1.2)
    t = d["parapet"]["thickness"]
    inner = inset(ring, t)
    rooms = [p for p in b["parts"] if p["kind"] == "Rooftop" and p["top"] < 12]
    chimneys = [p for p in b["parts"] if p["kind"] == "Rooftop" and p["top"] > 12] + [p for p in rooms if Polygon(p["footprint"]).area < 0.6]
    rooms = [p for p in rooms if Polygon(p["footprint"]).area > 0.6]
    from shapely.ops import unary_union
    taken = unary_union([Polygon(p["footprint"]) for p in rooms])
    # The stairs come up through a hole under the stair head (house frame x 5.75..7.9, y 5..9).
    o, ux, uy = (396.63, 166.85), (-0.690456651474819, 0.723373770905595), (0.723373770905595, 0.690456651474819)
    at = lambda x, y: (o[0] + ux[0] * x + uy[0] * y, o[1] + ux[1] * x + uy[1] * y)
    head = Polygon([at(5.65, 4.85), at(8.0, 4.85), at(8.0, 9.17), at(5.65, 9.17)])
    tiled, deck = Polygon(d["tiled"]), Polygon(inner)
    flat(m, "TownTiles", tiled.intersection(deck).difference(taken).difference(head), roof, chart, (0.93, 0.90, 0.85, 1))
    flat(m, "TownRoof", deck.difference(tiled).difference(taken).difference(head), roof, chart, tone(2, roof, d["street"], top, 0.7))
    colour = lambda z, wear=WEAR: tone(WALLS["white"], z, d["street"], top, wear)
    for k in range(len(ring)):
        j = (k + 1) % len(ring)
        a, c, p, q = ring[k], ring[j], inner[k], inner[j]
        m.face("TownStucco", lie, [(*a, top), (*c, top), (*q, top), (*p, top)], (0, 0, 1), chart, colour(top))
        nx, ny = -(c[1] - a[1]), c[0] - a[0]
        r = math.hypot(nx, ny)
        n = math.dist(p, q)
        side = Chart((*p, roof), ((q[0] - p[0]) / n, (q[1] - p[1]) / n, 0), (0, 0, 1), n, top - roof, density)
        m.face("TownStucco", lie, [(*p, roof), (*q, roof), (*q, top), (*p, top)], (nx / r, ny / r, 0), side, [colour(roof), colour(roof), colour(top), colour(top)], [(0, 0), (n, 0), (n, top - roof), (0, top - roof)])
    # The studio (and the stair head, which belongs to the inside model but needs its outside here).
    boxes = [(ccw([tuple(p) for p in q["footprint"]]), q["top"]) for q in rooms if Polygon(q["footprint"]).area > 5] + [(ccw(list(head.exterior.coords)[:-1]), 11.92)]
    studio = boxes[0]
    for box, high in boxes[:1] if head.intersection(Polygon(studio[0])).area > 5 else boxes:
        for a, c in zip(box, box[1:] + box[:1]):
            w = Wall.__new__(Wall)
            n = math.dist(a, c)
            w.a, w.c, w.length, w.u = a, c, n, ((c[0] - a[0]) / n, (c[1] - a[1]) / n)
            w.n = (w.u[1], -w.u[0])
            w.f = Frame((*a, 0.0), (*w.u, 0), (*w.n, 0))
            w.ground, w.low, w.top, w.steps, w.hidden, w.close = [roof, roof], roof, high, [0.1], [-99], [-99]
            w.chart = Chart((*a, roof), (*w.u, 0), (0, 0, 1), n, high - roof, density)
            holes = []
            for q in d["openings"]:
                s = on_wall(w, q["pos"], q["facing"]) if q["z"] > roof - 0.5 else None
                if s is not None:
                    holes.append({"s": (max(0.06, s - q["width"] / 2), min(n - 0.06, s + q["width"] / 2)), "z": (q["z"] + (1.0 if q["kind"] == "Window" else 0.04), q["z"] + (1.0 if q["kind"] == "Window" else 0.0) + q["height"]), "depth": 0.12, "kind": q["kind"], "seed": dice()})
            draw_wall(m, w, holes, lambda s, z: colour(z), bottom=roof)
            for h in holes:
                (s0, s1), (z0, z1) = h["s"], h["z"]
                if h["kind"] == "Door":
                    parts.panel_door(detail, w.f, s0, s1, z0, z1, -0.06, w.chart, paint(BLUE, 0.42, 1.1), True, h["seed"])
                else:
                    parts.casement(detail, w.f, s0, s1, z0, z1, -0.09, w.chart, paint("white", 0.35), h["seed"], 0.6, 2)
                    parts.shutters(detail, w.f, s0, s1, z0, z1, 0.12, w.chart, paint(BLUE, 0.42, 1.1), dice, True, True, (0.3, 0.3))
        flat(m, "TownRoof", Polygon(box), high, Chart((min(p[0] for p in box), min(p[1] for p in box), 0), (1, 0, 0), (0, 1, 0), 5.5, 5.5, density * 0.5), tone(0, high, roof, high, 0.5))
    for q in chimneys:
        x, y = Polygon(q["footprint"]).centroid.coords[0]
        base = 11.92 if q["top"] > 12 else roof
        parts.chimney(detail, standing(x, y, base, -0.7684), q["top"] - base - 0.19, chart, colour(q["top"]))
    for i in d["items"]:
        f = standing(*i["pos"], i["z"], i["turn"])
        if i["kind"] == "Antenna":
            parts.antenna(detail, f, i["height"], chart, dice())
        elif i["kind"] == "AirCon":
            parts.aircon(detail, f, chart, 0.3)
        elif i["kind"] == "Lamp":
            parts.wall_lamp(detail, f, 0, 0, chart)
    parts.solar_heater(detail, standing(391.6, 176.6, roof, -0.7684 + math.pi / 4 * 0), chart, 0.8)
