"""Build the trees, shrubs, grass and pots around the home: twig atlases, models and materials.

    python3 -I assets/scripts/fetch_cc0.py            (once: the scans listed in assets/source/cc0.json)
    blender -b -P assets/scripts/blender_vegetation.py -- [atlas] [model] [material] [name ...]

Without a step all three run; names limit the work (`-- atlas olive`, `-- model palm_a`). Leaves come
from scans: single leaves are cut out of the scans' textures, set on modelled twigs, and rendered
flat into an atlas (`veg_<name>_col/nor/orm.webp`). Trees are grown branch by branch and carry those
twigs as bent cards. Vertex colour: red = sway, green = phase, blue = open sky
(0 deep inside the crown), alpha = a random tone per twig.
"""

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vegetation_kit as kit  # noqa: E402
from vegetation_kit import Buf, frame, lin, strip, tube, turn, unit  # noqa: E402

X, Y, Z = np.eye(3)

# --- leaves cut out of the scans ----------------------------------------------------------------

# One leaf: stalk end x, y, tip x, y and half width, in fractions of the scan's texture (y down).
LEAVES = {
    "lance": [(0.262, 0.855, 0.242, 0.285, 0.075), (0.565, 0.85, 0.562, 0.31, 0.055), (0.775, 0.82, 0.687, 0.41, 0.045), (0.925, 0.82, 0.838, 0.408, 0.045)],
    "obovate": [(0.135, 0.32, 0.215, 0.098, 0.045), (0.572, 0.328, 0.548, 0.075, 0.045), (0.3, 0.915, 0.288, 0.64, 0.05), (0.455, 0.925, 0.42, 0.7, 0.057), (0.612, 0.88, 0.57, 0.685, 0.047), (0.67, 0.58, 0.63, 0.388, 0.045)],
    "pointed": [(0.595, 0.4, 0.57, 0.015, 0.13), (0.827, 0.35, 0.79, 0.13, 0.075), (0.365, 0.805, 0.335, 0.405, 0.15), (0.81, 0.77, 0.86, 0.395, 0.115), (0.342, 0.35, 0.35, 0.235, 0.037)],
    "heart": [(0.42, 0.35, 0.385, 0.12, 0.105), (0.19, 0.65, 0.165, 0.31, 0.145), (0.53, 0.58, 0.52, 0.38, 0.07), (0.627, 0.93, 0.595, 0.605, 0.145)],
    "glossy": [(0.205, 0.15, 0.37, 0.165, 0.042), (0.587, 0.085, 0.75, 0.115, 0.04), (0.55, 0.712, 0.745, 0.7, 0.05), (0.322, 0.968, 0.612, 0.81, 0.077), (0.607, 0.968, 0.877, 0.81, 0.077)],
    "yellow": [(0.425, 0.168, 0.605, 0.215, 0.045), (0.745, 0.197, 0.963, 0.21, 0.06)],
    "flower": [(0.405, 0.485, 0.405, 0.24, 0.122), (0.88, 0.773, 0.88, 0.597, 0.088)],
    "small": [(0.372, 0.207, 0.237, 0.207, 0.035), (0.413, 0.46, 0.237, 0.437, 0.045), (0.425, 0.567, 0.255, 0.585, 0.05), (0.232, 0.743, 0.07, 0.79, 0.045), (0.2, 0.882, 0.075, 0.92, 0.04)],
    "geranium": [(0.225, 0.415, 0.225, 0.008, 0.23), (0.675, 0.31, 0.675, 0.008, 0.155), (0.21, 0.692, 0.21, 0.49, 0.13), (0.63, 0.782, 0.63, 0.372, 0.198)],
    "dock": [(0.72, 0.39, 0.26, 0.385, 0.07), (0.68, 0.635, 0.14, 0.71, 0.13), (0.91, 0.865, 0.335, 0.955, 0.115)],
    "lobed": [(0.03, 0.58, 0.55, 0.37, 0.095), (0.92, 0.09, 0.6, 0.26, 0.08), (0.745, 0.665, 0.28, 0.64, 0.085), (0.97, 0.57, 0.68, 0.52, 0.045)],
    "straw": [(0.47, 0.76, 0.61, 0.055, 0.075), (0.61, 0.8, 0.555, 0.45, 0.045), (0.815, 0.615, 0.843, 0.265, 0.02)],
    "blade": [(0.375, 0.72, 0.37, 0.235, 0.028), (0.045, 0.965, 0.1, 0.03, 0.06), (0.69, 0.89, 0.76, 0.17, 0.08)],
}
TILE = (256, 640)  # pixels of one cut-out leaf
# Which scan, material and texture part a leaf set comes from.
SCANS = {
    "lance": ("shrub_02", "", ""), "obovate": ("shrub_04", "", ""), "pointed": ("shrub_01", "", ""), "heart": ("shrub_03", "", ""),
    "glossy": ("periwinkle_plant", "", ""), "yellow": ("periwinkle_plant", "", ""), "flower": ("periwinkle_plant", "", ""),
    "small": ("tree_small_02", "leaves", "_leaves"), "geranium": ("potted_plant_01", "leaves", "_leaves"), "dock": ("weed_plant_02", "", ""),
    "lobed": ("flower_gazania", "", ""), "straw": ("grass_medium_02", "", ""), "blade": ("grass_medium_02", "", ""),
}


def one_piece(mask, seed):
    """The connected part of `mask` that touches `seed`."""
    part = seed & mask
    while True:
        wide = part.copy()
        wide[1:] |= part[:-1]
        wide[:-1] |= part[1:]
        wide[:, 1:] |= wide[:, :-1]
        wide[:, :-1] |= wide[:, 1:]
        wide &= mask
        if (wide == part).all():
            return part
        part = wide


def leaf_spec(key, target, back=None, rough=0.55, glow=1.0, contrast=1.0, grey=0.0):
    """Bake settings of a leaf set. Every leaf is cut out, turned upright and put in a tile of its own;
    colours are scaled so that their mean is `target` (linear)."""
    scan, material, part = SCANS[key]
    colour, normal = (kit.load_pixels(kit.scan_image(scan, role, part))[..., :3] for role in ("diff", "nor_gl"))
    size = len(colour)
    mask = kit.uv_mask(scan, material, size) & (colour.max(-1) > 0.09)
    s, t = np.meshgrid((np.arange(TILE[0]) + 0.5) / TILE[0] * 2 - 1, (np.arange(TILE[1]) + 0.5) / TILE[1])
    tiles = []
    for x0, y0, x1, y1, w in LEAVES[key]:
        a, b = np.array([x0, 1 - y0]), np.array([x1, 1 - y1])
        up = unit(b - a)
        side = np.array([up[1], -up[0]])
        at = ((a + t[..., None] * (b - a) + s[..., None] * side * w) * size).astype(int).clip(0, size - 1)
        i, j = at[..., 1], at[..., 0]
        n = normal[i, j] * 2 - 1
        n = np.stack([n[..., :2] @ side, n[..., :2] @ up, n[..., 2]], -1) / 2 + 0.5
        cut = one_piece(mask[i, j], (np.abs(s) < 0.12) & (t > 0.1) & (t < 0.9))
        tiles.append(np.dstack([colour[i, j], n, cut]))
    sheet_ = np.concatenate(tiles, 1)
    rgb, cut = lin(*np.moveaxis(sheet_[..., :3] * 255, -1, 0)).transpose(1, 2, 0), sheet_[..., 6] > 0.5
    mean = rgb[cut].mean(0)
    rgb = rgb + (rgb.mean(-1, keepdims=True) * mean / mean.mean() - rgb) * grey
    rgb = np.clip((rgb / mean) ** contrast * np.asarray(target), 0, 1)
    if key not in ("flower", "heart", "straw"):  # pale veins must not turn blue
        rgb[..., 2] = np.minimum(rgb[..., 2], 0.8 * rgb[..., 1])
    img = kit.packed_image(f"{key}{id(target)}", np.dstack([kit.to_srgb(rgb), cut]), True)
    nor = kit.packed_image(f"{key}_nor", np.dstack([sheet_[..., 3:6], cut]), False)
    return {"img": img, "nor": nor, "back": back, "rough": rough, "glow": glow}


def add_leaf(buf, rng, mat, key, at, axis, face, length, tint=1.0, curl=0.35, fold=0.25, wide=1.0, attach=0.0, rows=6, twist=0.0):
    """One leaf of set `key` with its stalk at `at`, growing along `axis`, upper side to `face`."""
    many = len(LEAVES[key])
    i = rng.integers(many)
    x0, y0, x1, y1, w = LEAVES[key][i]
    v, f, uv, n = strip(length, length * 2 * w / math.hypot(x1 - x0, y1 - y0) * wide, rows, 5, curl, fold, twist)
    m = frame(axis, face)
    v = (v - [0, attach * length, 0]) @ m.T + at
    buf.add(v, f, (uv * [0.98, 1] + [i + 0.01, 0]) / [many, 1], mat, n @ m.T, (*np.broadcast_to(tint, 3), 1))


def tints(rng, spread=0.16, warm=0.06):
    """A random brightness and yellowness for one leaf."""
    b = 1 + rng.normal(0, spread)
    k = rng.normal(0, warm)
    return np.clip(np.array([b * (1 + k), b, b * (1 - k)]), 0.35, 1.8)


def curve(start, axis, length, n=8, bend=(0, 0, 0), wander=0.0, rng=None):
    """A polyline that starts along `axis` and turns toward `bend` as it grows."""
    d, p, out = unit(axis), np.asarray(start, float), [np.asarray(start, float)]
    for _ in range(n - 1):
        d = unit(d + np.asarray(bend, float) / n + (rng.normal(0, wander, 3) if wander else 0))
        p = p + d * length / (n - 1)
        out.append(p)
    return np.array(out)


def along(path, t):
    """Point and direction at the fraction `t` of a polyline."""
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    x = np.array([np.interp(t * s[-1], s, path[:, i]) for i in range(3)])
    i = min(np.searchsorted(s, t * s[-1], side="right"), len(path) - 1)
    return x, unit(path[i] - path[i - 1])


def stem(buf, path, r0, r1, colour, mat="stem"):
    v, f, uv, n = tube(path, np.linspace(r0, r1, len(path)), 6)
    buf.add(v, f, uv, mat, n, (*colour, 1))


def leafy_shoot(buf, rng, path, leaf, gap, per_node=2, angle=0.9, first=0.12, face_up=0.6, turn_by=math.pi / 2):
    """Set leaves along a shoot; `leaf(at, axis, face, t)` draws one. `face_up` turns faces to the viewer."""
    size = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
    spin = rng.uniform(0, 6.28)
    for i, t in enumerate(np.arange(first, 1.0, gap / size)):
        at, d = along(path, min(t, 1))
        side = unit(np.cross(d, Z + 0.01 * X))
        for k in range(per_node):
            out = turn(side, d, spin + i * turn_by + k * 2 * math.pi / per_node + rng.normal(0, 0.25))
            a = angle * (1 - 0.45 * t) + rng.normal(0, 0.15)
            axis = unit(d * math.cos(a) + out * math.sin(a))
            leaf(at, axis, unit(d * math.sin(a) - out * math.cos(a) + Z * face_up + rng.normal(0, 0.2, 3)), t)


def spray(rng, x, y, height, sides, side_len, spread=0.7, bend=0.25, wander=0.05, first=0.15, last=0.8, uneven=0.2):
    """A main shoot from (x, y) up with alternating side shoots: the list of their paths, main one first."""
    main = curve([x, y, 0], [rng.normal(0, 0.06), 1, 0.05], height, 9, [rng.normal(0, bend), 0, -0.1], wander, rng)
    out = [main]
    for i, t in enumerate(np.linspace(first, last, sides)):
        at, d = along(main, t)
        side = (1 if i % 2 else -1) * X + Z * rng.uniform(-0.45, 0.6)
        axis = d * math.cos(spread) + unit(side) * math.sin(spread)
        out.append(curve(at, axis, side_len * (1.1 - 0.6 * t) * rng.uniform(0.95 - uneven, 0.95 + uneven), 7, d * 0.5, wander, rng))
    return out


# --- atlases ------------------------------------------------------------------------------------

# name: (pixels, longer side in metres, {cell: (x, y, width, height) in metres})
def cells(cols, rows, w, h, names):
    return {n: ((i % cols) * w, (i // cols) * h, w, h) for i, n in enumerate(names)}


ATLASES = {
    "olive": ((2048, 2048), 1.3, cells(3, 2, 1.3 / 3, 0.65, "abcdef")),
    "broadleaf": ((2048, 2048), 1.5, cells(3, 2, 0.5, 0.75, "abcdef")),
    "tamarisk": ((2048, 2048), 1.5, cells(4, 2, 0.375, 0.75, "abcdefgh")),
    "pine": ((2048, 2048), 1.08, cells(3, 3, 0.36, 0.36, "abcdefghi")),
    "araucaria": ((2048, 2048), 1.3, cells(2, 3, 0.65, 1.3 / 3, "abcdef")),
    "palm": ((2048, 2048), 1.6, cells(4, 2, 0.4, 0.5, "abcdefgh") | {"tip": (0.05, 1.0, 0.5, 0.4), "rachis": (0.7, 1.02, 0.06, 0.38)}),
    "bark_palm": ((1024, 1024), 0.7, {"boots": (0, 0, 0.7, 0.7)}),
    "bougainvillea": ((2048, 2048), 1.2, cells(3, 2, 0.4, 0.6, "abcdef")),
    "oleander": ((2048, 2048), 1.4, cells(4, 2, 0.35, 0.7, "abcdefgh")),
    "shrub": ((2048, 2048), 1.2, cells(3, 2, 0.4, 0.6, "abcdef")),
    "grass": ((2048, 1024), 1.2, cells(5, 1, 0.16, 0.4, "abcde") | {"rosette": (0.8, 0.2, 0.4, 0.4), **{n: (0.8 + 0.1 * i, 0, 0.1, 0.2) for i, n in enumerate("wxyz")}, "low": (0, 0.4, 0.8, 0.2)}),
    "pot": ((2048, 2048), 0.9, cells(3, 3, 0.3, 0.3, ["ger1", "ger2", "ger3", "red", "pink", "white", "basil1", "basil2", "agave"])),
}


def atlas_olive(buf, rng, cell):
    specs = {"leaf": leaf_spec("lance", lin(98, 110, 76), back=lin(152, 160, 134), rough=0.55, contrast=0.7, grey=0.35), "stem": {"rough": 0.8, "glow": 0.0}}

    def leaf(at, axis, face, t):
        face = face if rng.random() < 0.72 else -face
        add_leaf(buf, rng, "leaf", "lance", at, axis, face, rng.uniform(0.05, 0.075) * (1.1 - 0.3 * t), tints(rng), rng.uniform(-0.2, 0.5), 0.3, 1.1)

    for i, (_, x, y, w, h) in enumerate(buf.each(cell)):
        for path in spray(rng, x + w / 2, y + 0.004, h * 0.9, 9 + i % 3, 0.24, first=0.06, last=0.88):
            stem(buf, path, 0.0026, 0.0009, lin(132, 128, 106))
            leafy_shoot(buf, rng, path, leaf, 0.018, first=0.05)
    return specs


def atlas_broadleaf(buf, rng, cell):
    specs = {"leaf": leaf_spec("glossy", lin(72, 94, 50), back=lin(116, 132, 86), rough=0.4, contrast=0.8, grey=0.2), "stem": {"rough": 0.8, "glow": 0.0}}

    def leaf(at, axis, face, t):
        add_leaf(buf, rng, "leaf", "glossy", at, axis + [0, -0.25, 0], face, rng.uniform(0.065, 0.1) * (1.1 - 0.4 * t), tints(rng, 0.2, 0.08), rng.uniform(0, 0.8), 0.25, 1.15)

    for i, (_, x, y, w, h) in enumerate(buf.each(cell)):
        for path in spray(rng, x + w / 2, y + 0.004, h * 0.86, 8 + i % 3, 0.25, 0.8, first=0.08, last=0.85):
            stem(buf, path, 0.004, 0.0015, lin(120, 112, 90))
            leafy_shoot(buf, rng, path, leaf, 0.023, 2, 1.0, 0.05, 0.7, 2.4)
    return specs


def twiglets(buf, rng, path, gap, length, r, colour, angle=0.6, droop=0.0, first=0.03, tip=0.35, flat=0.75):
    """Thin side twigs all along a path (tamarisk plumes): returns their paths."""
    size, out = np.linalg.norm(np.diff(path, axis=0), axis=1).sum(), []
    for i, t in enumerate(np.arange(first, 1, gap / size)):
        at, d = along(path, t)
        side = unit((1 if i % 2 else -1) * np.cross(d, Z) + Z * rng.uniform(-flat, flat))
        axis = d * math.cos(angle) + side * math.sin(angle)
        p = curve(at, axis, length * rng.uniform(0.6, 1.2) * (1 - (1 - tip) * t), 5, d * 0.7 + [0, droop, 0], 0.09, rng)
        v, f, uv, n = tube(p, np.linspace(r, r * 0.5, 5), 3)
        buf.add(v, f, uv, "green", n, (*colour * tints(rng, 0.14, 0.05), 1))
        out.append(p)
    return out


def atlas_tamarisk(buf, rng, cell):
    green, wood = lin(138, 154, 116), lin(112, 88, 70)
    for _, x, y, w, h in buf.each(cell):
        for path in spray(rng, x + w / 2, y + 0.004, h * 0.9, 11, 0.27, 0.42, 0.12, 0.08, 0.04, 0.85, 0.55):
            stem(buf, path, 0.0018, 0.0007, wood)
            for p in twiglets(buf, rng, path, 0.0085, 0.07, 0.0013, green, 0.6):
                twiglets(buf, rng, p, 0.0058, 0.015, 0.0012, green, 0.55, first=0.12)
    return {"green": {"rough": 0.75, "glow": 0.7, "ao": 0.03}, "stem": {"rough": 0.85, "glow": 0.0}}


def needles(buf, rng, path, per_metre, length, r, colour, angle, first=0.3, wild=0.2):
    """Straight needles all round the outer part of a pine shoot."""
    size = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
    for t in np.linspace(first, 1, int(per_metre * size * (1 - first))):
        at, d = along(path, t)
        out = turn(unit(np.cross(d, Z + 0.01 * X)), d, rng.uniform(0, 6.28))
        a = angle * (1.15 - 0.6 * t) + rng.normal(0, wild)
        p = curve(at, d * math.cos(a) + out * math.sin(a), length * rng.uniform(0.75, 1.1), 4, rng.normal(0, 0.12, 3) - 0.1 * Y)
        v, f, uv, n = tube(p, [r, r, r * 0.9, r * 0.2], 3)
        buf.add(v, f, uv, "green", n, (*colour * tints(rng, 0.15, 0.07), 1))


def atlas_pine(buf, rng, cell):
    green, wood = lin(104, 124, 62), lin(134, 108, 80)
    for _, x, y, w, h in buf.each(cell):
        for path in spray(rng, x + w / 2, y + 0.004, h * 0.72, 5, 0.17, 0.75, 0.3, 0.05, 0.12, 0.75):
            stem(buf, path, 0.0032, 0.0016, wood)
            needles(buf, rng, path, 900, 0.082, 0.00065, green, 0.75, 0.35)
    return {"green": {"rough": 0.5, "glow": 0.6, "ao": 0.03}, "stem": {"rough": 0.85, "glow": 0.0}}


def rope(buf, rng, path, colour, r=0.007, scale=0.0125, step=0.0013):
    """A Norfolk pine branchlet: a cord clothed in small incurved needles, set in a spiral."""
    size = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
    stem(buf, path, r * 0.8, r * 0.35, colour * 0.5, "green")
    n = int(size / step)
    v, f, uv, nn = strip(1, 0.3, 4, 3, -0.9, 0.5, taper=[1, 0.95, 0.6, 0.05])
    tone = tints(rng, 0.13, 0.05)
    for i in range(n):
        t = i / n
        at, d = along(path, t)
        out = turn(unit(np.cross(d, Z + 0.01 * X)), d, i * 2.39996)
        k = 1 - 0.55 * t ** 3
        axis = d * math.cos(0.62) + out * math.sin(0.62)
        m = frame(axis, out)
        fresh = 1 + 0.35 * kit.smooth(0.8, 1, t)
        buf.add(v * scale * k @ m.T + at + out * r * 0.5 * k, f, uv, "green", nn @ m.T, (*colour * tone * fresh * tints(rng, 0.1, 0.03), 1))


def atlas_araucaria(buf, rng, cell):
    """Cells a-d: branchlets on one side of a branch (stalks on the lower edge, leaning right);
    e: the feathered end of a branch, growing up; f: a dense young tuft for the top of the tree."""
    green = lin(86, 112, 62)
    for name, x, y, w, h in buf.each(cell):
        if name in "abcd":
            for k in np.linspace(0.012, 0.4, 16):
                a = math.radians(rng.normal(62, 5))
                p = curve([x + k + rng.normal(0, 0.006), y + 0.006, rng.uniform(-0.03, 0.03)], [math.cos(a), math.sin(a), rng.uniform(-0.15, 0.25)], rng.uniform(0.33, 0.44), 9, [rng.uniform(-0.15, 0.2), 0.15, 0.15], 0.02, rng)
                rope(buf, rng, p, green)
            continue
        main = curve([x + w / 2, y + 0.004, 0], [0, 1, 0.05], h * 0.93, 9, [0.05, 0, 0.1], 0.02, rng)
        rope(buf, rng, main, green, 0.008, 0.013)
        many = 34 if name == "e" else 28
        for i, t in enumerate(np.linspace(0.02, 0.9, many)):
            at, d = along(main, t)
            a = math.radians(rng.uniform(42, 58)) * (1 if i % 2 else -1)
            rope(buf, rng, curve(at, turn(d, Z, a) + Z * rng.uniform(-0.3, 0.4), (0.29 if name == "e" else 0.2) * (1.05 - 0.75 * t), 8, d * 0.45, 0.02, rng), green)
    return {"green": {"rough": 0.5, "glow": 0.25, "ao": 0.03}}


def leaflet(buf, rng, at, axis, face, length, mat, tone, width=0.024, curl=0.15):
    """A stiff folded date palm leaflet."""
    i, many = (0, len(LEAVES["blade"])) if mat == "leaf" else (2, len(LEAVES["straw"]))
    v, f, uv, n = strip(length, width, 7, 5, curl, 0.55, taper=[0.55, 1, 1, 0.92, 0.75, 0.5, 0.04])
    m = frame(axis, face)
    st = np.stack([(i + 0.5 + (uv[:, 0] - 0.5) * 0.3) / many, 0.05 + 0.6 * uv[:, 1]], 1)
    buf.add(v @ m.T + at, f, st, mat, n @ m.T, (*tone, 1))


def atlas_palm(buf, rng, cell):
    """Cells a-d: green leaflets on one side of the rachis (lower edge, leaning right); e-h: one side dead;
    tip: the end of a frond, growing up; rachis: the leaf stalk."""
    specs = {"leaf": leaf_spec("blade", lin(104, 122, 80), back=lin(128, 142, 108), rough=0.42, contrast=0.6), "stem": {"rough": 0.6, "glow": 0.1},
             "dead": leaf_spec("straw", lin(168, 142, 100), rough=0.8, glow=0.5, contrast=0.7)}
    for name, x, y, w, h in buf.each({n: cell[n] for n in "abcdefgh"}):
        dead = name in "efgh"
        for k in np.linspace(0.01, 0.15, 8 if not dead else 6):
            a = math.radians(rng.normal(63, 3 if not dead else 8))
            axis = [math.cos(a), math.sin(a), rng.uniform(-0.25, 0.3)]
            leaflet(buf, rng, [x + k, y + 0.006, rng.uniform(-0.02, 0.02)], axis, Z + rng.normal(0, 0.45, 3), h * rng.uniform(0.84, 1.0), "dead" if dead else "leaf", tints(rng, 0.13), 0.021 if not dead else 0.015, rng.uniform(0, 0.2) if not dead else rng.uniform(-0.5, 0.9))
    x, y, w, h = cell["tip"]
    main = curve([x + w / 2, y + 0.004, 0], Y, 0.26, 9)
    stem(buf, main, 0.005, 0.0015, lin(150, 158, 100))
    for i, t in enumerate(np.linspace(0, 1, 34)):
        at, d = along(main, t)
        a = math.radians(rng.normal(48 - 30 * t, 4)) * (1 if i % 2 else -1)
        leaflet(buf, rng, at, turn(d, Z, a), Z + rng.normal(0, 0.4, 3), (0.27 - 0.1 * t) * rng.uniform(0.9, 1.1), "leaf", tints(rng, 0.12), 0.019)
    x, y, w, h = cell["rachis"]
    v, f, uv, n = tube([[x + w / 2, y - 0.05, 0], [x + w / 2, y + h + 0.05, 0]], w * 0.62, 24)
    buf.add(v * [1, 1, 0.5], f, uv, "stem", n, (*lin(146, 152, 92), 1))
    return specs


def atlas_bark_palm(buf, rng, cell):
    """The trunk's cut leaf bases: overlapping fibrous stubs in a diamond pattern, tiling both ways."""
    x, y, w, h = cell["boots"]
    grain = kit.load_pixels(kit.CACHE / "textures" / "veg_bark_tamarisk" / "col.jpg")
    light = grain[..., :3].mean(-1, keepdims=True)
    grain = np.dstack([np.repeat(np.clip(0.62 + 1.1 * (light - light.mean()), 0, 1), 3, 2), np.ones(light.shape)])
    base, grey, cut, nx, ny = lin(150, 122, 94), lin(148, 138, 124), lin(206, 184, 148), 4, 6
    dx, dy = w / nx, h / ny
    buf.add([[x, y, -0.08], [x + w, y, -0.08], [x + w, y + h, -0.08], [x, y + h, -0.08]], [[0, 1, 2], [0, 2, 3]], [[0, 0], [1, 0], [1, 1], [0, 1]], "boot", Z, (*base * 0.2, 1))
    look = rng.random((ny, nx, 8))
    for row in range(-2, ny + 2):
        for col in range(-2, nx + 2):
            r = look[row % ny, col % nx]
            cx, cy = x + (col + 0.5 + 0.5 * (row % 2) + 0.12 * (r[4] - 0.5)) * dx, y + (row + 0.5 + 0.25 * (r[6] - 0.5)) * dy
            fine = np.random.default_rng(int(1e6 * r[5]))
            tone = (base * (1 - r[2]) + grey * r[2]) * (0.7 + 0.6 * r[1])
            for s in np.linspace(-1, 1, 34):
                q = fine.random(4)
                point = 1.1 - 0.95 * abs(s) ** 1.15
                reach = min(point, 0.42 + 0.5 * r[3]) + 0.09 * (q[0] - 0.5)
                bulge = 0.02 - 0.035 * s * s + 0.004 * q[2]
                p = [[cx + s * dx * 0.42, cy - dy, -0.07], [cx + s * dx * 0.55, cy - dy * 0.35, bulge - 0.035], [cx + s * dx * 0.5, cy + dy * (reach * 0.5 - 0.2), bulge - 0.008], [cx + s * dx * (0.5 - 0.1 * reach), cy + dy * (reach - 0.3), bulge + 0.006], [cx + s * dx * (0.5 - 0.1 * reach), cy + dy * (reach - 0.26), bulge - 0.02]]
                v, f, _, n = tube(p, [dx * 0.02, dx * 0.02, dx * 0.02, dx * 0.017, dx * 0.012], 5)
                end = cut * 0.9 if reach < point - 0.05 else tone * 1.1
                tones = np.repeat([tone * 0.45, tone * 0.75, tone, tone * 1.15, end], 6, 0) * (0.8 + 0.4 * q[1])
                buf.add(v, f, (v[:, :2] - [x, y]) / w, "boot", n, np.hstack([np.clip(tones, 0, 1), np.ones((len(v), 1))]))
            for _ in range(5):  # loose fibres between the stubs
                q = fine.random(4)
                p = curve([cx + (q[0] - 0.5) * dx, cy - dy * 0.3, -0.01], [q[1] - 0.5, 1, 0.1], dy * (0.5 + 0.8 * q[2]), 6, [2 * (q[3] - 0.5), 0, -0.1])
                v, f, _, n = tube(p, 0.0012, 3)
                buf.add(v, f, (v[:, :2] - [x, y]) / w, "boot", n, (*grey * (0.6 + 0.5 * q[2]), 1))
    return {"boot": {"img": kit.packed_image("grain", grain, False), "rough": 0.9, "glow": 0.0, "ao": 0.08}}


def atlas_bougainvillea(buf, rng, cell):
    """Cells a, b: leaves; c-e: shoots full of bracts; f: fallen bracts, seen from above."""
    specs = {"leaf": leaf_spec("pointed", lin(82, 112, 46), back=lin(120, 142, 84), rough=0.5), "stem": {"rough": 0.8, "glow": 0.1},
             "bract": leaf_spec("heart", lin(206, 38, 122), rough=0.6, glow=1.0, contrast=0.55, grey=1.0)}

    def leaf(at, axis, face, t):
        add_leaf(buf, rng, "leaf", "pointed", at, axis + [0, -0.2, 0], face, rng.uniform(0.045, 0.075), tints(rng, 0.18, 0.08), rng.uniform(0, 0.7), 0.3)

    def bracts(at, axis, face, t):
        spin = rng.uniform(0, 6.28)
        tone = tints(rng, 0.16) * [1, rng.uniform(0.5, 1.6), rng.uniform(0.8, 1.2)]
        for k in range(3):
            out = turn(unit(np.cross(axis, Z + 0.01 * X)), axis, spin + k * 2.094)
            add_leaf(buf, rng, "bract", "heart", at + 0.004 * out, axis * 0.7 + out * 0.75, axis * 0.7 - out * 0.7, rng.uniform(0.032, 0.044), tone, rng.uniform(0.1, 0.6), 0.2, 0.95)
        stem(buf, curve(at, axis, 0.016, 3), 0.0011, 0.0016, lin(238, 226, 190))

    for name, x, y, w, h in buf.each({n: cell[n] for n in "abcde"}):
        full = name in "cde"
        for path in spray(rng, x + w / 2, y + 0.004, h * 0.88, 9, 0.2, 0.75, first=0.06, last=0.9):
            stem(buf, path, 0.0026, 0.001, lin(118, 100, 74))
            leafy_shoot(buf, rng, path, leaf, 0.018 if not full else 0.05, 1, 1.0, 0.05, 0.7, 2.4)
            if full:
                leafy_shoot(buf, rng, path, bracts, 0.024, 2, 0.9, 0.12, 0.5, 2.0)
    x, y, w, h = cell["f"]
    for _ in range(48):
        at = [x + w * np.clip(rng.normal(0.5, 0.24), 0.07, 0.93), y + h * np.clip(rng.normal(0.5, 0.25), 0.05, 0.95), rng.uniform(0, 0.01)]
        d = rng.uniform(0, 6.28)
        dry = np.array([1, 1, 1]) if rng.random() < 0.7 else np.array([0.95, 3.0, 0.8])
        add_leaf(buf, rng, "bract", "heart", at, [math.cos(d), math.sin(d), 0.1], Z + rng.normal(0, 0.35, 3), rng.uniform(0.022, 0.036), tints(rng, 0.18) * dry, rng.uniform(-0.8, 0.8), 0.3)
    return specs


def blossom(buf, rng, at, face, size, mat, tone):
    """A flat five-petal flower facing `face`, slightly cupped."""
    axis = np.cross(face, turn(X, Y, rng.uniform(0, 6)) + 0.01 * Z)
    add_leaf(buf, rng, mat, "flower", at, axis, face, size, tone, rng.uniform(-0.5, 0.2), 0.25, 1.0, 0.5)


def atlas_oleander(buf, rng, cell):
    """Cells a-d: leafy shoots; e-h: shoots that end in a cluster of pink flowers."""
    specs = {"leaf": leaf_spec("lance", lin(88, 112, 62), back=lin(132, 150, 104), rough=0.45, contrast=0.6, grey=0.1), "stem": {"rough": 0.7, "glow": 0.1},
             "flower": leaf_spec("flower", lin(232, 128, 158), rough=0.6, contrast=0.8)}

    def leaf(at, axis, face, t):
        add_leaf(buf, rng, "leaf", "lance", at, axis, face, rng.uniform(0.1, 0.15) * (1.05 - 0.45 * t), tints(rng), rng.uniform(0, 0.6), 0.3, 0.95)

    for name, x, y, w, h in buf.each(cell):
        blooms = name in "efgh"
        for path in spray(rng, x + w / 2, y + 0.004, h * (0.8 if blooms else 0.88), 5, 0.27, 0.36, 0.12, first=0.08, last=0.6):
            stem(buf, path, 0.0045, 0.002, lin(118, 122, 82))
            leafy_shoot(buf, rng, path, leaf, 0.045, 3, 0.8, 0.08, 0.6, 1.05)
            if blooms:
                top, d = along(path, 1.0)
                for _ in range(16):
                    out = unit(rng.normal(0, 1, 3) + d * 0.8 + Z * 0.5)
                    at = top + out * rng.uniform(0.025, 0.055) + d * 0.02
                    stem(buf, np.array([top, (top + at) / 2 + 0.004 * d, at]), 0.0009, 0.0009, lin(140, 120, 90))
                    if rng.random() < 0.78:
                        blossom(buf, rng, at, unit(out + Z * 0.6), rng.uniform(0.038, 0.05), "flower", tints(rng, 0.12, 0.03))
                    else:
                        stem(buf, curve(at, out, 0.02, 4), 0.003, 0.001, lin(214, 110, 140))
    return specs


def atlas_shrub(buf, rng, cell):
    """Cells a, b: glossy rosettes (shrub_a); c, d: small grey-green leaves (shrub_b); e, f: the hedge."""
    specs = {"rosette": leaf_spec("obovate", lin(92, 116, 58), back=lin(138, 154, 112), rough=0.4, contrast=0.7), "stem": {"rough": 0.8, "glow": 0.0},
             "fine": leaf_spec("small", lin(118, 134, 96), back=lin(158, 168, 140), rough=0.65, contrast=0.7), "clip": leaf_spec("glossy", lin(78, 102, 44), back=lin(112, 132, 78), rough=0.42, contrast=0.8)}
    kinds = {"a": "rosette", "b": "rosette", "c": "fine", "d": "fine", "e": "clip", "f": "clip"}
    look = {"rosette": ("obovate", 0.045, 0.07, 0.016, 2, 2.4), "fine": ("small", 0.02, 0.032, 0.0125, 2, 1.57), "clip": ("glossy", 0.03, 0.048, 0.017, 2, 1.57)}
    for name, x, y, w, h in buf.each(cell):
        mat = kinds[name]
        key, lo, hi, gap, per, spin = look[mat]

        def leaf(at, axis, face, t):
            add_leaf(buf, rng, mat, key, at, axis, face, rng.uniform(lo, hi) * (1.1 - 0.35 * t), tints(rng, 0.18, 0.07), rng.uniform(-0.1, 0.6), 0.25, 1.1)

        for path in spray(rng, x + w / 2, y + 0.004, h * 0.88, 11, 0.24, 0.6, first=0.05, last=0.88):
            stem(buf, path, 0.003, 0.001, lin(116, 104, 82))
            first = 0.05 if mat != "rosette" else 0.3
            leafy_shoot(buf, rng, path, leaf, gap, per, 1.0, first, 0.7, spin)
    return specs


def ear(buf, rng, at, axis, size, tone):
    """The drooping seed head of a wild oat or barley."""
    path = curve(at, axis, size, 7, [rng.normal(0, 0.8), -0.6, 0], 0.05, rng)
    for i, t in enumerate(np.linspace(0.05, 1, 22)):
        p, d = along(path, t)
        side = (1 if i % 2 else -1) * np.cross(d, Z) + Z * rng.uniform(-0.5, 0.5)
        grain = curve(p, d + side * 0.45, 0.011, 4)
        v, f, uv, n = tube(grain, [0.0006, 0.0016, 0.0013, 0.0003], 4)
        buf.add(v, f, uv, "ear", n, (*tone * tints(rng, 0.12), 1))
        v, f, uv, n = tube(curve(grain[-1], d + side * 0.3, 0.03, 3), [0.0003, 0.0003, 0.0002], 3)
        buf.add(v, f, uv, "ear", n, (*tone * 1.15, 1))


def atlas_grass(buf, rng, cell):
    """Cells a-e: fans of dry grass, low: a long low fringe; rosette: a weed from above; w-z: weeds from the side."""
    specs = {"straw": leaf_spec("straw", lin(192, 170, 116), rough=0.8, contrast=0.6), "green": leaf_spec("blade", lin(142, 146, 84), rough=0.7, contrast=0.7), "ear": {"rough": 0.8, "glow": 0.8},
             "lobed": leaf_spec("lobed", lin(98, 116, 66), back=lin(140, 152, 110), rough=0.7), "dock": leaf_spec("dock", lin(94, 116, 56), rough=0.6), "stem": {"rough": 0.7, "glow": 0.3}}

    def blades(x, y, w, h, many):
        for _ in range(many):
            u = rng.normal(0, 1)
            mat, key = ("green", "blade") if rng.random() < 0.18 else ("straw", "straw")
            tall = h * rng.uniform(0.45, 0.95) * (1 - 0.12 * abs(u))
            add_leaf(buf, rng, mat, key, [x + w / 2 + u * w * 0.09, y + 0.006, rng.uniform(-0.02, 0.02)], [u * 0.2 + rng.normal(0, 0.08), 1, rng.uniform(-0.3, 0.3)], Z + rng.normal(0, 0.5, 3), tall, tints(rng, 0.2, 0.05), rng.uniform(-0.4, 1.3), 0.2, rng.uniform(0.2, 0.42), rows=9)

    for name in "abcde":
        x, y, w, h = cell[name]
        blades(x, y, w, h, 46)
        for _ in range(5):
            p = curve([x + w / 2 + rng.normal(0, 0.012), y + 0.006, 0], [rng.normal(0, 0.16), 1, rng.uniform(-0.1, 0.1)], h * rng.uniform(0.66, 0.84), 8, [rng.normal(0, 0.25), 0, 0])
            stem(buf, p, 0.0009, 0.0006, lin(196, 176, 120))
            ear(buf, rng, p[-1], p[-1] - p[-2], 0.055, lin(206, 184, 132))
    x, y, w, h = cell["low"]
    for k in np.linspace(0.05, w - 0.05, 24):
        blades(x + k - 0.06, y, 0.12, h, 9)
    x, y, w, h = cell["rosette"]
    for i in range(17):
        a, k = i * 2.4, i / 17
        add_leaf(buf, rng, "lobed", "lobed", [x + w / 2 + 0.01 * math.cos(a), y + h / 2 + 0.01 * math.sin(a), 0.02 * k], [math.cos(a), math.sin(a), 0.3 * k], Z, 0.185 - 0.1 * k, tints(rng, 0.15, 0.08), 0.4, 0.2, 1.0)
    for name in "wxyz":
        x, y, w, h = cell[name]
        for i in range(9):
            u = rng.uniform(-1, 1)
            mat = "dock" if name in "wx" else "lobed"
            add_leaf(buf, rng, mat, mat, [x + w / 2 + u * 0.006, y + 0.006, 0], [u * 0.55, 1, rng.uniform(-0.4, 0.4)], Z * (1 if u > 0 else -1) + X * u + rng.normal(0, 0.3, 3), h * rng.uniform(0.4, 0.8) * (1 - 0.35 * abs(u)), tints(rng, 0.15, 0.08), rng.uniform(0, 0.8), 0.3, 0.7)
        for _ in range(2):
            p = curve([x + w / 2, y + 0.006, 0], [rng.normal(0, 0.2), 1, 0], h * 0.85, 6, [rng.normal(0, 0.3), 0, 0])
            stem(buf, p, 0.001, 0.0006, lin(126, 128, 78))
            for t in np.linspace(0.4, 1, 14):
                at, d = along(p, t)
                stem(buf, curve(at, d + rng.normal(0, 0.6, 3), 0.008, 3), 0.0013, 0.0007, lin(176, 160, 108))
    return specs


def atlas_pot(buf, rng, cell):
    """ger1-3: geranium leaves; red, pink, white: flower heads; basil1-2: sprigs; agave: one thick leaf."""
    specs = {"ger": leaf_spec("geranium", lin(94, 128, 58), back=lin(142, 164, 108), rough=0.65, contrast=0.9), "basil": leaf_spec("glossy", lin(96, 134, 48), back=lin(140, 168, 96), rough=0.45, contrast=0.7),
             "stem": {"rough": 0.7, "glow": 0.3}, "flower": leaf_spec("flower", (1, 1, 1), rough=0.6, contrast=0.6, grey=1.0), "agave": leaf_spec("dock", lin(120, 146, 122), rough=0.55, glow=0.2, contrast=0.25, grey=0.7)}
    for name in ("ger1", "ger2", "ger3"):
        x, y, w, h = cell[name]
        root = np.array([x + w / 2, y + 0.004, -0.05])
        for i in range(15):
            t = i / 14
            at = root + [rng.uniform(-0.09, 0.09), 0.05 + 0.19 * t + rng.normal(0, 0.012), 0.03 * (1 - t) + rng.uniform(0, 0.05)]
            stem(buf, np.array([root + [0, 0.02 + 0.1 * t, 0], (root + at) / 2 + [0, 0.05 * t, -0.01], at]), 0.0022, 0.0014, lin(128, 150, 84))
            add_leaf(buf, rng, "ger", "geranium", at, [rng.uniform(-0.7, 0.7), 0.9, 0], Z + [rng.uniform(-0.6, 0.6), 0.35, 0], rng.uniform(0.055, 0.085), tints(rng, 0.16, 0.07), rng.uniform(-0.3, 0.6), -0.18, 1.0, 0.33, 7)
    for name, colour in (("red", (0.62, 0.02, 0.025)), ("pink", (0.75, 0.16, 0.3)), ("white", (0.85, 0.8, 0.78))):
        x, y, w, h = cell[name]
        top = np.array([x + w / 2, y + 0.2, 0])
        stem(buf, curve([x + w / 2 + 0.01, y + 0.006, 0], Y, 0.18, 7, [rng.normal(0, 0.2), 0, 0]), 0.0022, 0.0018, lin(132, 150, 90))
        for _ in range(38):
            out = unit(rng.normal(0, 1, 3) + Z * 0.7 + Y * 0.35)
            at = top + out * [0.05, 0.042, 0.045]
            stem(buf, np.array([top - 0.02 * Y, at]), 0.0008, 0.0008, lin(140, 140, 90))
            blossom(buf, rng, at, unit(out + Z * 0.35), rng.uniform(0.028, 0.037), "flower", np.array(colour) * tints(rng, 0.14, 0.02))
    for name in ("basil1", "basil2"):
        x, y, w, h = cell[name]

        def leaf(at, axis, face, t):
            add_leaf(buf, rng, "basil", "glossy", at, axis, face, rng.uniform(0.022, 0.036), tints(rng, 0.15, 0.06), rng.uniform(0.1, 0.9), 0.3, 1.25)

        for path in spray(rng, x + w / 2, y + 0.002, h * 0.85, 12, 0.14, 0.6, first=0.1, last=0.92):
            stem(buf, path, 0.0018, 0.0009, lin(128, 142, 84))
            leafy_shoot(buf, rng, path, leaf, 0.011, 2, 1.0, 0.1, 0.8)
    x, y, w, h = cell["agave"]
    v, f, uv, n = strip(h * 0.98, 0.1, 24, 7, 0, 0.3, taper=[0.75, 0.9, 1, 0.95, 0.75, 0.45, 0.05])
    edge = np.abs(uv[:, 0] * 2 - 1)
    tone = (lin(126, 150, 122)[None] * (1 - 0.25 * uv[:, 1:]) * (1 - edge[:, None] ** 6) + lin(196, 190, 130)[None] * edge[:, None] ** 6)
    buf.add(v + [x + w / 2, y, 0], f, uv, "stem", n, np.hstack([tone, np.ones((len(v), 1))]))
    return specs


# --- models -------------------------------------------------------------------------------------


def sheet(name):
    _, metres, cell = ATLASES[name]
    return kit.Sheet(name, metres, cell)


def ball(rng, n, centre, radii, hollow=0.45, low=-1.0):
    """Random points in an ellipsoid, none in its hollow core, none below `low` (in radii)."""
    d = unit(rng.normal(0, 1, (4 * n, 3)))
    r = (hollow ** 3 + (1 - hollow ** 3) * rng.random(4 * n)) ** (1 / 3)
    p = d * r[:, None]
    return p[p[:, 2] > low][:n] * radii + centre


def spaced(points, gap):
    """At most one point per cube of size `gap`."""
    _, i = np.unique(np.floor(np.asarray(points) / gap).astype(int), axis=0, return_index=True)
    return np.asarray(points)[np.sort(i)]


def dress(buf, rng, tree, leaves, mat, names, count, size=(0.9, 1.1), thin=0.012, centre=(0, 0, 0), along_twig=0.6, out=0.5, up=0.2, wild=0.35, curl=(0.0, 0.6), foot=0.04, rows=4, cup=0.4, flat=0.3):
    """Hang `count` twig cards on the thin wood of a tree, most of them on the branch ends."""
    kids = np.array([len(k) for k in tree.children()])
    ends = np.flatnonzero((kids == 0) & (tree.parent >= 0))
    more = np.flatnonzero((kids > 0) & (tree.radius < thin) & (tree.parent >= 0))
    rng.shuffle(ends)
    rng.shuffle(more)
    chosen = np.concatenate([ends, more])
    chosen = np.concatenate([chosen] * (1 + count // len(chosen)))[:count]
    for i in chosen:
        p, r = tree.pos[i], tree.radius[i]
        away = unit(p - np.asarray(centre))
        axis = unit(tree.axis(i) * along_twig + away * out + Z * up + rng.normal(0, wild, 3))
        face = unit(rng.normal(0, 1, 3) + (Z * 0.5 + away * 0.5) * flat * 2)
        v, f, uv, n, t = kit.card(leaves, names[rng.integers(len(names))], p, axis, face, rng.uniform(*size), rng.uniform(*curl), cup, rows, rng.random() < 0.5, foot)
        sway = kit.limb_sway(r) + 0.45 * t
        buf.add(v, f, uv, mat, n, np.stack([sway, sway * 0, sway * 0 + 1, sway * 0 + 1], 1))


def olive(name, scan, scale, seed, cards, lift):
    """The trunk and main limbs are a scan; the finer wood grows from them into the scan's own crown."""
    rng = np.random.default_rng(seed)
    buf, part = Buf(), "ab".index(name[-1])
    v, f, uv, n = kit.scan_trunk(scan, f"={scan}", 4600, scale)
    v = v - [0, 0, 0.02]
    buf.add(v, f, uv * [0.75, 0.5] + [0, 0.5 * part], "BarkOlive", n, np.stack([0.25 * kit.smooth(1.2, 3.5, v[:, 2]), v[:, 0] * 0, v[:, 0] * 0 + 1, v[:, 0] * 0 + 1], 1))
    crown = np.concatenate([p[::701] for p, _, _ in kit.scan_parts(scan, "leaves")]) * scale
    goals = spaced(crown[crown[:, 2] > lift + 0.45], 0.24)
    high = v[v[:, 2] > lift]
    cube = np.floor(high / 0.16).astype(int)
    _, group = np.unique(cube, axis=0, return_inverse=True)
    seeds = np.stack([np.bincount(group.ravel(), high[:, i]) for i in range(3)], 1) / np.bincount(group.ravel())[:, None]
    tree = kit.Tree(seeds, -np.ones(len(seeds)))
    tree.grow(goals, 0.11, 0.9, 0.13, (0, 0, 0.1), 0.12, rng).thicken(0.0035, 2.3)
    tree.radius = np.minimum(tree.radius, 0.045)
    kit.limb_mesh(buf, tree, "BarkOlive", 0.3, uv_box=(0.765, 0.22), least=0.0045)
    centre = crown.mean(0) - [0, 0, 0.4]
    dress(buf, rng, tree, sheet("olive"), "LeafOlive", "abcdef", cards, (0.75, 1.05), centre=centre, along_twig=0.5, out=0.6, up=0.15, wild=0.4, curl=(0.0, 0.9))
    kit.finish(buf, name, centre, (1, 1, 0.9), 0.16, round_=0.62)


def olive_a():
    olive("olive_a", "island_tree_01", 0.8, 3, 660, 1.0)


def olive_b():
    olive("olive_b", "island_tree_02", 1.14, 5, 640, 1.1)


def broadleaf(name, seed, lobes, cards, lean):
    """A dense shade tree: clear trunk, a few heavy limbs, a crown of several domes."""
    rng = np.random.default_rng(seed)
    trunk = curve([0, 0, -0.1], [lean, 0.02, 1], 2.5, 9, [0, 0.1, 0], 0.03, rng)
    tree = kit.Tree.of_paths([trunk])
    goals = spaced(np.concatenate([ball(rng, 520, c, r, 0.45, -0.85) for c, r in lobes]), 0.36)
    tree.grow(goals, 0.17, 3.4, 0.24, (0, 0, 0.12), 0.1, rng).thicken(0.005, 2.35)
    tree.radius *= 0.19 / tree.radius[0]
    tree.radius = np.maximum(tree.radius, 0.0045)
    tree.smooth()
    buf = Buf()
    kit.limb_mesh(buf, tree, "BarkBroadleaf", 0.6, least=0.0075, flare=0.45, lumps=0.05)
    centre = np.mean([c for c, _ in lobes], 0) - [0, 0, 0.5]
    dress(buf, rng, tree, sheet("broadleaf"), "LeafBroadleaf", "abcdef", cards, (0.95, 1.3), 0.012, centre, 0.3, 0.65, 0.0, 0.45, (0.1, 1.0))
    kit.finish(buf, name, centre, (1, 1, 0.8), 0.24, round_=0.68)


def broadleaf_a():
    broadleaf("broadleaf_a", 11, [([0.1, 0, 4.5], [2.5, 2.5, 1.9]), ([-0.5, 0.7, 5.3], [1.8, 1.7, 1.4]), ([1.0, -0.8, 4.2], [1.7, 1.8, 1.5]), ([-0.9, -0.8, 4.1], [1.6, 1.6, 1.4])], 1050, 0.05)


def broadleaf_b():
    broadleaf("broadleaf_b", 12, [([0, 0.1, 4.6], [2.3, 2.5, 2.0]), ([1.0, 0.8, 4.2], [1.7, 1.7, 1.4]), ([-1.1, -0.5, 4.3], [1.7, 1.8, 1.5]), ([0.1, -0.5, 5.5], [1.5, 1.4, 1.2])], 1050, -0.07)


def tamarisk(name, seed, stems, crowns, cards):
    """Several leaning stems with long drooping plumes."""
    rng = np.random.default_rng(seed)
    tree = kit.Tree.of_paths([curve([0.12 * math.cos(a), 0.12 * math.sin(a), -0.08], [math.cos(a) * lean, math.sin(a) * lean, 1], size, 16, [math.cos(a) * 0.12, math.sin(a) * 0.12, 0.2], 0.07, rng) for a, lean, size in stems])
    goals = spaced(np.concatenate([ball(rng, 300, c, r, 0.3, -0.7) for c, r in crowns]), 0.27)
    tree.grow(goals, 0.13, 1.9, 0.18, (0, 0, 0.05), 0.2, rng, bare=1.25).thicken(0.0045, 2.2)
    tree.radius *= 0.085 / tree.radius.max()
    tree.radius = np.maximum(tree.radius, 0.004)
    tree.smooth(4)
    buf = Buf()
    kit.limb_mesh(buf, tree, "BarkTamarisk", 0.5, least=0.0052, flare=0.3, lumps=0.05)
    centre = np.mean([c for c, _ in crowns], 0) - [0, 0, 0.6]
    dress(buf, rng, tree, sheet("tamarisk"), "LeafTamarisk", "abcdefgh", cards, (0.8, 1.2), 0.014, centre, 0.3, 0.5, 0.0, 0.5, (0.7, 2.4), rows=4, cup=0.6)
    kit.finish(buf, name, centre, (1, 1, 0.9), 0.18, round_=0.6)


def tamarisk_a():
    tamarisk("tamarisk_a", 21, [(0.2, 0.62, 2.6), (1.7, 0.4, 2.3), (3.5, 0.32, 2.5), (-0.9, 0.55, 2.2)], [([0.9, 0.2, 2.75], [1.4, 1.3, 1.15]), ([-0.4, 0.3, 3.0], [1.3, 1.3, 1.0]), ([1.0, -0.8, 2.2], [1.2, 1.1, 0.9]), ([0.1, 1.0, 2.3], [1.2, 1.0, 0.85])], 1050)


def tamarisk_b():
    tamarisk("tamarisk_b", 22, [(0.0, 0.7, 2.7), (2.4, 0.35, 2.4), (4.2, 0.42, 2.2)], [([1.2, 0.0, 2.6], [1.5, 1.3, 1.15]), ([-0.3, 0.5, 3.0], [1.3, 1.2, 1.0]), ([-0.3, -0.8, 2.4], [1.2, 1.1, 0.95])], 980)


def pine_a():
    """Aleppo pine: a leaning trunk and an open, irregular crown of tufted clumps."""
    rng = np.random.default_rng(31)
    trunk = curve([0, 0, -0.1], [0.12, 0.03, 1], 6.6, 22, [0.1, -0.15, 0.1], 0.05, rng)
    tree = kit.Tree.of_paths([trunk])
    clumps = [([0.5, 0.1, 7.1], [1.5, 1.4, 0.8]), ([1.9, 0.4, 6.1], [1.3, 1.2, 0.65]), ([-1.3, 0.5, 6.0], [1.3, 1.3, 0.65]), ([0.6, -1.7, 5.7], [1.3, 1.2, 0.6]), ([0.1, 1.9, 5.2], [1.3, 1.1, 0.6]), ([2.2, -1.0, 4.6], [1.2, 1.1, 0.55]), ([-1.6, -0.9, 4.5], [1.2, 1.2, 0.55]), ([1.5, 1.4, 4.1], [1.0, 1.0, 0.5])]
    goals = spaced(np.concatenate([ball(rng, 170, c, r, 0.1, -0.5) for c, r in clumps]), 0.27)
    tree.grow(goals, 0.17, 2.6, 0.2, (0, 0, 0.05), 0.13, rng).thicken(0.005, 2.3)
    tree.radius *= 0.17 / tree.radius[0]
    tree.radius = np.maximum(tree.radius, 0.0055)
    tree.smooth()
    buf = Buf()
    kit.limb_mesh(buf, tree, "BarkPine", 0.7, flare=0.3, lumps=0.025)
    dress(buf, rng, tree, sheet("pine"), "LeafPine", "abcdefghi", 1450, (0.95, 1.35), 0.02, (0.4, 0, 4.2), 0.5, 0.3, 0.45, 0.35, (-0.4, 0.4), rows=3, cup=0.5)
    kit.finish(buf, "pine_a", (0.4, 0, 4.5), (1, 1, 0.9), 0.22, round_=0.6, local=0.75, lumps=2)


def araucaria():
    """Norfolk Island pine: one straight mast with tiers of level branches whose ends turn up."""
    rng = np.random.default_rng(41)
    leaves, buf = sheet("araucaria"), Buf()
    top, foot = 21.0, 4.1
    line = np.linspace(-0.2, top - 0.1, 34)
    wander = np.stack([0.05 * np.sin(line * 0.35), 0.04 * np.sin(line * 0.27 + 1), line], 1)
    radius = 0.35 * np.clip(1 - line / top, 0.02, 1) ** 0.82 * (1 + 0.35 * np.exp(-np.maximum(line, 0) / 0.35))
    v, f, uv, n = tube(wander, radius, 14, 3, 1 / 0.7)
    sway = 0.25 * (np.clip(v[:, 2], 0, top) / top) ** 2
    buf.add(v, f, uv, "BarkAraucaria", n, np.stack([sway, sway * 0, sway * 0 + 1, sway * 0 + 1], 1))
    # tiers get closer toward the top
    share = np.linspace(0, 1, 19)
    tiers = foot + (top - 0.9 - foot) * (1 - (1 - share) ** 1.18)
    for k, z in enumerate(tiers):
        rel = (z - foot) / (top - foot)
        reach = 4.7 * (1 - rel) ** 0.82 + 0.25
        many = 6 if rel < 0.75 else 5
        turn0 = rng.uniform(0, 6.28)
        for b in range(many):
            if k == 0 and b % 3 == 1:
                continue  # the lowest tier has lost a few branches
            a = turn0 + b * 2 * math.pi / many + rng.normal(0, 0.09)
            size = reach * rng.uniform(0.86, 1.05)
            rise = -0.12 + 0.5 * rel + rng.normal(0, 0.04)
            branch(buf, rng, leaves, np.array([*wander_at(wander, z), z + rng.normal(0, 0.07)]), a, size, rise, rel)
    for i in range(5):  # the leading shoot
        a = i * 2.4
        v, f, uv, n, t = kit.card(leaves, "f", [*wander_at(wander, top - 0.55), top - 0.62 + 0.03 * i], [0.12 * math.cos(a), 0.12 * math.sin(a), 1], [math.cos(a), math.sin(a), 0], 1.4, 0.1, 0.5, 3)
        buf.add(v, f, uv, "LeafAraucaria", n, np.stack([0.3 + 0.3 * t, t * 0, t * 0 + 1, t * 0 + 1], 1))
    kit.finish(buf, "araucaria", (0, 0, 10), (1, 1, 2.2), 0.28, round_=0.45, local=0.8, lumps=1, floor=0.2, cover=0.45)


def wander_at(path, z):
    return [np.interp(z, path[:, 2], path[:, i]) for i in (0, 1)]


def branch(buf, rng, leaves, root, heading, size, rise, rel):
    """One level branch: a thin tapering limb with rows of rope-like branchlets on both sides."""
    out = np.array([math.cos(heading), math.sin(heading), 0])
    s = np.linspace(0, 1, 9)
    sag = -0.055 * size * np.sin(np.pi * np.minimum(s * 1.1, 1)) + 0.16 * size ** 0.8 * np.clip(s - 0.55, 0, 1) ** 1.6 * 2.2
    side = np.cross(Z, out)
    drift = rng.normal(0, 0.05) * size * s ** 2
    path = root + out * (s * size)[:, None] + Z * (s * size * rise + sag)[:, None] + side * drift[:, None]
    thick = np.linspace(0.013 + 0.0085 * size, 0.006, 9)
    pick = [0, 2, 4, 6, 8]
    v, f, uv, n = tube(path[pick], thick[pick], 4, 1, 1 / 0.7)
    base = 0.25 * (root[2] / 21) ** 2
    tt = np.repeat(s[pick], 5)
    buf.add(v, f, uv, "BarkAraucaria", n, np.stack([base + 0.5 * tt ** 2, tt * 0, tt * 0 + 1, tt * 0 + 1], 1))
    first = 0.17 if size > 2 else 0.08
    for i, t in enumerate(np.arange(first, 0.97, 0.3 / size)):
        at, d = along(path, t)
        flat = unit(np.cross(d, Z))
        scale = (0.95 + 0.6 * math.sin(math.pi * min(t + 0.12, 1) ** 0.8)) * (1 - 0.38 * rel)
        for hand in (1, -1):
            for lift in (rng.uniform(-0.4, 0.05), rng.uniform(0.1, 0.55), rng.uniform(0.6, 1.2)):
                grow = unit(flat * hand * math.cos(lift) + Z * math.sin(lift))
                v, f, uv, n, w = kit.card(leaves, "abcd"[rng.integers(4)], at + d * rng.uniform(-0.2, 0.02), grow, np.cross(d, grow), scale * rng.uniform(0.9, 1.1), rng.uniform(-0.6, 0.1) * hand, 0.0, 3, flat=True)
                sway = base + 0.5 * t ** 2 + 0.15 * w
                buf.add(v, f, uv, "LeafAraucaria", n, np.stack([sway, w * 0, w * 0 + 1, w * 0 + 1], 1))
    at, d = along(path, 0.88)
    for lean in (0.4, -0.8):
        v, f, uv, n, w = kit.card(leaves, "e", at, d + 0.1 * Z, turn(Z, d, lean), 1.15 * (1 - 0.3 * rel), -0.35, 0.0, 3, flat=True)
        buf.add(v, f, uv, "LeafAraucaria", n, np.stack([base + 0.45 + 0.2 * w, w * 0, w * 0 + 1, w * 0 + 1], 1))


def frond(buf, rng, leaves, root, heading, tilt, size, bend, dead=False):
    """An arching palm leaf: stalk, leaflet cards in a V on both sides, and the feathered end."""
    out = np.array([math.cos(heading), math.sin(heading), 0])
    path = curve(root, out * math.sin(tilt) + Z * math.cos(tilt), size, 11, -Z * bend + out * 0.2 + rng.normal(0, 0.12, 3), 0.015, rng)
    x, y, w, h = leaves.cells["rachis"]
    v, f, uv, n = tube(path, np.linspace(0.026, 0.004, 11), 4)
    uv = np.stack([x + w * (0.1 + 0.8 * np.abs(uv[:, 0] * 2 - 1)), y + h * (0.05 + 0.9 * uv[:, 1] / uv[:, 1].max())], 1) * leaves.scale / leaves.size
    tt = np.repeat(np.linspace(0, 1, 11), 5)
    brown = -1.0 if dead else 1.0
    buf.add(v, f, uv, "LeafPalm", n, np.stack([0.12 + 0.6 * tt ** 1.5, tt * 0, tt * 0 + (1 if not dead else 0.75), tt * 0 + brown], 1))
    for i, t in enumerate(np.arange(0.15, 0.93, 0.14 / size)):
        at, d = along(path, t)
        flat = unit(np.cross(d, Z if abs(d[2]) < 0.97 else out))
        top = np.cross(flat, d)
        scale = (0.52 + 0.55 * math.sin(math.pi * (0.1 + 0.7 * t))) * rng.uniform(0.92, 1.08)
        for hand in (1, -1):
            lift = rng.choice([0.25, 0.62, 0.95]) + rng.normal(0, 0.08) if not dead else rng.uniform(-0.9, 0.3)
            grow = unit(flat * hand * math.cos(lift) + top * math.sin(lift))
            cell = ("efgh" if dead else "abcd")[rng.integers(4)]
            v, f, uv, n, w = kit.card(leaves, cell, at - d * 0.09, grow, np.cross(d, grow), scale, rng.uniform(0.0, 0.4) * hand, 0.0, 3, flat=True)
            sway = 0.12 + 0.6 * t ** 1.5 + 0.12 * w
            buf.add(v, f, uv, "LeafPalm", n, np.stack([sway, w * 0, w * 0 + 1, w * 0 + 1], 1))
    if not dead:
        at, d = along(path, 0.84)
        v, f, uv, n, w = kit.card(leaves, "tip", at, d, np.cross(np.cross(d, Z), d), 1.35, 0.25, -0.35, 3)
        buf.add(v, f, uv, "LeafPalm", n, np.stack([0.7 + 0.1 * w, w * 0, w * 0 + 1, w * 0 + 1], 1))


def palm(name, seed, height, lean, green, dead):
    """Date palm: a trunk of cut leaf bases, a fountain of fronds and a skirt of dead ones."""
    rng = np.random.default_rng(seed)
    buf = Buf()
    rows = int(height / 0.0583)
    s = np.linspace(0, 1, rows)
    path = np.stack([lean * s ** 1.6, 0.03 * np.sin(4 * s), -0.1 + (height + 0.1) * s], 1)
    radius = 0.19 + 0.09 * np.exp(-s * height / 0.45) + 0.05 * kit.smooth(0.86, 0.98, s)
    around = 16
    v, f, uv, n = tube(path, radius, around, 2.0, 1 / 0.7)
    i, j = np.divmod(np.arange(len(v)), around + 1)
    high = np.where(((i // 2) + j) % 2 == 0, 1.0, 0.0) * np.where(i % 2 == 1, 1.0, 0.25)
    v = v + n * (0.022 * high * (1 + 0.9 * kit.smooth(0.8, 1, s[i])))[:, None]
    sway = 0.12 * s[i] ** 2
    buf.add(v, f, uv, "BarkPalm", n, np.stack([sway, sway * 0, 0.72 + 0.28 * high, sway * 0 + 1], 1))
    head, leaves = path[-1], sheet("palm")
    for k in range(green):
        t = (k + 0.5) / green
        tilt = 0.12 + 1.62 * t ** 0.85 + rng.normal(0, 0.07)
        root = head + [0.1 * math.cos(k * 2.39996), 0.1 * math.sin(k * 2.39996), 0.12 - 0.35 * t]
        frond(buf, rng, leaves, root, k * 2.39996 + rng.normal(0, 0.12), tilt, (2.8 + 0.9 * math.sin(math.pi * min(0.25 + t * 0.7, 1))) * rng.uniform(0.92, 1.05), 0.75 + 0.75 * t)
    for k in range(dead):
        a = k * 2.39996 + 1
        frond(buf, rng, leaves, head + [0.16 * math.cos(a), 0.16 * math.sin(a), -0.35 - 0.02 * k], a, rng.uniform(1.9, 2.3), rng.uniform(1.8, 2.5), rng.uniform(2.6, 3.4), True)
    kit.finish(buf, name, head - [0, 0, 0.8], (1, 1, 1), 0.2, round_=0.4, local=0.3, floor=0.2, cover=0.4)


def palm_a():
    palm("palm_a", 51, 7.0, 0.25, 46, 10)


def palm_b():
    palm("palm_b", 52, 6.3, -0.7, 42, 7)


def lay(buf, rng, leaves, mat, cell, at, scale, height=0.012):
    """A flat card on the ground (fallen bracts); keeps its own upward normal."""
    a = rng.uniform(0, 6.28)
    v, f, uv, n, _ = kit.card(leaves, cell, [at[0], at[1], height], [math.cos(a), math.sin(a), 0], Z, scale, 0, 0, 2)
    buf.add(v, f, uv, mat, Z, (0, 0, 1, 0))


def bougainvillea_wall():
    """A climber on a wall: flat back at x = 0, 3 m along y, arching shoots at the top."""
    rng = np.random.default_rng(61)
    leaves, buf = sheet("bougainvillea"), Buf()

    def depth(y, z):
        bumps = 0.5 + 0.28 * np.sin(2.6 * y + 0.8) * np.sin(2.1 * z + 0.4) + 0.2 * np.sin(5.3 * y + 2 * z)
        edge = kit.smooth(1.5, 1.05, np.abs(y)) * kit.smooth(2.6, 1.9, z + 0.25 * np.sin(3.1 * y))
        return (0.12 + 0.42 * bumps) * (0.35 + 0.65 * edge) * kit.smooth(0.15, 0.9, z)

    y, z = rng.uniform(-1.42, 1.42, 1500), 0.25 + 2.2 * rng.random(1500) ** 0.8
    x = np.clip(depth(y, z) * rng.uniform(0.35, 1.0, 1500), 0.03, None)
    inside = z < 2.0 + 0.15 * np.sin(3.1 * y) - 0.5 * (np.abs(y) / 1.5) ** 4
    goals = spaced(np.stack([x * 0.6, y, z], 1)[inside], 0.24)
    tree = kit.Tree.of_paths([curve([0.1, a, -0.05], [0.0, b, 1], 0.9, 8, [0, 0, 0.2], 0.1, rng) for a, b in ((-0.25, -0.5), (-0.12, 0.5), (0.3, 0.8))])
    tree.grow(goals, 0.09, 1.2, 0.12, (0, 0, 0.1), 0.15, rng).thicken(0.003, 2.2)
    tree.radius *= 0.035 / tree.radius.max()
    tree.radius = np.maximum(tree.radius, 0.003)
    tree.pos[:, 0] = np.maximum(tree.pos[:, 0], 0.03)
    tree.smooth()
    kit.limb_mesh(buf, tree, "BarkBroadleaf", 0.3, least=0.0045)
    many = 1050
    for i in range(many):
        y, z = 2.7 * ((i * 0.618034) % 1) - 1.35, 0.1 + 2.1 * ((i * 0.7548777) % 1) ** 0.9
        if z > 2.02 + 0.15 * math.sin(3.1 * y) - 0.5 * (abs(y) / 1.5) ** 4:
            continue
        inner = rng.random() < 0.3
        x = max(0.02, float(depth(y, z)) * (rng.uniform(0.1, 0.5) if inner else rng.uniform(0.7, 1.0)) - 0.12)
        top = float(kit.smooth(1.5, 2.1, z))
        axis = unit(np.array([0.75, 0.35 * y / 1.5, 0.05 + 0.75 * top]) + rng.normal(0, 0.45, 3))
        axis[0] = max(axis[0], 0.15)
        patch = 0.5 + 0.33 * math.sin(2.3 * y + 1.4 * z) + 0.25 * math.sin(4.1 * y - 2.2 * z + 1)
        flower = not inner and rng.random() < patch + 0.15 * top
        v, f, uv, n, t = kit.card(leaves, ("cde" if flower else "ab")[rng.integers(3 if flower else 2)], [x, y, z], axis, rng.normal(0, 1, 3) + Z * 0.6, rng.uniform(0.45, 0.75) + 0.25 * top * rng.random(), rng.uniform(0.3, 1.7), 0.5, 3, rng.random() < 0.5, 0.06, rng.random() < 0.3)
        v[:, 0] = np.maximum(v[:, 0], 0.012)
        buf.add(v, f, uv, "LeafBougainvillea", n, np.stack([0.15 + 0.5 * t, t * 0, t * 0 + 1, t * 0 + 1], 1))
    for i in range(9):
        lay(buf, rng, leaves, "LeafBougainvillea", "f", [rng.uniform(0.35, 0.6) + 0.35 * (i % 3 == 0), 0.33 * i - 1.35], rng.uniform(1.0, 1.5), 0.006 + 0.001 * i)
    kit.finish(buf, "bougainvillea_wall", (-1.2, 0, 1.0), (1, 1.3, 1.3), 0.12, round_=0.55, local=0.6, lumps=2)


def bush(name, seed, atlas, mat, names, height, wide, cards, size, stems=6, bark="BarkBroadleaf", up=0.35, out=0.5, gap=0.17, hollow=0.45, low=0.12, **options):
    """A shrub: several stems from one foot, growing into a dome."""
    rng = np.random.default_rng(seed)
    tree = kit.Tree.of_paths([curve([0.05 * math.cos(a), 0.05 * math.sin(a), -0.04], [0.5 * math.cos(a), 0.5 * math.sin(a), 1], height * 0.35, 5, (0, 0, 0), 0.1, rng) for a in rng.uniform(0, 1, stems) + np.arange(stems) * 6.28 / stems])
    dome = ball(rng, 1400, [0, 0, height * low], [wide / 2 * 0.8, wide / 2 * 0.8, height * (0.86 - low)], hollow, 0.0)
    bumpy = dome * (1 + 0.16 * np.sin(4.2 * dome[:, :1] / wide + seed) * np.sin(5 * dome[:, 1:2] / wide + 1) * [1, 1, 1.2])
    tree.grow(spaced(bumpy, gap), 0.08, 1.0, gap * 0.7, (0, 0, 0.12), 0.14, rng).thicken(0.0028, 2.2)
    tree.radius *= 0.02 / tree.radius.max()
    tree.radius = np.maximum(tree.radius, 0.0025)
    tree.smooth()
    buf = Buf()
    kit.limb_mesh(buf, tree, bark, 0.3, least=0.0045)
    dress(buf, rng, tree, sheet(atlas), mat, names, cards, size, 0.008, (0, 0, height * 0.2), 0.4, out, up, 0.35, foot=0.05, **options)
    return buf, rng


def bougainvillea_bush():
    buf, rng = bush("bougainvillea_bush", 62, "bougainvillea", "LeafBougainvillea", "acdeb", 1.65, 1.8, 420, (0.5, 0.8), stems=8, low=0.08, rows=3, curl=(0.2, 1.5))
    for i in range(3):
        lay(buf, rng, sheet("bougainvillea"), "LeafBougainvillea", "f", rng.uniform(-0.9, 0.9, 2), 0.9, 0.008 + 0.002 * i)
    kit.finish(buf, "bougainvillea_bush", (0, 0, 0.5), (1, 1, 1), 0.13)


def oleander():
    """Upright leafy shoots from one foot, the upper ones in flower."""
    rng = np.random.default_rng(71)
    leaves, buf = sheet("oleander"), Buf()
    for i in range(34):
        a, r = i * 2.39996, math.sqrt((i + 0.5) / 34)
        lean = 0.75 * r + rng.normal(0, 0.05)
        path = curve([0.14 * r * math.cos(a), 0.14 * r * math.sin(a), -0.04], [math.cos(a) * lean, math.sin(a) * lean, 1], (1.75 - 0.45 * r ** 2) * rng.uniform(0.82, 1.05), 8, [0, 0, 0.35 - 0.5 * r], 0.05, rng)
        v, f, uv, n = tube(path[[0, 3, 7]], [0.012, 0.009, 0.005], 3, 1, 3)
        buf.add(v, f, uv, "BarkBroadleaf", n, np.stack([np.repeat([0, 0.1, 0.35], 4), *np.zeros((1, 12)), *np.ones((2, 12))], 1))
        for t in (0.3, 0.5, 0.68, 0.84, 0.97):
            at, d = along(path, t)
            if at[2] < 0.25:
                continue
            axis = unit(d + 0.45 * unit([math.cos(a), math.sin(a), 0]) * r + rng.normal(0, 0.28, 3))
            name = ("efgh" if t > 0.9 and rng.random() < 0.8 else "abcd")[rng.integers(4)]
            v, f, uv, n, w = kit.card(leaves, name, at, axis, rng.normal(0, 1, 3) + Z * 0.3, rng.uniform(0.72, 0.95), rng.uniform(-0.1, 0.7), 0.4, 4, rng.random() < 0.5, 0.08)
            buf.add(v, f, uv, "LeafOleander", n, np.stack([0.35 * t + 0.4 * w, w * 0, w * 0 + 1, w * 0 + 1], 1))
    kit.finish(buf, "oleander", (0, 0, 0.7), (1, 1, 1.2), 0.15, round_=0.6)


def shrub_a():
    kit.finish(bush("shrub_a", 81, "shrub", "LeafShrub", "ab", 0.9, 1.1, 400, (0.42, 0.66), stems=9, low=0.05, gap=0.15, rows=3)[0], "shrub_a", (0, 0, 0.3), (1, 1, 0.9), 0.1)


def shrub_b():
    kit.finish(bush("shrub_b", 82, "shrub", "LeafShrub", "cd", 0.85, 1.05, 420, (0.4, 0.62), stems=9, low=0.05, gap=0.15, rows=3, up=0.5, out=0.4, curl=(-0.2, 0.5))[0], "shrub_b", (0, 0, 0.25), (1, 1, 0.9), 0.1)


def hedge():
    """A clipped but ragged block, 2 m along x, that tiles: twigs cross the ends evenly."""
    rng = np.random.default_rng(83)
    leaves, buf = sheet("shrub"), Buf()
    half_y, top = 0.34, 1.45
    girth = 2 * top + 2 * half_y
    for i in range(620):
        x, s, deep = (i * 0.618034 % 1) * 2 - 1, (i + rng.random()) / 620 * girth, rng.random() ** 1.5
        if s < top or s > top + 2 * half_y:
            hand = 1 if s < top else -1
            z = s if hand > 0 else girth - s
            p, away = np.array([x, hand * half_y, max(z, 0.08)]), np.array([0, hand, 0.12])
        else:
            p, away = np.array([x, half_y - (s - top), top]), np.array([0, 0, 1.0])
        wave = 0.05 * math.sin(math.pi * x * 2 + 3 * p[2]) + 0.04 * math.sin(math.pi * x * 3 + 5 * p[1])
        p = p + away * (wave - 0.3 * deep)
        axis = unit(away + Z * 0.55 + rng.normal(0, 0.4, 3))
        v, f, uv, n, t = kit.card(leaves, "ef"[rng.integers(2)], p, axis, rng.normal(0, 1, 3) + away, rng.uniform(0.42, 0.64) * (1.15 if rng.random() < 0.08 else 1), rng.uniform(-0.2, 0.7), 0.4, 3, rng.random() < 0.5, 0.18, rng.random() < 0.5)
        buf.add(v, f, uv, "LeafShrub", n, np.stack([0.1 + 0.3 * t, t * 0, t * 0 + 1, t * 0 + 1], 1))
    for x in np.linspace(-0.85, 0.85, 7):
        path = curve([x, rng.normal(0, 0.06), -0.04], [rng.normal(0, 0.12), rng.normal(0, 0.12), 1], 1.3, 6, (0, 0, 0), 0.08, rng)
        v, f, uv, n = tube(path, np.linspace(0.022, 0.006, 6), 4, 1, 3)
        buf.add(v, f, uv, "BarkBroadleaf", n)
    kit.finish(buf, "hedge", (0, 0, 0.8), (3, 1, 1.4), 0.12, round_=0.55, local=0.7, lumps=2)


def tuft(name, seed, spread, names, tall):
    """Dry grass: crossing fans of blades."""
    rng = np.random.default_rng(seed)
    leaves, buf = sheet("grass"), Buf()
    for i, cell in enumerate(names):
        a, r = i * 2.39996 + rng.normal(0, 0.2), spread * math.sqrt((i + 0.3) / len(names))
        out = np.array([math.cos(a), math.sin(a), 0])
        low = cell == "low"
        face = out if not low else turn(out, Z, 0.4)
        v, f, uv, n, t = kit.card(leaves, cell, out * r, Z + out * (0.12 + 2 * r), face, tall * rng.uniform(0.75, 1.05) * (0.42 if low else 1), rng.uniform(-0.6, -0.1), 0.35, 3 if low else 4, foot=0.006)
        buf.add(v, f, uv, "LeafGrass", n, np.stack([t ** 1.5, t * 0, 0.55 + 0.45 * t, t * 0 + 1], 1))
    kit.finish(buf, name, (0, 0, -0.25), (1, 1, 1), 0.08, round_=0.75, local=0.0, floor=0.45)


def grass_tuft_a():
    tuft("grass_tuft_a", 91, 0.07, ["a", "b", "c", "d", "e", "a", "c", "low", "e", "b", "low", "d"], 0.95)


def grass_tuft_b():
    tuft("grass_tuft_b", 92, 0.13, ["c", "low", "d", "a", "low", "e", "b", "low", "c", "d", "low", "a", "e"], 0.82)


def weeds():
    """A rosette and a few upright weeds, as in a crack of the pavement."""
    rng = np.random.default_rng(93)
    leaves, buf = sheet("grass"), Buf()
    homes = [([-0.1, 0.04], 0.45), ([0.09, -0.08], 0.33)]
    for at, scale in homes:
        v, f, uv, n, _ = kit.card(leaves, "rosette", [at[0] - 0.2 * scale, at[1], 0.012], X, Z, scale, 0, -0.15, 3)
        buf.add(v, f, uv, "LeafGrass", Z, (0.05, 0, 0.9, 0))
    for i, cell in enumerate(["w", "x", "y", "z", "w", "y", "x", "z"]):
        a = i * 2.39996
        out = np.array([math.cos(a), math.sin(a), 0])
        p = np.array([*homes[i % 2][0], 0]) + out * rng.uniform(0.01, 0.04)
        v, f, uv, n, t = kit.card(leaves, cell, p, Z + out * 0.5, out, rng.uniform(0.6, 0.95), -0.5, 0.35, 3, foot=0.004)
        buf.add(v, f, uv, "LeafGrass", n, np.stack([0.6 * t, t * 0, 0.6 + 0.4 * t, t * 0 + 1], 1))
    kit.finish(buf, "weeds", (0, 0, -0.15), (1, 1, 1), 0.06, round_=0.7, local=0.0, floor=0.5)


def pot(buf, profile, white, sides=28):
    """A turned clay pot from (radius, height) pairs, with earth inside. White ones are limewashed."""
    p = np.asarray(profile, float)
    d = unit(np.gradient(p, axis=0))
    u0 = 0.5 if white else 0.0
    a = np.linspace(0, 2 * math.pi, sides + 1)
    ring = np.stack([np.cos(a), np.sin(a)], 1)
    v = np.concatenate([np.hstack([ring * r, np.full((sides + 1, 1), z)]) for r, z in p])
    n = np.concatenate([np.hstack([ring * dz, np.full((sides + 1, 1), -dr)]) for dr, dz in d])
    size = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    uv = np.stack(np.broadcast_arrays(u0 + 0.01 + 0.48 * a[None] / 6.2832, 0.27 + 0.72 * (size / max(size[-1], 0.75))[:, None]), -1).reshape(-1, 2)
    buf.add(v, kit.grid_faces(len(p), sides + 1), uv, "PotClay", n, (0, 0, 1, 1))
    r, z = p[-1][0] + 0.004, p[-1][1] + 0.01
    earth = np.concatenate([[[0, 0, z + 0.015]], np.hstack([ring[:-1] * r, np.full((sides, 1), z)])])
    fan = [[0, i + 1, (i + 1) % sides + 1] for i in range(sides)]
    buf.add(earth, fan, [0.12, 0.12] + earth[:, :2] * 0.45, "PotClay", Z, (0, 0, 0.7, 1))
    return z


def plant_cards(buf, rng, leaves, names, foot, many, spread, scale, tilt=(0.1, 0.9), curl=(-0.2, 0.6), cup=0.4, lift=0.0):
    for i in range(many):
        a, k = i * 2.39996, (i + 0.5) / many
        out = np.array([math.cos(a), math.sin(a), 0])
        lean = tilt[0] + (tilt[1] - tilt[0]) * k + rng.normal(0, 0.06)
        v, f, uv, n, t = kit.card(leaves, names[i % len(names)], foot + out * spread * k + Z * lift * (1 - k), out * math.sin(lean) + Z * math.cos(lean), turn(out, Z, rng.normal(0, 0.7)) + 0.2 * Z, rng.uniform(*scale), rng.uniform(*curl), cup, 4, rng.random() < 0.5, 0.01)
        buf.add(v, f, uv, "LeafPot", n, np.stack([0.25 * t, t * 0, 0.6 + 0.4 * t, t * 0 + 1], 1))


def pot_a():
    """Terracotta with a red geranium."""
    rng = np.random.default_rng(101)
    buf, leaves = Buf(), sheet("pot")
    z = pot(buf, [(0.11, 0), (0.115, 0.004), (0.15, 0.2), (0.163, 0.27), (0.182, 0.275), (0.186, 0.285), (0.186, 0.325), (0.18, 0.332), (0.164, 0.332), (0.158, 0.325), (0.155, 0.295)], False)
    foot = np.array([0, 0, z])
    plant_cards(buf, rng, leaves, ["ger1", "ger2", "ger3"], foot, 22, 0.1, (0.85, 1.15), (0.05, 1.45), lift=0.05)
    plant_cards(buf, rng, leaves, ["red"], foot + [0, 0, 0.14], 9, 0.09, (0.85, 1.05), (0.05, 0.75), (0, 0.3), 0.5)
    kit.finish(buf, "pot_a", (0, 0, z), (1, 1, 1), 0.05, round_=0.5, local=0.2, floor=0.3)


def pot_b():
    """A limewashed tin-shaped pot with a round basil, the usual doorstep plant."""
    rng = np.random.default_rng(102)
    buf, leaves = Buf(), sheet("pot")
    z = pot(buf, [(0.125, 0), (0.13, 0.004), (0.145, 0.12), (0.155, 0.24), (0.168, 0.246), (0.17, 0.256), (0.17, 0.285), (0.164, 0.29), (0.15, 0.29), (0.145, 0.285), (0.142, 0.255)], True)
    for i in range(46):
        out = unit([math.cos(i * 2.39996), math.sin(i * 2.39996), 0.02 + 1.6 * ((i + 0.5) / 46)])
        v, f, uv, n, t = kit.card(leaves, ["basil1", "basil2"][i % 2], np.array([0, 0, z + 0.06]) + out * rng.uniform(0.0, 0.07), out + rng.normal(0, 0.18, 3), rng.normal(0, 1, 3), rng.uniform(0.6, 0.76), rng.uniform(-0.2, 0.4), 0.4, 3, foot=0.02)
        buf.add(v, f, uv, "LeafPot", n, np.stack([0.15 * t, t * 0, 0.45 + 0.55 * t, t * 0 + 1], 1))
    kit.finish(buf, "pot_b", (0, 0, z + 0.05), (1, 1, 1), 0.04, round_=0.6, local=0.0, floor=0.3)


def pot_c():
    """A big belly jar with an agave."""
    rng = np.random.default_rng(103)
    buf, leaves = Buf(), sheet("pot")
    z = pot(buf, [(0.13, 0), (0.138, 0.005), (0.19, 0.1), (0.222, 0.2), (0.228, 0.28), (0.21, 0.36), (0.182, 0.4), (0.18, 0.41), (0.21, 0.425), (0.214, 0.44), (0.208, 0.452), (0.18, 0.452), (0.17, 0.44), (0.166, 0.415)], False, 32)
    x, y, w, h = leaves.cells["agave"]
    for i in range(26):
        k, a = (i + 0.5) / 26, i * 2.39996
        out = np.array([math.cos(a), math.sin(a), 0])
        lean = 0.1 + 1.25 * k
        size = (0.3 + 0.16 * math.sin(math.pi * min(k + 0.25, 1))) * rng.uniform(0.92, 1.05)
        v, f, uv, n = strip(size, 0.085, 7, 3, -0.45 * k + rng.normal(0, 0.06), 0.42, taper=[0.62, 0.88, 1, 0.98, 0.8, 0.45, 0.05])
        m = frame(out * math.sin(lean) + Z * math.cos(lean), Z * math.sin(lean) - out * math.cos(lean))
        st = (np.array([x + w / 2, y]) + (uv - [0.5, 0]) * [0.085, h * 0.96]) * leaves.scale / leaves.size
        base = np.array([0, 0, z + 0.02 + 0.05 * (1 - k)]) + out * 0.02
        buf.add(v @ m.T + base, f, st, "LeafPot", n @ m.T, np.stack([uv[:, 1] * 0.04, uv[:, 1] * 0, 0.45 + 0.55 * uv[:, 1], uv[:, 1] * 0], 1))
    kit.finish(buf, "pot_c", (0, 0, z), (1, 1, 1), 0.05, floor=0.35)


BUILDERS = [araucaria, olive_a, olive_b, tamarisk_a, tamarisk_b, broadleaf_a, broadleaf_b, palm_a, palm_b, pine_a, bougainvillea_wall, bougainvillea_bush,
            oleander, shrub_a, shrub_b, hedge, grass_tuft_a, grass_tuft_b, weeds, pot_a, pot_b, pot_c]


def compose_bark_olive():
    """The two scanned olive trunks (left, one above the other) and a strip of their branch bark (right)."""
    out = {"col": np.zeros((2048, 2048, 3)), "nor": np.zeros((2048, 2048, 3)), "orm": np.zeros((2048, 2048, 3))}
    for role, key in (("col", "diff"), ("nor", "nor_gl"), ("orm", "arm")):
        for i, scan in enumerate(("island_tree_01", "island_tree_02")):
            trunk = min((kit.CACHE / "models" / scan / "textures").glob(f"{scan}_{key}_*k.jpg"))
            out[role][1024 * i:1024 * (i + 1), :1536] = kit.load_pixels(trunk, (1536, 1024))[..., :3]
        wood = kit.load_pixels(kit.scan_image("island_tree_01", key, "_branches"), (512, 512))[..., :3]
        out[role][:, 1536:] = np.tile(wood, (4, 1, 1))
    col = lin(*np.moveaxis(out["col"] * 255, -1, 0)).transpose(1, 2, 0)
    grey = col.mean(-1, keepdims=True)
    col = np.clip((grey + (col - grey) * 0.55) * 1.7 * [1.02, 1.0, 0.95], 0, 1)  # old olive bark is pale grey
    out["orm"][..., 2] = 0
    kit.save_webp("veg_bark_olive_col", kit.to_srgb(col), 86)
    kit.save_webp("veg_bark_olive_nor", out["nor"], 86)
    kit.save_webp("veg_bark_olive_orm", kit.half(out["orm"]), 82)


def compose_clay():
    """Pot surface: terracotta (left half), limewash over terracotta (right half), earth in the lower corner."""
    n = 1024
    maps = {}
    for role, key in (("col", "diff"), ("nor", "nor_gl"), ("rough", "rough")):
        px = kit.load_pixels(kit.scan_image("potted_plant_01", key, "_pot"), (2048, 2048))[..., :3]
        clay = px[40:40 + n, 30:30 + n // 2]
        earth = px[2048 - 400:2048 - 40, 60:420]
        both = np.concatenate([clay, clay[:, ::-1] if role != "nor" else clay], 1)
        both[30:30 + 180, 30:30 + 180] = earth[::2, ::2]
        both[30:30 + 180, n // 2 + 30:n // 2 + 210] = earth[::2, ::2]
        maps[role] = both.copy()
    up = np.linspace(0, 1, n)[:, None]
    lime = np.zeros((n, n))
    wear = kit.noise(n, 5, 1.5) + 0.35 * (kit.noise(n, 6, 0.9) - 0.5)
    lime[:, n // 2:] = kit.smooth(0.17, 0.22, wear - 0.1 * kit.smooth(0.42, 0.28, up))[:, n // 2:]
    lime[:int(0.25 * n)] = 0
    col = lin(*np.moveaxis(maps["col"] * 255, -1, 0)).transpose(1, 2, 0)
    stain = 1 - 0.22 * kit.smooth(0.55, 0.8, kit.noise(n, 7, 1.8)) - 0.25 * kit.smooth(0.42, 0.27, up)
    white = lin(236, 232, 222) * (stain * (0.9 + 0.2 * kit.noise(n, 8, 0.8)))[..., None]
    col = col * (1 - lime[..., None]) + white * lime[..., None]
    rough = maps["rough"][..., 0] * (1 - lime) + 0.92 * lime
    kit.save_webp("veg_clay_col", kit.to_srgb(col), 88)
    kit.save_webp("veg_clay_nor", maps["nor"], 86)
    kit.save_webp("veg_clay_orm", np.dstack([np.ones((n, n)), rough, np.zeros((n, n))]), 82)


COMPOSED = {"bark_olive": compose_bark_olive, "clay": compose_clay}


def bake(name):
    kit.reset()
    size, metres, cell = ATLASES[name]
    buf = Buf()
    specs = globals()[f"atlas_{name}"](buf, np.random.default_rng(7), cell)
    kit.bake_atlas(f"veg_{name}", buf, specs, size, metres)


# --- materials ----------------------------------------------------------------------------------

# name: (shader, texture set, uniforms that differ from the shader's defaults)
MATERIALS = {
    "LeafOlive": ("foliage", "olive", {"through": 0.45, "sway_metres": 0.05}),
    "LeafBroadleaf": ("foliage", "broadleaf", {"through": 0.8, "shine": 0.22, "sway_metres": 0.04}),
    "LeafTamarisk": ("foliage", "tamarisk", {"through": 0.8, "shine": 0.1, "sway_metres": 0.13, "far_fill": 0.12, "wrap": 0.5}),
    "LeafPine": ("foliage", "pine", {"through": 0.6, "shine": 0.1, "sway_metres": 0.05, "far_fill": 0.05, "wrap": 0.45}),
    "LeafAraucaria": ("foliage", "araucaria", {"through": 0.4, "shine": 0.12, "sway_metres": 0.12, "flutter_metres": 0.002, "wrap": 0.45}),
    "LeafPalm": ("foliage", "palm", {"through": 0.7, "shine": 0.14, "sway_metres": 0.1, "flutter_metres": 0.008}),
    "LeafBougainvillea": ("foliage", "bougainvillea", {"tint": (1.1, 1.0, 1.22), "normal_depth": 1.5, "variation": 0.22, "through": 0.9, "shine": 0.15, "sway_metres": 0.05, "through_tint": (1.3, 1.1, 0.8)}),
    "LeafOleander": ("foliage", "oleander", {"through": 0.7, "sway_metres": 0.06, "through_tint": (1.3, 1.25, 0.65)}),
    "LeafShrub": ("foliage", "shrub", {"through": 0.7, "shine": 0.1, "sway_metres": 0.03}),
    "LeafGrass": ("foliage", "grass", {"through": 0.8, "shine": 0.1, "sway_metres": 0.05, "through_tint": (1.25, 1.15, 0.6), "far_fill": 0.15}),
    "LeafPot": ("foliage", "pot", {"through": 0.7, "sway_metres": 0.02, "flutter_metres": 0.002, "through_tint": (1.3, 1.25, 0.6)}),
    "BarkOlive": ("bark", "bark_olive", {"brightness": 1.3, "sway_metres": 0.05}),
    "BarkBroadleaf": ("bark", "bark_broadleaf", {"brightness": 1.7, "saturation": 0.7, "sway_metres": 0.04}),
    "BarkTamarisk": ("bark", "bark_tamarisk", {"brightness": 1.6, "saturation": 0.6, "sway_metres": 0.13}),
    "BarkPine": ("bark", "bark_pine", {"brightness": 1.3, "saturation": 0.7, "sway_metres": 0.05}),
    "BarkAraucaria": ("bark", "bark_broadleaf", {"brightness": 1.35, "saturation": 0.6, "normal_depth": 1.4, "sway_metres": 0.12}),
    "BarkPalm": ("bark", "bark_palm", {"brightness": 1.7, "normal_depth": 0.8, "sway_metres": 0.1}),
    "PotClay": ("bark", "clay", {"sway_metres": 0.0, "occlusion": 0.6}),
}


def as_godot(key, value):
    if not isinstance(value, tuple):
        return value
    return f"Color{(*value, 1.0)}" if key == "tint" else f"Vector3{value}"


def write_material(name, shader, maps, values):
    """One ShaderMaterial as text; edit MATERIALS, not the file."""
    out = kit.ROOT / "godot" / "materials"
    roles = {"albedo_map": "col", "normal_map": "nor", "orm_map": "orm"}
    head = [f'[gd_resource type="ShaderMaterial" load_steps={len(roles) + 2} format=3]', "", f'[ext_resource type="Shader" path="res://shaders/{shader}.gdshader" id="shader"]']
    head += [f'[ext_resource type="Texture2D" path="res://textures/veg_{maps}_{role}.webp" id="{role}"]' for role in roles.values()]
    body = ["", "[resource]", "render_priority = 0", 'shader = ExtResource("shader")']
    body += [f'shader_parameter/{key} = ExtResource("{role}")' for key, role in roles.items()]
    body += [f"shader_parameter/{key} = {as_godot(key, val)}" for key, val in values.items()]
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{name}.tres").write_text("\n".join(head + body) + "\n")


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    steps = [a for a in args if a in ("atlas", "model", "material")] or ["atlas", "model", "material"]
    names = [a for a in args if a not in steps]
    if "atlas" in steps:
        for name in ATLASES:
            if not names or name in names:
                print("atlas", name)
                bake(name)
        for name, compose in COMPOSED.items():
            if not names or name in names:
                kit.reset()
                compose()
    if "model" in steps:
        for build in BUILDERS:
            if not names or build.__name__ in names:
                kit.reset()
                build()
    if "material" in steps:
        for name, spec in MATERIALS.items():
            write_material(name, *spec)


main()
