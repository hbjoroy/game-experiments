"""The pieces of a house front and of a roof: windows, shutters, doors, balconies, heaters, dishes.

Every function draws into a `Mesh` in a local frame. On walls the frame has x along the wall, y
out of it and z up, so "in" is negative y. Materials (godot/materials/Town*.tres):

  TownStucco, TownRender, TownRoof, TownConcrete   colour rgba = palette index / 16, metres above
                                                   the street / 12, metres below the top / 6, wear
  TownPaint      any painted, plastic or metal thing: colour rgb is its colour, alpha its roughness
  TownGlass      windows with a made-up room behind: colour = seed, width / 4, height / 4, curtain
  TownMarble, TownTiles, TownWood, TownFabric, TownReed, TownSheet   colour rgb tints
"""

import math

from .mesh import Dice, Frame, Mesh

# Linear colours of painted things.
PAINT = {
    "white": (0.78, 0.78, 0.76), "cream": (0.68, 0.61, 0.47), "blue": (0.022, 0.095, 0.29), "sky": (0.10, 0.27, 0.44),
    "navy": (0.012, 0.03, 0.085), "turquoise": (0.05, 0.27, 0.29), "green": (0.025, 0.11, 0.06), "olive": (0.13, 0.15, 0.08),
    "red": (0.20, 0.022, 0.018), "brown": (0.085, 0.036, 0.016), "oak": (0.27, 0.13, 0.05), "grey": (0.30, 0.31, 0.31),
    "dark": (0.03, 0.032, 0.035), "black": (0.010, 0.010, 0.011), "steel": (0.48, 0.49, 0.49), "zinc": (0.36, 0.37, 0.38),
    "beige": (0.52, 0.44, 0.31), "ochre": (0.42, 0.21, 0.045), "yellow": (0.62, 0.36, 0.03), "copper": (0.35, 0.13, 0.06),
}


def paint(name: str, rough: float = 0.45, shade: float = 1.0) -> tuple:
    r, g, b = PAINT[name]
    return (r * shade, g * shade, b * shade, rough)


def frame_bars(m: Mesh, f: Frame, x0, x1, z0, z1, y0, y1, w, chart, col):
    """A rectangular frame of bars `w` wide between y0 and y1, without the sides nobody sees: its
    back and its outside, which sit in the wall."""
    m.box("TownPaint", f, (x0, y0, z0), (x0 + w, y1, z1), chart, col, "xyzZ")
    m.box("TownPaint", f, (x1 - w, y0, z0), (x1, y1, z1), chart, col, "XyzZ")
    m.box("TownPaint", f, (x0 + w, y0, z1 - w), (x1 - w, y1, z1), chart, col, "xXyZ")
    m.box("TownPaint", f, (x0 + w, y0, z0), (x1 - w, y1, z0 + w), chart, col, "xXyz")


def glass(m: Mesh, f: Frame, x0, x1, z0, z1, y, chart, seed, curtain):
    """A pane that pretends there is a room behind it (glass.gdshader): UV runs over the opening."""
    col = (seed, min((x1 - x0) / 4, 1.0), min((z1 - z0) / 4, 1.0), curtain)
    m.face("TownGlass", f, [(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)], (0, 1, 0), chart, col, [(0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0)])


def casement(m: Mesh, f: Frame, x0, x1, z0, z1, y, chart, col, seed, curtain, leaves=2, transom=None):
    """A glazed window or door: an outer frame, then `leaves` sashes with their own bars."""
    frame_bars(m, f, x0, x1, z0, z1, y - 0.05, y + 0.012, 0.045, chart, col)
    a, b, c, d = x0 + 0.045, x1 - 0.045, z0 + 0.045, z1 - 0.045
    glass(m, f, a, b, c, d, y - 0.03, chart, seed, curtain)
    step = (b - a) / leaves
    for k in range(leaves):
        frame_bars(m, f, a + k * step, a + (k + 1) * step, c, d, y - 0.045, y, 0.05, chart, col)
        if transom:
            z = c + (d - c) * transom
            m.box("TownPaint", f, (a + k * step + 0.05, y - 0.04, z - 0.02), (a + (k + 1) * step - 0.05, y - 0.005, z + 0.02), chart, col, "xXy")


def shutter_leaf(m: Mesh, f: Frame, w, h, chart, col, fine=True, louvred=True):
    """One leaf, hinged at x = 0, lying in the plane y = 0..0.035 with its face towards +y."""
    if not fine:
        m.box("TownPaint", f, (0, 0, 0), (w, 0.035, h), chart, col)
        return
    side, rail = 0.05, 0.075
    m.box("TownPaint", f, (0, 0, 0), (side, 0.035, h), chart, col)
    m.box("TownPaint", f, (w - side, 0, 0), (w, 0.035, h), chart, col)
    middles = [h * 0.42] if h > 1.6 else []
    rails = [0.0, *[z - rail / 2 for z in middles], h - rail]
    for z in rails:
        m.box("TownPaint", f, (side, 0.0, z), (w - side, 0.035, z + rail), chart, col, "xX")
    for low, high in zip(rails, rails[1:]):
        z0, z1 = low + rail, high
        if louvred:
            n = max(2, round((z1 - z0) / 0.042))
            step = (z1 - z0) / n
            for k in range(n):
                z = z0 + k * step
                a, b = (z + 0.004, 0.032), (z + step + 0.006, 0.006)
                m.face("TownPaint", f, [(side, a[1], a[0]), (w - side, a[1], a[0]), (w - side, b[1], b[0]), (side, b[1], b[0])], (0, 0.8, 0.6), chart, col)
                m.face("TownPaint", f, [(side, a[1], a[0] - 0.007), (w - side, a[1], a[0] - 0.007), (w - side, a[1], a[0]), (side, a[1], a[0])], (0, 1, 0), chart, col)
            m.face("TownPaint", f, [(side, 0.003, z0), (w - side, 0.003, z0), (w - side, 0.003, z1), (side, 0.003, z1)], (0, -1, 0), chart, col)
        else:
            n = max(2, round((w - 2 * side) / 0.1))
            step = (w - 2 * side) / n
            for k in range(n):
                m.box("TownPaint", f, (side + k * step + 0.003, 0.006, z0), (side + (k + 1) * step - 0.003, 0.024, z1), chart, col, "zZ")


def shutters(m: Mesh, f: Frame, x0, x1, z0, z1, depth, chart, col, dice: Dice, fine, louvred, room):
    """A pair of leaves: folded back on the wall, closed in the opening, or ajar. `room` is the free
    wall to the left and right."""
    w, h = (x1 - x0) / 2, z1 - z0 - 0.02
    how = dice()
    for side in (-1, 1):
        hinge = x0 if side < 0 else x1
        space = room[0] if side < 0 else room[1]
        if how < 0.58 and space > w + 0.05:  # folded back against the wall
            angle = math.pi - dice(0.02, 0.10)
        elif how < 0.88:
            angle = 0.0
        else:
            angle = dice(0.5, 1.3)
        # Seen from above: the leaf's own x runs from its hinge, its detailed face looks outwards.
        folded = 1 if angle > math.pi / 2 else -1
        along = f.v(-side * math.cos(angle), math.sin(angle), 0)
        out = f.v(-side * folded * math.sin(angle), -folded * math.cos(angle), 0)
        leaf = Frame(f.p(hinge, 0.028 if angle else -0.036, z0 + 0.01), along, out, f.z)
        shutter_leaf(m, leaf, w - 0.004, h, chart, col, fine, louvred)


def roller(m: Mesh, f: Frame, x0, x1, z0, z1, y, chart, col, down, fine):
    """An aluminium roller shutter let down over the fraction `down` of the opening."""
    m.box("TownPaint", f, (x0, y - 0.12, z1 - 0.17), (x1, y + 0.03, z1), chart, col)
    for x in (x0, x1 - 0.03):
        m.box("TownPaint", f, (x, y, z0), (x + 0.03, y + 0.025, z1 - 0.17), chart, col)
    low = z1 - 0.17 - (z1 - 0.17 - z0) * down
    n = max(1, round((z1 - 0.17 - low) / 0.045)) if fine else 1
    step = (z1 - 0.17 - low) / n
    for k in range(n):
        z = low + k * step
        m.face("TownPaint", f, [(x0 + 0.02, y + 0.016, z + 0.004), (x1 - 0.02, y + 0.016, z + 0.004), (x1 - 0.02, y + 0.008, z + step), (x0 + 0.02, y + 0.008, z + step)], (0, 1, 0.1), chart, col)
        if fine:
            m.face("TownPaint", f, [(x0 + 0.02, y + 0.006, z), (x1 - 0.02, y + 0.006, z), (x1 - 0.02, y + 0.016, z + 0.004), (x0 + 0.02, y + 0.016, z + 0.004)], (0, 0.4, -1), chart, col)
    m.box("TownPaint", f, (x0 + 0.02, y, low - 0.03), (x1 - 0.02, y + 0.022, low), chart, col)


def panel_door(m: Mesh, f: Frame, x0, x1, z0, z1, y, chart, col, light=False, seed=0.5):
    """A wooden door with raised panels, a handle, and perhaps a glazed upper part."""
    frame_bars(m, f, x0, x1, z0 - 0.05, z1, y - 0.05, y + 0.015, 0.06, chart, col)
    a, b, d = x0 + 0.06, x1 - 0.06, z1 - 0.06
    m.box("TownPaint", f, (a, y - 0.05, z0), (b, y - 0.012, d), chart, col, "xXyzZ")
    w = b - a
    rows = [(0.12, 0.75), (0.87, 1.05), (1.17, d - z0 - 0.12)]
    for k, (lo, hi) in enumerate(rows):
        for q0, q1 in ((0.12, w / 2 - 0.05), (w / 2 + 0.05, w - 0.12)):
            if k == 2 and light:
                glass(m, f, a + q0, a + q1, z0 + lo, z0 + hi, y - 0.008, chart, seed, 0.9)
            else:
                m.box("TownPaint", f, (a + q0, y - 0.012, z0 + lo), (a + q1, y + 0.004, z0 + hi), chart, col, "y")
                m.box("TownPaint", f, (a + q0 + 0.035, y + 0.004, z0 + lo + 0.035), (a + q1 - 0.035, y + 0.010, z0 + hi - 0.035), chart, col, "y")
    steel = paint("steel", 0.25)
    m.box("TownPaint", f, (b - 0.09, y - 0.012, z0 + 0.98), (b - 0.05, y, z0 + 1.16), chart, steel)
    m.box("TownPaint", f, (b - 0.19, y + 0.03, z0 + 1.06), (b - 0.06, y + 0.048, z0 + 1.082), chart, steel)


def railing(m: Mesh, a, c, z, height, chart, col, style="bars", fine=True):
    """A metal railing from a to c (world x, y) standing at z."""
    dx, dy = c[0] - a[0], c[1] - a[1]
    n = math.hypot(dx, dy)
    if n < 0.05:
        return
    f = Frame((a[0], a[1], z), (dx / n, dy / n, 0), (-dy / n, dx / n, 0))
    m.box("TownPaint", f, (0, -0.022, height - 0.03), (n, 0.022, height), chart, col)
    posts = max(1, round(n / 1.3))
    for k in range(posts + 1):
        x = n * k / posts
        m.box("TownPaint", f, (x - 0.015, -0.015, 0), (x + 0.015, 0.015, height - 0.03), chart, col, "zZ")
    if style == "tubes":
        for k in range(1, 6):
            q = height * k / 6.3
            m.box("TownPaint", f, (0, -0.009, q - 0.009), (n, 0.009, q + 0.009), chart, col, "xX")
        return
    m.box("TownPaint", f, (0, -0.012, 0.09), (n, 0.012, 0.115), chart, col, "xX")
    if not fine:
        return
    bars = max(1, round(n / 0.115))
    for k in range(1, bars):
        x = n * k / bars
        m.box("TownPaint", f, (x - 0.007, -0.007, 0.115), (x + 0.007, 0.007, height - 0.03), chart, col, "zZ")


def balcony(m: Mesh, f: Frame, x0, x1, z, deep, chart, slab_col, rail_col, style, fine, seed):
    """A cantilevered slab with a drip edge, tiles on top and a railing on its three free sides."""
    t = 0.16
    m.box("TownStucco", f, (x0, 0, z - t), (x1, deep, z - 0.012), chart, slab_col, "yZ")
    m.box("TownMarble", f, (x0 - 0.012, 0, z - 0.012), (x1 + 0.012, deep + 0.015, z + 0.012), chart, (0.86, 0.84, 0.80, 1.0), "y")
    h = 1.0
    p0, p1, p2, p3 = (f.p(x, y, 0)[:2] for x, y in ((x0 + 0.04, 0.02), (x0 + 0.04, deep - 0.05), (x1 - 0.04, deep - 0.05), (x1 - 0.04, 0.02)))
    if style == "solid":
        for lo, hi in (((x0, 0, z), (x0 + 0.1, deep, z + 0.85)), ((x1 - 0.1, 0, z), (x1, deep, z + 0.85)), ((x0 + 0.1, deep - 0.1, z), (x1 - 0.1, deep, z + 0.85))):
            m.box("TownStucco", f, lo, hi, chart, slab_col, "zZ")
        for lo, hi in (((x0 - 0.02, 0, z + 0.85), (x0 + 0.12, deep + 0.02, z + 0.89)), ((x1 - 0.12, 0, z + 0.85), (x1 + 0.02, deep + 0.02, z + 0.89)), ((x0 + 0.12, deep - 0.12, z + 0.85), (x1 - 0.12, deep + 0.02, z + 0.89))):
            m.box("TownMarble", f, lo, hi, chart, (0.9, 0.88, 0.85, 1.0))
        return
    for a, c in ((p0, p1), (p1, p2), (p2, p3)):
        railing(m, a, c, z + 0.012, h, chart, rail_col, style, fine)


def awning(m: Mesh, f: Frame, x0, x1, z, deep, chart, col, stripe=None):
    """A canvas awning let out from the wall at height z, with arms and a scalloped valance."""
    drop = deep * 0.34
    n = max(1, round((x1 - x0) / 0.22))
    step = (x1 - x0) / n
    colour = lambda k: stripe if stripe and k % 2 else col
    for k in range(n):
        a, b = x0 + k * step, x0 + (k + 1) * step
        sag = [0.0, -0.015, -0.02, 0.0]
        for q in range(3):
            y0, y1 = deep * q / 3, deep * (q + 1) / 3
            z0, z1 = z - drop * q / 3 + sag[q], z - drop * (q + 1) / 3 + sag[q + 1]
            for up in (1, -1):
                m.face("TownFabric", f, [(a, y0, z0 + 0.002 * up), (b, y0, z0 + 0.002 * up), (b, y1, z1 + 0.002 * up), (a, y1, z1 + 0.002 * up)], (0, 0.3 * up, up), chart, colour(k))
        zf = z - drop
        for out in (1, -1):
            pts = [(a, deep, zf), (b, deep, zf), (b, deep, zf - 0.16), ((a + b) / 2 + step * 0.25, deep, zf - 0.205), ((a + b) / 2 - step * 0.25, deep, zf - 0.205), (a, deep, zf - 0.16)]
            m.face("TownFabric", f, [(p[0], p[1] + 0.002 * out, p[2]) for p in pts], (0, out, 0), chart, colour(k))
    white = paint("white", 0.4)
    m.box("TownPaint", f, (x0, 0.0, z - 0.03), (x1, 0.09, z + 0.07), chart, white)
    m.box("TownPaint", f, (x0, deep - 0.03, z - drop - 0.03), (x1, deep, z - drop - 0.003), chart, white)
    for x in (x0 + 0.12, x1 - 0.12):
        m.tube("TownPaint", [f.p(x, 0.03, z - 0.45), f.p(x, deep - 0.02, z - drop - 0.02)], 0.013, 5, chart, white)


def aircon(m: Mesh, f: Frame, chart, seed):
    """An outdoor unit on brackets, its front towards +y, centred on x, its foot at z = 0."""
    body = paint("white", 0.5, 0.92 - 0.12 * seed)
    m.box("TownPaint", f, (-0.40, 0.10, 0), (0.40, 0.40, 0.56), chart, body)
    dark = paint("dark", 0.6)
    cx, cz, r = -0.10, 0.28, 0.235
    ring = [(cx + r * math.cos(2 * math.pi * k / 20), 0.404, cz + r * math.sin(2 * math.pi * k / 20)) for k in range(20)]
    m.face("TownPaint", f, ring, (0, 1, 0), chart, dark)
    at = lambda q, k, n: (cx + q * math.cos(2 * math.pi * k / n), 0.412, cz + q * math.sin(2 * math.pi * k / n))
    for q in (0.09, 0.15, 0.21):  # the fan's guard: flat rings and spokes
        for k in range(12):
            m.face("TownPaint", f, [at(q - 0.004, k, 12), at(q + 0.004, k, 12), at(q + 0.004, k + 1, 12), at(q - 0.004, k + 1, 12)], (0, 1, 0), chart, body)
    for k in range(4):
        a = math.pi * k / 4
        dx, dz = math.sin(a) * 0.004, math.cos(a) * 0.004
        m.face("TownPaint", f, [(cx - r * math.cos(a) - dx, 0.41, cz - r * math.sin(a) + dz), (cx - r * math.cos(a) + dx, 0.41, cz - r * math.sin(a) - dz), (cx + r * math.cos(a) + dx, 0.41, cz + r * math.sin(a) - dz), (cx + r * math.cos(a) - dx, 0.41, cz + r * math.sin(a) + dz)], (0, 1, 0), chart, body)
    m.box("TownPaint", f, (0.2, 0.402, 0.1), (0.36, 0.406, 0.46), chart, paint("grey", 0.6, 0.8))
    zinc = paint("zinc", 0.5)
    for x in (-0.28, 0.28):
        m.box("TownPaint", f, (x - 0.02, 0, -0.04), (x + 0.02, 0.42, 0), chart, zinc)
        m.box("TownPaint", f, (x - 0.02, 0, -0.3), (x + 0.02, 0.03, 0), chart, zinc)
    pipe = paint("cream", 0.6)
    m.tube("TownPaint", [f.p(0.4, 0.2, 0.12), f.p(0.47, 0.14, 0.10), f.p(0.48, 0.035, 0.25), f.p(0.48, 0.03, 0.9)], 0.022, 5, chart, pipe)


def downpipe(m: Mesh, f: Frame, x, z0, z1, chart, col):
    m.tube("TownPaint", [f.p(x, 0.07, z1), f.p(x, 0.07, z0 + 0.25), f.p(x, 0.10, z0 + 0.1), f.p(x, 0.2, z0 + 0.06)], 0.042, 8, chart, col)
    for k in range(max(1, int((z1 - z0) / 1.6))):
        z = z0 + 0.8 + k * 1.6
        if z < z1:
            m.box("TownPaint", f, (x - 0.055, 0.0, z - 0.015), (x + 0.055, 0.118, z + 0.015), chart, col, "y")


def meter_box(m: Mesh, f: Frame, x, z, chart, seed):
    """The electricity meter every Greek house has by its door, with its cable going up."""
    col = paint("grey", 0.55, 1.25 - 0.3 * seed)
    m.box("TownPaint", f, (x - 0.16, 0, z), (x + 0.16, 0.16, z + 0.46), chart, col, "y")
    m.box("TownPaint", f, (x - 0.19, 0, z + 0.46), (x + 0.19, 0.2, z + 0.48), chart, col)
    m.face("TownGlass", f, [(x - 0.09, 0.163, z + 0.22), (x + 0.09, 0.163, z + 0.22), (x + 0.09, 0.163, z + 0.38), (x - 0.09, 0.163, z + 0.38)], (0, 1, 0), chart, (0.1, 0.05, 0.05, 1.0), [(0, 1), (1, 1), (1, 0), (0, 0)])
    m.tube("TownPaint", [f.p(x + 0.05, 0.05, z + 0.48), f.p(x + 0.05, 0.03, z + 0.7), f.p(x + 0.05, 0.025, z + 2.0)], 0.014, 5, chart, paint("dark", 0.7))


def wall_lamp(m: Mesh, f: Frame, x, z, chart):
    m.box("TownPaint", f, (x - 0.05, 0, z - 0.07), (x + 0.05, 0.025, z + 0.07), chart, paint("dark", 0.5))
    g = f.at(x, 0.11, z)
    m.cylinder("TownPaint", g, 0.055, -0.09, 0.07, 10, chart, (0.72, 0.70, 0.62, 0.2))
    m.cylinder("TownPaint", g, 0.068, 0.07, 0.085, 10, chart, paint("dark", 0.5))


# --- roofs ------------------------------------------------------------------------------------


def solar_heater(m: Mesh, f: Frame, chart, seed):
    """The solar water heater on every other roof: f stands on the roof with -y to the south."""
    zinc, dark = paint("zinc", 0.4), (0.010, 0.014, 0.030, 0.12)
    tilt = math.radians(38)
    panels = 1 if seed < 0.45 else 2
    w = 1.0 * panels + 0.04 * (panels - 1)
    g = f.at(-w / 2, -1.0, 0.12).turned(tilt, "x")
    for k in range(panels):
        x = k * 1.04
        m.box("TownPaint", g, (x, 0, 0), (x + 1.0, 2.0, 0.085), chart, zinc)
        m.box("TownPaint", g, (x + 0.03, 0.03, 0.085), (x + 0.97, 1.97, 0.088), chart, dark, "zxXyY")
        for q in range(1, 9):
            m.box("TownPaint", g, (x + 0.03 + q * 0.104, 0.03, 0.0885), (x + 0.036 + q * 0.104, 1.97, 0.0895), chart, (0.05, 0.05, 0.06, 0.25), "zxXyY")
    top = f.at(0, 0.62, 1.42)
    r, half = 0.27, 0.62 if panels == 1 else 0.85
    body = paint("white", 0.35) if seed > 0.3 else paint("steel", 0.22)
    m.tube("TownPaint", [top.p(-half, 0, 0), top.p(-half + 0.05, 0, 0), top.p(half - 0.05, 0, 0), top.p(half, 0, 0)], [r * 0.8, r, r, r * 0.8], 18, chart, body, caps=True)
    for x in (-half * 0.7, half * 0.7):
        for a, b in (((x, 0.62, 0), (x, 0.62, 1.18)), ((x, -0.95, 0.1), (x, 0.62, 0.04)), ((x, 0.62, 0.05), (x, 0.2, 0.92))):
            m.tube("TownPaint", [f.p(*a), f.p(*b)], 0.018, 4, chart, zinc)
    m.tube("TownPaint", [f.p(half * 0.9, 0.55, 1.2), f.p(half * 0.95, 0.5, 0.6), f.p(half, 0.7, 0.05), f.p(half + 0.4, 1.4, 0.03)], 0.02, 6, chart, paint("dark", 0.8))


def antenna(m: Mesh, f: Frame, height, chart, seed):
    """A television aerial on a pole with a guy wire, elements across the boom."""
    zinc = paint("zinc", 0.45)
    m.tube("TownPaint", [f.p(0, 0, 0), f.p(0, 0, height)], 0.017, 6, chart, zinc)
    g = f.at(0, 0, height - 0.12).turned(seed * 6.28)
    m.tube("TownPaint", [g.p(-0.35, 0, 0), g.p(0.75, 0, 0)], 0.009, 4, chart, zinc)
    for k in range(9):
        x, half = -0.3 + k * 0.125, 0.26 - 0.016 * k
        m.tube("TownPaint", [g.p(x, -half, 0), g.p(x, half, 0)], 0.004, 3, chart, zinc)
    for a in (0.5, 2.6, 4.7):
        m.tube("TownPaint", [f.p(0, 0, height * 0.7), f.p(math.cos(a) * height * 0.4, math.sin(a) * height * 0.4, 0.02)], 0.002, 3, chart, zinc)


def dish(m: Mesh, f: Frame, chart, seed):
    """A satellite dish on a short pole, looking south and up, with a little rust."""
    col = paint("white", 0.5, 0.75 + 0.2 * seed)
    m.tube("TownPaint", [f.p(0, 0, 0), f.p(0, 0, 0.75)], 0.022, 6, chart, paint("zinc", 0.5))
    g = f.at(0, -0.06, 0.8).turned(-math.pi / 2 + 0.35 * (seed - 0.5)).turned(-math.radians(42), "y")
    rings, sides, r = 4, 20, 0.42
    pt = lambda i, k: (0.10 * (i / rings) ** 2, r * i / rings * math.cos(2 * math.pi * k / sides), 1.08 * r * i / rings * math.sin(2 * math.pi * k / sides))
    for i in range(rings):
        for k in range(sides):
            q = [pt(i, k), pt(i + 1, k), pt(i + 1, k + 1), pt(i, k + 1)]
            q = q if i else q[:3]
            m.face("TownPaint", g, q, (1, 0, 0), chart, col)
            m.face("TownPaint", g, [(p[0] - 0.004, p[1], p[2]) for p in q], (-1, 0, 0), chart, col)
    m.tube("TownPaint", [g.p(0.05, 0, -r), g.p(0.42, 0, -0.06)], 0.008, 4, chart, paint("zinc", 0.5))
    m.box("TownPaint", g, (0.40, -0.03, -0.09), (0.50, 0.03, -0.02), chart, paint("grey", 0.6))


def water_tank(m: Mesh, f: Frame, chart, seed):
    col = paint("blue", 0.5, 2.2) if seed < 0.3 else paint("white", 0.55, 0.85)
    m.tube("TownPaint", [f.p(0, 0, 0.02), f.p(0, 0, 0.06), f.p(0, 0, 1.0), f.p(0, 0, 1.12), f.p(0, 0, 1.14), f.p(0, 0, 1.18)], [0.5, 0.54, 0.54, 0.40, 0.2, 0.2], 20, chart, col, caps=True)


def chimney(m: Mesh, f: Frame, height, chart, col):
    m.box("TownStucco", f, (-0.26, -0.2, 0), (0.26, 0.2, height), chart, col, "z")
    for x in (-0.22, 0.16):
        m.box("TownStucco", f, (x, -0.18, height), (x + 0.06, 0.18, height + 0.14), chart, col, "z")
    m.box("TownMarble", f, (-0.36, -0.3, height + 0.14), (0.36, 0.3, height + 0.19), chart, (0.8, 0.79, 0.76, 1.0))


def rebar(m: Mesh, f: Frame, chart, seed):
    """Rusty starter bars left for the storey that never came."""
    for k in range(4):
        x, y = (0.09 if k & 1 else -0.09), (0.09 if k & 2 else -0.09)
        lean = 0.12 * math.sin(k * 2.1 + seed * 6)
        m.tube("TownPaint", [f.p(x, y, 0), f.p(x + lean * 0.3, y, 0.45), f.p(x + lean, y + lean * 0.6, 0.7 + 0.25 * seed)], 0.008, 4, chart, paint("brown", 0.9, 1.2))
