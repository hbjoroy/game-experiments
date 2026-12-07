#!/usr/bin/env python3
"""Convert an OpenStreetMap extract of Parikia into the game's world.json.

    python3 assets/scripts/osm_to_world.py                     # uses the defaults below
    python3 assets/scripts/osm_to_world.py --preview out.png   # also draws a top-down map (needs Pillow)

Inputs
    assets/source/parikia.osm.gz   raw OSM XML, fetched with
        curl -o parikia.osm "https://api.openstreetmap.org/api/0.6/map?bbox=25.1440,37.0815,25.1570,37.0895"
        gzip -9 parikia.osm
    assets/source/story.json       hand-authored places and people (real-world coordinates)
    assets/source/dem/terrarium-15-<x>-<y>.png
                                   elevation tiles ("Terrain Tiles" on AWS Open Data, Terrarium encoding):
        curl -o terrarium-15-18672-12744.png https://s3.amazonaws.com/elevation-tiles-prod/terrarium/15/18672/12744.png
        curl -o terrarium-15-18673-12744.png https://s3.amazonaws.com/elevation-tiles-prod/terrarium/15/18673/12744.png

Output
    assets/export/world.json       local metric coordinates: x = east, y = north, metres from ORIGIN.

Map data (c) OpenStreetMap contributors, ODbL 1.0. Elevation: Terrain Tiles (Mapzen, AWS Open Data),
built from SRTM, EU-DEM (Copernicus), GMTED2010 and ETOPO1. Only the standard library is required.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import base64
import struct
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent

BBOX = (25.1440, 37.0815, 25.1570, 37.0895)  # min lon, min lat, max lon, max lat
ORIGIN = (37.0855, 25.1505)  # lat, lon — roughly between the windmill and Ekatontapiliani
LEVEL_HEIGHT = 3.1
PARAPET = 0.45
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(ORIGIN[0]))

# Elevation: heights are metres above the sea surface (z = 0). Quays and streets never go below
# LAND_MIN, so the sea always sits a little below the waterfront.
DEM_CELL = 4.0
DEM_ZOOM = 15
LAND_MIN = 0.9
HEIGHT_OFFSET = -50.0  # stored as centimetres above this, in u16
# Roofs on a slope: the uphill wall keeps at least this much height above its ground.
MIN_UPHILL_WALL = 2.4

PATH_KINDS = {
    "secondary": ("Road", 7.0),
    "tertiary": ("Road", 6.0),
    "unclassified": ("Road", 5.0),
    "residential": ("Street", 4.0),
    "living_street": ("Street", 3.5),
    "service": ("Street", 3.5),
    "pedestrian": ("Alley", 3.0),
    "footway": ("Alley", 2.2),
    "steps": ("Steps", 2.0),
    "track": ("Street", 3.0),
}


# What a path is paved with. OSM `surface` where tagged; otherwise by kind, following Commons photos
# of Parikia: lanes, steps and squares are slate flags with whitewashed joints, side streets are
# patched concrete, through roads are asphalt.
SURFACES = {
    "sett": "Flagstone",
    "paving_stones": "Flagstone",
    "stone": "Flagstone",
    "asphalt": "Asphalt",
    "concrete": "Concrete",
    "paved": None,  # "some hard surface": fall back to the kind's default
    "unpaved": "Earth",
    "compacted": "Earth",
    "dirt": "Earth",
    "ground": "Earth",
    "gravel": "Earth",
}
DEFAULT_SURFACE = {"Road": "Asphalt", "Street": "Concrete", "Alley": "Flagstone", "Steps": "Flagstone"}
MAIN_ROADS = ("secondary", "tertiary", "unclassified")
SIDEWALK_WIDTH = 1.6


def path_surface(highway: str, kind: str, tags: dict[str, str]) -> str:
    if highway == "track":
        return "Earth"
    return SURFACES.get(tags.get("surface", ""), None) or DEFAULT_SURFACE[kind]


def sidewalk_sides(highway: str, tags: dict[str, str]) -> str:
    """OSM `sidewalk` (both/left/right/no/separate) where tagged; main roads default to both."""
    left = tags.get("sidewalk:left")
    right = tags.get("sidewalk:right")
    if left or right:
        both = left == "yes" and right == "yes"
        return "Both" if both else "Left" if left == "yes" else "Right" if right == "yes" else "None"
    side = tags.get("sidewalk", "both" if highway in MAIN_ROADS else "no")
    return {"both": "Both", "left": "Left", "right": "Right"}.get(side, "None")


def to_local(lat: float, lon: float) -> tuple[float, float]:
    return (round((lon - ORIGIN[1]) * M_PER_DEG_LON, 2), round((lat - ORIGIN[0]) * M_PER_DEG_LAT, 2))


def signed_area(poly: list[tuple[float, float]]) -> float:
    return 0.5 * sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1]))


def centroid(poly: list[tuple[float, float]]) -> tuple[float, float]:
    return (round(sum(p[0] for p in poly) / len(poly), 2), round(sum(p[1] for p in poly) / len(poly), 2))


def ccw(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
    return poly if signed_area(poly) > 0 else list(reversed(poly))


def dedupe(poly: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Drop the closing point and consecutive duplicates."""
    pts = poly[:-1] if len(poly) > 1 and poly[0] == poly[-1] else poly
    return [p for i, p in enumerate(pts) if p != pts[i - 1]] if pts else []


def stable_unit(key: str) -> float:
    """Deterministic pseudo-random number in [0, 1) from a string (so heights never change between runs)."""
    return int(hashlib.sha256(key.encode()).hexdigest()[:8], 16) / 0x1_0000_0000


def building_height(way_id: str, tags: dict[str, str], area: float) -> float:
    if "height" in tags:
        try:
            return float(tags["height"].split()[0])
        except ValueError:
            pass
    if "building:levels" in tags:
        try:
            return float(tags["building:levels"]) * LEVEL_HEIGHT + PARAPET
        except ValueError:
            pass
    kind = tags.get("building", "yes")
    if kind == "church" or tags.get("amenity") == "place_of_worship":
        return 7.5 if area > 150 else 5.0
    if tags.get("man_made") == "windmill":
        return 6.5
    # Parikia's old town: mostly one or two storeys; bigger footprints lean to two.
    two = stable_unit(way_id) < (0.35 if area < 60 else 0.6)
    return (2 if two else 1) * LEVEL_HEIGHT + PARAPET


def building_kind(tags: dict[str, str]) -> str:
    if tags.get("man_made") == "windmill":
        return "Windmill"
    if tags.get("building") == "church" or tags.get("amenity") == "place_of_worship":
        return "Church"
    if tags.get("historic") == "castle":
        return "Castle"
    return "House"


# --- coastline → land polygon -------------------------------------------------------------


def clip_segment(p, q, rect):
    """Liang–Barsky: the part of segment p→q inside rect, or None."""
    (x0, y0), (x1, y1) = p, q
    xmin, ymin, xmax, ymax = rect
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0 - xmin), (dx, xmax - x0), (-dy, y0 - ymin), (dy, ymax - y0)):
        if pk == 0:
            if qk < 0:
                return None
        else:
            t = qk / pk
            if pk < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
    if t0 > t1:
        return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def boundary_param(p, rect) -> float:
    """Position along the rect perimeter, counter-clockwise from the bottom-left corner."""
    xmin, ymin, xmax, ymax = rect
    w, h = xmax - xmin, ymax - ymin
    x, y = p
    eps = 1e-6
    if abs(y - ymin) < eps:
        return x - xmin
    if abs(x - xmax) < eps:
        return w + (y - ymin)
    if abs(y - ymax) < eps:
        return w + h + (xmax - x)
    return 2 * w + h + (ymax - y)


def land_polygon(coast: list[tuple[float, float]], rect) -> list[tuple[float, float]]:
    """Clip the coastline to rect and close it along the boundary. OSM puts land on the left."""
    runs, current = [], []
    for p, q in zip(coast, coast[1:]):
        seg = clip_segment(p, q, rect)
        if seg is None:
            if current:
                runs.append(current)
                current = []
            continue
        a, b = seg
        if not current:
            current = [a]
        elif current[-1] != a:
            runs.append(current)
            current = [a]
        current.append(b)
        if b != q:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    run = max(runs, key=len)
    xmin, ymin, xmax, ymax = rect
    corners = [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
    perimeter = 2 * ((xmax - xmin) + (ymax - ymin))
    start, end = boundary_param(run[-1], rect), boundary_param(run[0], rect)
    span = (end - start) % perimeter
    # Walk counter-clockwise from the exit point back to the entry point (land stays on the left).
    walk = sorted(
        (c for c in corners if (boundary_param(c, rect) - start) % perimeter < span),
        key=lambda c: (boundary_param(c, rect) - start) % perimeter,
    )
    poly = [(round(x, 2), round(y, 2)) for x, y in run + walk]
    return ccw(dedupe(poly))


# --- terrain raster ----------------------------------------------------------------------
#
# The OSM coastline around Parikia is a coarse import (source=PGS) that cuts straight through the
# old town. The real waterfront is better described by where people built and walked, so land is:
#   inside the coastline polygon  OR  near a building or a path,
# followed by a morphological close to fill the gaps between them. Piers are a separate cell value.

CELL = 2.0
# Cell values. Land is split by what covers it; 1 stays "paved town ground" so older readers still work.
SEA, PAVED, PIER, SCRUB, GRASS, SAND, WOOD = 0, 1, 2, 3, 4, 5, 6
LAND = PAVED
# Untagged land this close to a building is town ground (yards, lanes, terraces); further out it is
# the dry phrygana scrub that covers the hills around Parikia.
TOWN_REACH = 7.0
# Squares and wide yards enclosed by buildings are town too: the town mask is closed (grown, then
# shrunk) by this much, which fills gaps narrower than twice it but leaves open country alone.
TOWN_CLOSE = 14.0
PATH_SHOULDER = 1.0


def fill_polygon(grid, poly, rect, value, cols, rows) -> None:
    """Even-odd scanline fill of cell centres."""
    for r in range(rows):
        y = rect[1] + (r + 0.5) * CELL
        xs = sorted(
            x0 + (y - y0) * (x1 - x0) / (y1 - y0)
            for (x0, y0), (x1, y1) in zip(poly, poly[1:] + poly[:1])
            if (y0 <= y < y1) or (y1 <= y < y0)
        )
        for a, b in zip(xs[::2], xs[1::2]):
            c0 = max(0, math.ceil((a - rect[0]) / CELL - 0.5))
            c1 = min(cols - 1, math.floor((b - rect[0]) / CELL - 0.5))
            for c in range(c0, c1 + 1):
                grid[r][c] = value


def stamp_line(grid, pts, radius, rect, value, cols, rows, only_over=None) -> None:
    rc = int(math.ceil(radius / CELL))
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(x1 - x0, y1 - y0) / (CELL * 0.5)))
        for i in range(n + 1):
            x, y = x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n
            cc, cr = int((x - rect[0]) / CELL), int((y - rect[1]) / CELL)
            for r in range(cr - rc, cr + rc + 1):
                for c in range(cc - rc, cc + rc + 1):
                    if 0 <= r < rows and 0 <= c < cols:
                        cx, cy = rect[0] + (c + 0.5) * CELL, rect[1] + (r + 0.5) * CELL
                        if (cx - x) ** 2 + (cy - y) ** 2 <= radius**2 and (
                            only_over is None or grid[r][c] == only_over
                        ):
                            grid[r][c] = value


def morph(grid, cols, rows, value, grow: bool):
    """One step of 8-neighbour dilation (grow) or erosion of `value` cells."""

    def at(r, c):
        return grid[r][c] if 0 <= r < rows and 0 <= c < cols else (value if not grow else -1)

    out = [row[:] for row in grid]
    for r in range(rows):
        for c in range(cols):
            near = [at(r + dr, c + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)]
            if grow and grid[r][c] == SEA and value in near:
                out[r][c] = value
            elif not grow and grid[r][c] == value and any(v == SEA for v in near):
                out[r][c] = SEA
    return out


def fill_enclosed_sea(grid, cols, rows):
    """Sea not connected to the map edge is a gap in the town, not water: make it land."""
    seen = [[False] * cols for _ in range(rows)]
    stack = [(r, c) for r in range(rows) for c in (0, cols - 1)] + [(r, c) for r in (0, rows - 1) for c in range(cols)]
    while stack:
        r, c = stack.pop()
        if 0 <= r < rows and 0 <= c < cols and not seen[r][c] and grid[r][c] == SEA:
            seen[r][c] = True
            stack += [(r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)]
    return [[LAND if v == SEA and not seen[r][c] else v for c, v in enumerate(row)] for r, row in enumerate(grid)]


# --- land cover -------------------------------------------------------------------------------
#
# OSM tags only a few areas around Parikia (a park, grassland, the beach, a pine grove, squares and
# car parks). Everything else is inferred: near buildings → paved town ground, elsewhere → scrub.


def cover_of(tags: dict[str, str]) -> int | None:
    """The cover an OSM area stands for, or None if it says nothing about the ground."""
    if tags.get("natural") == "beach":
        return SAND
    if tags.get("landuse") == "forest" or tags.get("natural") == "wood":
        return WOOD
    if tags.get("natural") in ("scrub", "heath"):
        return SCRUB
    if tags.get("leisure") in ("park", "garden", "pitch", "playground") or tags.get("natural") == "grassland":
        return GRASS
    if tags.get("landuse") in ("grass", "meadow", "farmland", "orchard"):
        return GRASS
    if (
        tags.get("amenity") in ("parking", "grave_yard")
        or tags.get("place") == "square"
        or (tags.get("highway") == "pedestrian" and tags.get("area") == "yes")
        or tags.get("leisure") == "outdoor_seating"
    ):
        return PAVED
    return None


def dilate_rows(mask, radius):
    """Square dilation along rows: a cell is set if any cell within `radius` in its row is."""
    out = []
    for row in mask:
        n = len(row)
        # Distance to the nearest set cell, scanning left then right.
        left, last = [0] * n, -(10**9)
        for i, v in enumerate(row):
            last = i if v else last
            left[i] = i - last
        right, nxt = [0] * n, 10**9
        for i in range(n - 1, -1, -1):
            nxt = i if row[i] else nxt
            right[i] = nxt - i
        out.append([1 if min(left[i], right[i]) <= radius else 0 for i in range(n)])
    return out


def transpose(mask):
    return [list(col) for col in zip(*mask)]


def dilate(mask, radius):
    return transpose(dilate_rows(transpose(dilate_rows(mask, radius)), radius))


def close_mask(mask, radius):
    """Morphological closing: dilate, then erode (dilate the complement)."""
    grown = dilate(mask, radius)
    inverse = [[1 - v for v in row] for row in grown]
    return [[1 - v for v in row] for row in dilate(inverse, radius)]


# Smaller areas are painted last so a playground inside a park, or a pitch inside grassland, wins.
def apply_cover(grid, areas, buildings, paths, rect, cols, rows):
    town = [[0] * cols for _ in range(rows)]
    for b in buildings:
        fill_polygon(town, b["footprint"], rect, 1, cols, rows)
        stamp_line(town, b["footprint"] + b["footprint"][:1], TOWN_REACH, rect, 1, cols, rows)
    town = close_mask(town, int(TOWN_CLOSE / CELL))
    for p in paths:
        stamp_line(town, p["points"], p["width"] / 2 + PATH_SHOULDER, rect, 1, cols, rows)
    grid = [
        [SCRUB if v == PAVED and not town[r][c] else v for c, v in enumerate(row)] for r, row in enumerate(grid)
    ]
    for cover, poly in sorted(areas, key=lambda a: -abs(signed_area(a[1]))):
        mask = [[0] * cols for _ in range(rows)]
        fill_polygon(mask, poly, rect, 1, cols, rows)
        grid = [
            [
                # Beaches are land even where the coarse coastline says sea; nothing paints over piers.
                cover if mask[r][c] and v != PIER and (v != SEA or cover == SAND) else v
                for c, v in enumerate(row)
            ]
            for r, row in enumerate(grid)
        ]
    # Paths crossing a park or a grove are worn ground, not grass.
    for p in paths:
        stamp_line(grid, p["points"], p["width"] / 2, rect, PAVED, cols, rows, only_over=GRASS)
        stamp_line(grid, p["points"], p["width"] / 2, rect, PAVED, cols, rows, only_over=WOOD)
    return grid


def rle(row) -> list:
    runs, value, count = [], row[0], 0
    for v in row:
        if v == value:
            count += 1
        else:
            runs += [value, count]
            value, count = v, 1
    return runs + [value, count]


def terrain_grid(rect, land, buildings, paths, piers, areas) -> dict:
    cols = int(math.ceil((rect[2] - rect[0]) / CELL))
    rows = int(math.ceil((rect[3] - rect[1]) / CELL))
    grid = [[SEA] * cols for _ in range(rows)]
    fill_polygon(grid, land, rect, LAND, cols, rows)
    for b in buildings:
        fill_polygon(grid, b["footprint"], rect, LAND, cols, rows)
        stamp_line(grid, b["footprint"] + b["footprint"][:1], 3.0, rect, LAND, cols, rows)
    for p in paths:
        stamp_line(grid, p["points"], p["width"] / 2 + 2.0, rect, LAND, cols, rows)
    for _ in range(2):
        grid = morph(grid, cols, rows, LAND, grow=True)
    for _ in range(2):
        grid = morph(grid, cols, rows, LAND, grow=False)
    grid = fill_enclosed_sea(grid, cols, rows)
    grid = apply_cover(grid, areas, buildings, paths, rect, cols, rows)
    for pier in piers:
        s = pier["shape"]
        if s["kind"] == "Area":
            fill_polygon(grid, s["polygon"], rect, PIER, cols, rows)
        else:
            stamp_line(grid, s["points"], s["width"] / 2, rect, PIER, cols, rows, only_over=SEA)

    return {
        "cell": CELL,
        "origin": [rect[0], rect[1]],
        "cols": cols,
        "rows": rows,
        "runs": [rle(row) for row in grid],
        "_grid": grid,  # dropped before writing; used to plant trees
    }


# --- pavements --------------------------------------------------------------------------------


def seafront(path: dict, terrain: dict) -> dict:
    """Which side of a road faces the sea. There the pavement becomes the seafront promenade (photos
    north of the ferry quay: a marble slab band and a tactile strip along the kerb, white marble
    bollards, cast-iron lamps, flags out to the quay wall); every path gets `promenade`."""
    if path["kind"] not in SEAFRONT_KINDS:
        return {**path, "promenade": "None"}
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])

    def sea(x, y) -> bool:
        c, r = int((x - ox) / cell), int((y - oy) / cell)
        return not (0 <= r < rows and 0 <= c < cols) or grid[r][c] == SEA

    def seaward(sign: float) -> bool:
        pts = path["points"]
        hits = 0
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            n = math.hypot(dx, dy) or 1.0
            # Left normal is (-dy, dx); look a few metres beyond the pavement.
            reach = path["width"] / 2 + SIDEWALK_WIDTH + 6.0
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            hits += sea(mx - dy / n * reach * sign, my + dx / n * reach * sign)
        return hits * 3 >= max(1, len(pts) - 1)

    left_sea, right_sea = seaward(1.0), seaward(-1.0)
    promenade = "Left" if left_sea and not right_sea else "Right" if right_sea and not left_sea else "None"
    left = path["sidewalk"] in ("Both", "Left") and promenade != "Left"
    right = path["sidewalk"] in ("Both", "Right") and promenade != "Right"
    side = "Both" if left and right else "Left" if left else "Right" if right else "None"
    return {**path, "sidewalk": side, "promenade": promenade}


def pave_promenades(terrain: dict, paths: list) -> dict:
    """The promenade is flagged out to the quay: scrub or grass between a seafront road and the sea
    becomes paved (beaches stay sand)."""
    grid = [row[:] for row in terrain["_grid"]]
    cell, (ox, oy) = terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    for p in paths:
        if p["promenade"] == "None":
            continue
        sign = 1.0 if p["promenade"] == "Left" else -1.0
        half = p["width"] / 2
        for (x0, y0), (x1, y1) in zip(p["points"], p["points"][1:]):
            dx, dy = x1 - x0, y1 - y0
            n = math.hypot(dx, dy)
            if n < 1e-6:
                continue
            nx, ny = -dy / n * sign, dx / n * sign
            for i in range(int(n / (cell * 0.5)) + 1):
                t = i * cell * 0.5 / n
                for k in range(int((QUAY_GAP + 2) / (cell * 0.5)) + 1):
                    off = half + k * cell * 0.5
                    x, y = x0 + dx * t + nx * off, y0 + dy * t + ny * off
                    c, r = int((x - ox) / cell), int((y - oy) / cell)
                    if 0 <= r < rows and 0 <= c < cols and grid[r][c] in (SCRUB, GRASS):
                        grid[r][c] = PAVED
    return {**terrain, "runs": [rle(row) for row in grid], "_grid": grid}


# --- quay walls --------------------------------------------------------------------------------
#
# Around the harbour the shore is a low stone quay wall with a marble cap (photos north of the ferry
# quay), not a bank of boulders. Emit the stretches of OSM coastline that run beside a promenade
# within reach of a pier; the renderer builds the wall there and keeps boulders elsewhere.
HARBOUR_REACH = 220.0
QUAY_GAP = 22.0  # coastline this close to a promenade road is its quay edge


def seawalls(coast: list, paths: list, piers: list) -> list:
    proms = [
        (a, b, p["width"] / 2)
        for p in paths
        if p.get("promenade", "None") != "None"
        for a, b in zip(p["points"], p["points"][1:])
    ]
    pier_pts = [q for pr in piers for q in (pr["shape"].get("polygon") or pr["shape"].get("points") or [])
                if pr["kind"] == "Pier"]

    def quay(pt) -> bool:
        return any(math.dist(pt, q) < HARBOUR_REACH for q in pier_pts) and any(
            point_segment_distance(pt, a, b) < half + QUAY_GAP for a, b, half in proms
        )

    pts = densify_line(coast, 2.0)
    runs, current = [], []
    for pt in pts:
        if quay(pt):
            current.append([round(pt[0], 2), round(pt[1], 2)])
        else:
            if len(current) >= 3:
                runs.append(current)
            current = []
    if len(current) >= 3:
        runs.append(current)
    return runs


def densify_line(pts: list, step: float) -> list:
    out = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    return out + pts[-1:]


# --- trees -----------------------------------------------------------------------------------
#
# Trees are solid, so they are placed here (not in the renderer) and both the rules and the
# renderer read the same list. Chance per 2 m cell, by cover:
TREE_CHANCE = {WOOD: {"Pine": 0.11}, GRASS: {"Olive": 0.02}, SCRUB: {"Olive": 0.003}}
TREE_CLEARANCE = 2.0  # from building bounds, people and the spawn point
TRUNK_RADIUS = {"Pine": 0.22, "Olive": 0.26, "Palm": 0.24, "Tamarisk": 0.2}


def plant_trees(terrain: dict, buildings: list, keep_clear: list) -> list:
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    boxes = [
        (
            min(p[0] for p in b["footprint"]) - TREE_CLEARANCE,
            min(p[1] for p in b["footprint"]) - TREE_CLEARANCE,
            max(p[0] for p in b["footprint"]) + TREE_CLEARANCE,
            max(p[1] for p in b["footprint"]) + TREE_CLEARANCE,
        )
        for b in buildings
    ]

    def clear(x, y) -> bool:
        return not any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in boxes) and all(
            math.hypot(x - px, y - py) > TREE_CLEARANCE for px, py in keep_clear
        )

    trees = []
    for r, row in enumerate(grid):
        for c, v in enumerate(row):
            for kind, chance in TREE_CHANCE.get(v, {}).items():
                key = f"{kind}:{r}:{c}"
                if stable_unit(key) >= chance:
                    continue
                x = ox + (c + stable_unit(key + ":x")) * cell
                y = oy + (r + stable_unit(key + ":y")) * cell
                if not clear(x, y):
                    continue
                size = 0.7 + stable_unit(key + ":size") * 0.6
                trees.append(
                    {
                        "kind": kind,
                        "pos": [round(x, 2), round(y, 2)],
                        "size": round(size, 3),
                        "trunk": round(TRUNK_RADIUS[kind] * size, 3),
                        "turn": round(stable_unit(key + ":turn") * math.tau, 3),
                    }
                )
    return trees


# --- seafront trees ----------------------------------------------------------------------------
#
# Photos of the waterfront north of the ferry quay show the palms on the town side of the seafront
# road (round the little church of Agios Nikolaos and in front of the cafés), the sea side kept open
# as a promenade; salt-tolerant tamarisks shade the beaches. Walk every road with a promenade and
# plant a palm at regular steps on the side away from the sea, a few metres beyond the road: a
# tamarisk instead where sand is near.
SEAFRONT_STEP = 9.0
SEAFRONT_KINDS = ("Road", "Street")


def plant_seafront(terrain: dict, paths: list, buildings: list, keep_clear: list) -> list:
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])

    def at(x, y) -> int:
        c, r = int((x - ox) / cell), int((y - oy) / cell)
        return grid[r][c] if 0 <= r < rows and 0 <= c < cols else SEA

    def near(x, y, value, radius) -> bool:
        steps = int(radius / cell)
        return any(
            at(x + i * cell, y + j * cell) == value for i in range(-steps, steps + 1) for j in range(-steps, steps + 1)
        )

    boxes = [
        (
            min(p[0] for p in b["footprint"]) - 1.0,
            min(p[1] for p in b["footprint"]) - 1.0,
            max(p[0] for p in b["footprint"]) + 1.0,
            max(p[1] for p in b["footprint"]) + 1.0,
        )
        for b in buildings
    ]

    def off_paths(x, y) -> bool:
        return all(
            point_segment_distance((x, y), a, b) > p["width"] / 2 + 0.9
            for p in paths
            for a, b in zip(p["points"], p["points"][1:])
        )

    def clear(x, y, planted) -> bool:
        return (
            2 * cell <= x - ox < (cols - 2) * cell
            and 2 * cell <= y - oy < (rows - 2) * cell
            and at(x, y) not in (SEA, PIER)
            and not any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in boxes)
            and all(math.hypot(x - px, y - py) > TREE_CLEARANCE + 1.0 for px, py in keep_clear)
            and all(math.hypot(x - t["pos"][0], y - t["pos"][1]) > SEAFRONT_STEP * 0.6 for t in planted)
            and off_paths(x, y)
        )

    def candidates(path):
        # Points every SEAFRONT_STEP metres along the road, on the side away from the sea.
        if path["promenade"] == "None":
            return
        sign = -1.0 if path["promenade"] == "Left" else 1.0
        pts, half = path["points"], path["width"] / 2
        carried = 0.0
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            n = math.hypot(dx, dy)
            if n < 1e-6:
                continue
            sx, sy = -dy / n * sign, dx / n * sign
            d = SEAFRONT_STEP - carried
            while d <= n:
                x, y = x0 + dx * d / n, y0 + dy * d / n
                offset = half + SIDEWALK_WIDTH + 1.4
                yield f"{path['id']}:{x:.0f}:{y:.0f}", x + sx * offset, y + sy * offset
                d += SEAFRONT_STEP
            carried = (carried + n) % SEAFRONT_STEP

    planted: list = []
    # Tamarisks along the back of the beaches: sand cells that border other land.
    # (Not in the outermost cells: the map edge cuts through a beach there.)
    for r in range(2, rows - 2):
        for c in range(2, cols - 2):
            if grid[r][c] != SAND:
                continue
            around = (grid[r + 1][c], grid[r - 1][c], grid[r][c + 1], grid[r][c - 1])
            if not any(v not in (SEA, PIER, SAND) for v in around):
                continue
            key = f"beach:{r}:{c}"
            if stable_unit(key) >= 0.35:
                continue
            x, y = ox + (c + 0.5) * cell, oy + (r + 0.5) * cell
            if clear(x, y, planted):
                planted.append(seafront_tree("Tamarisk", x, y, key))
    for path in paths:
        if path["kind"] not in SEAFRONT_KINDS:
            continue
        for key, x, y in candidates(path):
            if not clear(x, y, planted):
                continue
            planted.append(seafront_tree("Tamarisk" if near(x, y, SAND, 6.0) else "Palm", x, y, key))
    return planted


def seafront_tree(kind: str, x: float, y: float, key: str) -> dict:
    size = 0.85 + stable_unit(key + ":size") * 0.3
    return {
        "kind": kind,
        "pos": [round(x, 2), round(y, 2)],
        "size": round(size, 3),
        "trunk": round(TRUNK_RADIUS[kind] * size, 3),
        "turn": round(stable_unit(key + ":turn") * math.tau, 3),
    }


def point_segment_distance(p, a, b) -> float:
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


# --- businesses --------------------------------------------------------------------------------
#
# Real shops, bars and cafés (story.json `businesses`, with sources in the README). Each gets a
# storefront on the wall of the building nearest its map position: the point on that wall and the
# direction it faces. The renderer hangs a sign, awning and door there and sets tables outside.
FRONT_SEARCH = 30.0
# What the sign over the door would say in Greek; shown beside the name when you discover it.
KIND_EL = {
    "Restaurant": "Εστιατόριο",
    "Cafe": "Καφέ",
    "Bar": "Μπαρ",
    "IceCream": "Παγωτό",
    "WineShop": "Κάβα",
    "Shop": "Κατάστημα",
    "CarRental": "Ενοικιάσεις αυτοκινήτων",
    "TravelAgency": "Ταξιδιωτικό γραφείο",
}


def storefront(pos, buildings: list, toward=None) -> dict | None:
    """The wall nearest `pos`: where on it, and its outward heading (CCW footprints: outward is
    to the right of each edge). With `toward`, only walls that face that point (a square)."""

    def faces(a, b) -> bool:
        if toward is None:
            return True
        (ax, ay), (bx, by) = a, b
        mx, my = (ax + bx) / 2, (ay + by) / 2
        return (by - ay) * (toward[0] - mx) - (bx - ax) * (toward[1] - my) > 0

    best = min(
        (
            (point_segment_distance(pos, a, b), a, b)
            for bld in buildings
            if bld["kind"] != "Church"
            for poly in [bld["footprint"]]
            for a, b in zip(poly, poly[1:] + poly[:1])
            if math.dist(a, b) >= 2.5 and faces(a, b)
        ),
        key=lambda e: e[0],
        default=None,
    )
    if best is None or best[0] > FRONT_SEARCH:
        return None
    _, (ax, ay), (bx, by) = best
    dx, dy = bx - ax, by - ay
    n = math.hypot(dx, dy)
    px, py = pos
    t = max(1.2 / n, min(1 - 1.2 / n, ((px - ax) * dx + (py - ay) * dy) / (n * n)))
    return {
        "pos": [round(ax + dx * t, 2), round(ay + dy * t, 2)],
        "facing": round(math.atan2(-dx, dy), 4),
        "width": round(min(n - 0.6, 4.2), 2),
    }


# --- elevation ------------------------------------------------------------------------------


def read_png_rgb(path: Path) -> tuple[int, int, list[bytes]]:
    """Minimal PNG reader for 8-bit RGB/RGBA, non-interlaced (what elevation tiles use)."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    pos, idat, width, height, channels = 8, b"", 0, 0, 3
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and colour in (2, 6) and interlace == 0, f"unsupported PNG {path}"
            channels = 3 if colour == 2 else 4
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    stride = width * channels
    rows, prev = [], bytearray(stride)
    for y in range(height):
        filt, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1 : (y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if filt == 1:
                line[i] = (line[i] + a) & 255
            elif filt == 2:
                line[i] = (line[i] + b) & 255
            elif filt == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif filt == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    return width, channels, rows


def dem_sampler(dem_dir: Path):
    """Elevation (m) at a lat/lon, bilinear over the Terrarium tiles found in dem_dir."""
    tiles = {}
    for f in sorted(dem_dir.glob(f"terrarium-{DEM_ZOOM}-*-*.png")):
        _, _, x, y = f.stem.split("-")
        width, channels, rows = read_png_rgb(f)
        tiles[(int(x), int(y))] = (width, channels, rows)
    assert tiles, f"no elevation tiles in {dem_dir}"

    def pixel(gx: int, gy: int) -> float:
        tx, px_ = divmod(gx, 256)
        ty, py_ = divmod(gy, 256)
        tile = tiles.get((tx, ty))
        if tile is None:
            return 0.0
        _, ch, rows = tile
        r, g, b = rows[py_][px_ * ch : px_ * ch + 3]
        return r * 256 + g + b / 256 - 32768

    n = 2**DEM_ZOOM * 256

    def at(lat: float, lon: float) -> float:
        fx = (lon + 180) / 360 * n - 0.5
        fy = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n - 0.5
        x0, y0 = math.floor(fx), math.floor(fy)
        tx, ty = fx - x0, fy - y0
        top = pixel(x0, y0) * (1 - tx) + pixel(x0 + 1, y0) * tx
        bottom = pixel(x0, y0 + 1) * (1 - tx) + pixel(x0 + 1, y0 + 1) * tx
        return top * (1 - ty) + bottom * ty

    return at


def to_latlon(x: float, y: float) -> tuple[float, float]:
    return ORIGIN[0] + y / M_PER_DEG_LAT, ORIGIN[1] + x / M_PER_DEG_LON


def elevation_grid(rect, dem) -> dict:
    """Heights at grid nodes every DEM_CELL metres, lightly smoothed and kept above LAND_MIN.

    The grid describes the land surface everywhere; whether a point is sea is the terrain raster's
    business. That keeps interpolated heights on the waterfront from dipping under the sea."""
    cols = int(math.ceil((rect[2] - rect[0]) / DEM_CELL))
    rows = int(math.ceil((rect[3] - rect[1]) / DEM_CELL))
    raw = [[dem(*to_latlon(rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL)) for i in range(cols + 1)] for j in range(rows + 1)]

    def box(j, i):
        vals = [raw[jj][ii] for jj in range(j - 1, j + 2) for ii in range(i - 1, i + 2) if 0 <= jj <= rows and 0 <= ii <= cols]
        return sum(vals) / len(vals)

    heights = [[max(LAND_MIN, box(j, i)) for i in range(cols + 1)] for j in range(rows + 1)]
    packed = b"".join(
        struct.pack("<H", max(0, min(65535, round((h - HEIGHT_OFFSET) * 100)))) for row in heights for h in row
    )
    return {
        "cell": DEM_CELL,
        "origin": [rect[0], rect[1]],
        "cols": cols + 1,
        "rows": rows + 1,
        "offset": HEIGHT_OFFSET,
        "scale": 0.01,
        "data": base64.b64encode(packed).decode("ascii"),
        "_heights": heights,  # dropped before writing; used for building placement and preview
    }


def height_at(elev: dict, p) -> float:
    h = elev["_heights"]
    fx = (p[0] - elev["origin"][0]) / elev["cell"]
    fy = (p[1] - elev["origin"][1]) / elev["cell"]
    i = max(0, min(elev["cols"] - 2, math.floor(fx)))
    j = max(0, min(elev["rows"] - 2, math.floor(fy)))
    tx, ty = min(1.0, max(0.0, fx - i)), min(1.0, max(0.0, fy - j))
    bottom = h[j][i] * (1 - tx) + h[j][i + 1] * tx
    top = h[j + 1][i] * (1 - tx) + h[j + 1][i + 1] * tx
    return bottom * (1 - ty) + top * ty


def seat_building(b: dict, elev: dict) -> dict:
    """Turn a relative height into absolute base/top on the slope."""
    ground = [height_at(elev, p) for p in b["footprint"]]
    height = b.pop("height")
    top = max(sum(ground) / len(ground) + height, max(ground) + min(height, MIN_UPHILL_WALL))
    return {**b, "base": round(min(ground) - 0.5, 2), "top": round(top, 2)}


# --- main ---------------------------------------------------------------------------------


def convert(osm_path: Path, story_path: Path, dem_dir: Path) -> dict:
    with gzip.open(osm_path) if osm_path.suffix == ".gz" else open(osm_path, "rb") as f:
        root = ET.parse(f).getroot()
    story = json.loads(story_path.read_text(encoding="utf-8"))

    nodes = {n.get("id"): (float(n.get("lat")), float(n.get("lon"))) for n in root.iter("node")}
    ways = [
        (
            w.get("id"),
            {t.get("k"): t.get("v") for t in w.iter("tag")},
            [nodes[nd.get("ref")] for nd in w.iter("nd") if nd.get("ref") in nodes],
        )
        for w in root.iter("way")
    ]
    way_by_id = {wid: (tags, pts) for wid, tags, pts in ways}

    lo = to_local(BBOX[1], BBOX[0])
    hi = to_local(BBOX[3], BBOX[2])
    rect = (lo[0], lo[1], hi[0], hi[1])

    def inside(p) -> bool:
        return rect[0] <= p[0] <= rect[2] and rect[1] <= p[1] <= rect[3]

    buildings = []
    for wid, tags, pts in ways:
        if "building" not in tags or len(pts) < 4:
            continue
        poly = ccw(dedupe([to_local(*p) for p in pts]))
        if len(poly) < 3 or not inside(centroid(poly)):
            continue
        area = signed_area(poly)
        if area < 4.0:
            continue
        b = {
            "id": int(wid),
            "kind": building_kind(tags),
            "height": round(building_height(wid, tags, area), 2),
            "footprint": poly,
        }
        name = tags.get("name:en") or tags.get("name")
        if name:
            b["name"] = name
        buildings.append(b)

    paths = []
    for wid, tags, pts in ways:
        hw = tags.get("highway")
        if hw not in PATH_KINDS or len(pts) < 2:
            continue
        line = [to_local(*p) for p in pts]
        if not any(inside(p) for p in line):
            continue
        kind, width = PATH_KINDS[hw]
        p = {
            "id": int(wid),
            "kind": kind,
            "width": width,
            "surface": path_surface(hw, kind, tags),
            "sidewalk": sidewalk_sides(hw, tags),
            "markings": "Lines" if hw in ("secondary", "tertiary") else "None",
            "points": line,
        }
        name = tags.get("name:en") or tags.get("name")
        if name:
            p["name"] = name
        paths.append(p)

    piers = []
    for wid, tags, pts in ways:
        if tags.get("man_made") not in ("pier", "breakwater") or len(pts) < 2:
            continue
        line = [to_local(*p) for p in pts]
        if not any(inside(p) for p in line):
            continue
        closed = pts[0] == pts[-1] and len(pts) >= 4
        piers.append(
            {
                "id": int(wid),
                "kind": "Breakwater" if tags["man_made"] == "breakwater" else "Pier",
                "shape": {"kind": "Area", "polygon": ccw(dedupe(line))}
                if closed
                else {"kind": "Line", "points": line, "width": 6.0 if tags["man_made"] == "breakwater" else 4.0},
            }
        )

    coast = next(pts for _, tags, pts in ways if tags.get("natural") == "coastline")
    land = land_polygon([to_local(*p) for p in coast], rect)
    areas = [
        (cover, poly)
        for _, tags, pts in ways
        if len(pts) >= 4 and pts[0] == pts[-1] and (cover := cover_of(tags)) is not None
        for poly in [ccw(dedupe([to_local(*p) for p in pts]))]
        if len(poly) >= 3 and any(inside(p) for p in poly)
    ]
    terrain = terrain_grid(rect, land, buildings, paths, piers, areas)
    paths = [seafront(p, terrain) for p in paths]
    terrain = pave_promenades(terrain, paths)
    elevation = elevation_grid(rect, dem_sampler(dem_dir))
    buildings = [seat_building(b, elevation) for b in buildings]

    def place_pos(place) -> tuple[float, float]:
        if "osm_way" in place:
            _, pts = way_by_id[str(place["osm_way"])]
            return centroid(dedupe([to_local(*p) for p in pts]))
        return to_local(place["lat"], place["lon"])

    places = [
        {
            "id": pl["id"],
            "name": pl["name"],
            "nameEl": pl["name_el"],
            "pos": place_pos(pl),
            "radius": pl["radius"],
            "blurb": pl["blurb"],
        }
        for pl in story["places"]
    ]
    people = [
        {
            "id": pp["id"],
            "name": pp["name"],
            "role": pp["role"],
            "pos": to_local(pp["lat"], pp["lon"]),
            "facing": round(math.radians(90 - pp["facing_deg"]), 4),
            "look": pp["look"],
            "lines": pp["lines"],
        }
        for pp in story["people"]
    ]
    home = story["home"]

    businesses = []
    for bz in story["businesses"]:
        toward = to_local(*bz["faces"]) if "faces" in bz else None
        front = storefront(to_local(bz["lat"], bz["lon"]), buildings, toward)
        if front is None:
            print(f"warning: no building near {bz['name']}; left out")
            continue
        # The place to discover is just outside the door.
        fx, fy = front["pos"]
        out = (fx + math.cos(front["facing"]) * 2.0, fy + math.sin(front["facing"]) * 2.0)
        businesses.append(
            {
                "id": bz["id"],
                "name": bz["name"],
                "nameEl": KIND_EL[bz["kind"]],
                "pos": [round(out[0], 2), round(out[1], 2)],
                "radius": 6,
                "blurb": bz["blurb"],
                "business": {
                    "kind": bz["kind"],
                    "located": bz["located"],
                    "colour": bz["colour"],
                    "front": front,
                    **({"furniture": bz["furniture"]} if "furniture" in bz else {}),
                },
            }
        )
    places += businesses

    keep_clear = [p["pos"] for p in people] + [to_local(home["lat"], home["lon"])] + [b["pos"] for b in businesses]
    trees = plant_trees(terrain, buildings, keep_clear)
    trees += plant_seafront(terrain, paths, buildings, keep_clear)

    return {
        "attribution": "Map data © OpenStreetMap contributors, ODbL 1.0 · Elevation: Terrain Tiles (Mapzen, AWS), SRTM, EU-DEM © Copernicus",
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "bounds": {"min": [rect[0], rect[1]], "max": [rect[2], rect[3]]},
        "terrain": terrain,
        "elevation": elevation,
        "buildings": buildings,
        "trees": trees,
        "paths": paths,
        "piers": piers,
        "seawalls": seawalls([to_local(*p) for p in coast], paths, piers),
        "places": places,
        "people": people,
        "spawn": {
            "name": home["name"],
            "pos": to_local(home["lat"], home["lon"]),
            "facing": round(math.radians(90 - home["facing_deg"]), 4),
        },
    }


def preview(world: dict, out: Path) -> None:
    from PIL import Image, ImageDraw  # optional dependency, only for --preview

    (x0, y0), (x1, y1) = world["bounds"]["min"], world["bounds"]["max"]
    scale = 1.5
    w, h = int((x1 - x0) * scale), int((y1 - y0) * scale)
    img = Image.new("RGB", (w, h), (40, 90, 140))
    d = ImageDraw.Draw(img)

    def px(p):
        return ((p[0] - x0) * scale, (y1 - p[1]) * scale)

    t = world["terrain"]
    elev = world["elevation"]
    for r, runs in enumerate(t["runs"]):
        c = 0
        for value, n in zip(runs[::2], runs[1::2]):
            for k in range(n if value else 0):
                x = t["origin"][0] + (c + k) * t["cell"]
                y = t["origin"][1] + r * t["cell"]
                h = height_at(elev, (x, y))
                # Hillshade from the north-west plus hypsometric tint.
                dzdx = (height_at(elev, (x + 4, y)) - height_at(elev, (x - 4, y))) / 8
                dzdy = (height_at(elev, (x, y + 4)) - height_at(elev, (x, y - 4))) / 8
                light = max(0.55, min(1.15, 1 + (-dzdx + dzdy) * 1.5))
                base = {PAVED: (214, 200, 170), PIER: (120, 120, 120), SCRUB: (150, 140, 96), GRASS: (130, 160, 80),
                        SAND: (232, 214, 170), WOOD: (70, 105, 60)}[value]
                tint = min(1.0, h / 50)
                col = tuple(int(min(255, (v * (1 - tint * 0.25) + 60 * tint * (i == 1)) * light)) for i, v in enumerate(base))
                a, b = px((x, y + t["cell"])), px((x + t["cell"], y))
                d.rectangle((a, b), fill=col)
            c += n
    for j in range(0, len(elev["_heights"]) - 1):
        for i in range(0, len(elev["_heights"][0]) - 1):
            h0, h1, h2 = elev["_heights"][j][i], elev["_heights"][j][i + 1], elev["_heights"][j + 1][i]
            if any(math.floor(h0 / 5) != math.floor(hh / 5) for hh in (h1, h2)) and h0 > LAND_MIN + 0.5:
                x = elev["origin"][0] + i * elev["cell"]
                y = elev["origin"][1] + j * elev["cell"]
                d.point(px((x, y)), fill=(120, 90, 50))
    for p in world["paths"]:
        d.line([px(q) for q in p["points"]], fill=(160, 150, 130), width=max(1, int(p["width"] * scale)))
    for pier in world["piers"]:
        s = pier["shape"]
        if s["kind"] == "Area":
            d.polygon([px(q) for q in s["polygon"]], fill=(150, 150, 150))
        else:
            d.line([px(q) for q in s["points"]], fill=(150, 150, 150), width=int(s["width"] * scale))
    for b in world["buildings"]:
        shade = int(255 - (b["top"] - b["base"]) * 5)
        fill = {"Church": (120, 160, 230), "Windmill": (230, 120, 80), "Castle": (180, 140, 100)}.get(
            b["kind"], (shade, shade, shade)
        )
        d.polygon([px(q) for q in b["footprint"]], fill=fill, outline=(90, 90, 90))
    for tr in world["trees"]:
        cx, cy = px(tr["pos"])
        d.ellipse((cx - 2, cy - 2, cx + 2, cy + 2), fill=(40, 80, 30))
    for pl in world["places"]:
        cx, cy = px(pl["pos"])
        r = pl["radius"] * scale
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(250, 220, 0), width=2)
    for pp in world["people"]:
        cx, cy = px(pp["pos"])
        d.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), fill=(220, 30, 60))
    cx, cy = px(world["spawn"]["pos"])
    d.rectangle((cx - 5, cy - 5, cx + 5, cy + 5), fill=(30, 200, 60))
    img.save(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--osm", type=Path, default=ASSETS / "source" / "parikia.osm.gz")
    ap.add_argument("--story", type=Path, default=ASSETS / "source" / "story.json")
    ap.add_argument("--dem", type=Path, default=ASSETS / "source" / "dem")
    ap.add_argument("--out", type=Path, default=ASSETS / "export" / "world.json")
    ap.add_argument("--preview", type=Path, help="write a top-down PNG of the result")
    args = ap.parse_args()

    world = convert(args.osm, args.story, args.dem)
    public = {
        **world,
        "elevation": {k: v for k, v in world["elevation"].items() if not k.startswith("_")},
        "terrain": {k: v for k, v in world["terrain"].items() if not k.startswith("_")},
    }
    args.out.write_text(json.dumps(public, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"{args.out}: {len(world['buildings'])} buildings, {len(world['paths'])} paths, "
        f"{len(world['piers'])} piers, {len(world['trees'])} trees, {world['terrain']['cols']}x{world['terrain']['rows']} terrain, "
        f"{world['elevation']['cols']}x{world['elevation']['rows']} elevation "
        f"({min(map(min, world['elevation']['_heights'])):.1f}–{max(map(max, world['elevation']['_heights'])):.1f} m)"
    )
    if args.preview:
        preview(world, args.preview)
        print(f"preview: {args.preview}")


if __name__ == "__main__":
    main()
