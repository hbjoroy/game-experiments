#!/usr/bin/env python3
"""Convert an OpenStreetMap extract of Parikia into the game's world.json.

    python3 assets/scripts/osm_to_world.py                     # uses the defaults below
    python3 assets/scripts/osm_to_world.py --preview out.png   # also draws a top-down map (needs Pillow)

Inputs
    assets/source/parikia.osm.gz   raw OSM XML, fetched with
        curl -o parikia.osm "https://api.openstreetmap.org/api/0.6/map?bbox=25.1395,37.0785,25.1570,37.0895"
        gzip -9 parikia.osm
    assets/source/story.json       hand-authored places and people (real-world coordinates)
    assets/source/dem/copernicus-glo30.png, .json
                                   elevation: the map's piece of the Copernicus GLO-30 surface model in the
                                   Terrarium RGB encoding, cut out by assets/scripts/crop_dem.py
    assets/source/ms-buildings.geojsonl.gz
                                   Microsoft Global ML Building Footprints inside the bbox (one GeoJSON
                                   feature per line), from the Greece file for quadkey 122100233 listed in
                                   https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv

Output
    assets/export/world.json       local metric coordinates: x = east, y = north, metres from ORIGIN.

Map data (c) OpenStreetMap contributors, ODbL 1.0. Extra building footprints: Microsoft Global ML
Building Footprints, ODbL 1.0. Elevation: produced using Copernicus WorldDEM-30 © DLR e.V.
2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European
Union and ESA; all rights reserved. Needs shapely (polygon cutting); see requirements.txt.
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

from shapely.geometry import LineString, MultiLineString, MultiPoint, Point, Polygon, box
from shapely.ops import linemerge, nearest_points, polygonize, substring, unary_union, voronoi_diagram

import home_interior

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent

BBOX = (25.1395, 37.0785, 25.1570, 37.0895)  # min lon, min lat, max lon, max lat
ORIGIN = (37.0855, 25.1505)  # lat, lon — roughly between the windmill and Ekatontapiliani
LEVEL_HEIGHT = 3.1
PARAPET = 0.45
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(ORIGIN[0]))

# Elevation: heights are metres above the sea surface (z = 0). Quays, piers and streets never go
# below QUAY_LEVEL (the top of Parikia's harbour quays, about 0.5-1 m above the water, photos); only beach
# sand and armour stone run down to the water. web/src/types.ts PIER_TOP repeats it.
DEM_CELL = 4.0
DEM_NAME = "copernicus-glo30"
QUAY_LEVEL = 0.8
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
    return storeys(way_id, area) * LEVEL_HEIGHT + PARAPET


def storeys(key: str, area: float) -> int:
    """Aerial photos of the town: two storeys is the rule, single-storey houses and sheds are mostly
    the small footprints, and a few larger buildings reach three."""
    u = stable_unit(key)
    one, three = (0.5, 0.0) if area < 45 else (0.28, 0.03) if area < 110 else (0.15, 0.1)
    return 1 if u < one else 3 if u > 1 - three else 2


def has_height(tags: dict[str, str]) -> bool:
    return "height" in tags or "building:levels" in tags


def building_kind(tags: dict[str, str]) -> str:
    if tags.get("man_made") == "windmill":
        return "Windmill"
    if tags.get("building") == "church" or tags.get("amenity") == "place_of_worship":
        return "Church"
    if tags.get("historic") == "castle":
        return "Castle"
    return "House"


# --- coastline → land polygon -------------------------------------------------------------


def land_mask(coast: list[tuple[float, float]], rect, cell: float) -> list[list[bool]]:
    """True where the coastline puts land, on a cell-sized raster over rect.

    The coastline (all of it: it leaves and re-enters the map several times) is drawn as a wall of
    cells, which splits the raster into regions. OSM keeps land on the left of the line, so every
    segment votes: the region just to its right is sea, the one to its left land. A region is sea if
    more votes say so; regions the line never touches stay land unless they reach a sea region's
    vote, which they cannot by construction."""
    cols = int(math.ceil((rect[2] - rect[0]) / cell))
    rows = int(math.ceil((rect[3] - rect[1]) / cell))

    def ij(x: float, y: float) -> tuple[int, int]:
        return int(math.floor((x - rect[0]) / cell)), int(math.floor((y - rect[1]) / cell))

    def ok(i: int, j: int) -> bool:
        return 0 <= i < cols and 0 <= j < rows

    segments = [(a, b) for a, b in zip(coast, coast[1:]) if math.dist(a, b) > 1e-6]
    wall = {
        ij(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)
        for a, b in segments
        for n in [max(1, int(math.dist(a, b) / (cell * 0.25)))]
        for k in range(n + 1)
    }
    region = [[-1] * cols for _ in range(rows)]
    count = 0
    for j0 in range(rows):
        for i0 in range(cols):
            if region[j0][i0] >= 0 or (i0, j0) in wall:
                continue
            stack = [(i0, j0)]
            while stack:
                i, j = stack.pop()
                if ok(i, j) and region[j][i] < 0 and (i, j) not in wall:
                    region[j][i] = count
                    stack += [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
            count += 1
    votes = [0] * count
    for a, b in segments:
        d = math.dist(a, b)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        rx, ry = (b[1] - a[1]) / d, -(b[0] - a[0]) / d  # right-hand normal: the sea side
        for side, vote in ((1.0, 1), (-1.0, -1)):
            i, j = ij(mx + rx * side * cell * 1.5, my + ry * side * cell * 1.5)
            if ok(i, j) and region[j][i] >= 0:
                votes[region[j][i]] += vote
    return [[region[j][i] < 0 or votes[region[j][i]] <= 0 for i in range(cols)] for j in range(rows)]


# --- buildings OSM does not have yet -----------------------------------------------------------
#
# OSM maps about 450 buildings here; aerial imagery shows more than twice as many, mostly in the newer
# streets east and south of the old town. Microsoft's machine-learned footprints (traced from imagery)
# fill the gaps. The model draws whole blocks as one outline, straight across narrow lanes and partly
# over buildings OSM already has, so a footprint is not taken or left as a whole: the mapped lanes and
# the OSM buildings are cut out of it and every remaining piece wide enough to be a house is kept, if
# it stands on land (that drops the boats and the ferry the model also took for roofs). Heights are
# not in the data: they come from the same storey heuristic as untagged OSM buildings.

ML_BUILDINGS = ASSETS / "source" / "ms-buildings.geojsonl.gz"
ML_ID_BASE = 9_000_000_000_000  # well clear of OSM way ids
ML_MIN_AREA = 14.0
ML_MIN_WIDTH = 2.6  # pieces narrower than this are the misfit between the two sources, not houses
ML_OSM_MARGIN = 0.8  # the two sources disagree by about this much on where a wall is
ML_LANE_MARGIN = 0.3  # a lane stays this much wider than mapped where it is cut through a footprint
ML_MIN_LAND = 0.7  # share that must be land in the terrain built from OSM alone
ML_SHORE = 30.0  # a footprint this close to the water with no road in between is a terrace or a quay


def polygon_cells(poly: list, rect, res: float) -> list:
    """Cells (i, j) of a res-metre raster over rect whose centres lie inside poly (even-odd scanline)."""
    ys = [p[1] for p in poly]
    j0 = max(0, math.floor((min(ys) - rect[1]) / res))
    j1 = math.ceil((max(ys) - rect[1]) / res)
    edges = list(zip(poly, poly[1:] + poly[:1]))

    def row(j: int) -> list:
        y = rect[1] + (j + 0.5) * res
        xs = sorted(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]) for a, b in edges if (a[1] <= y) != (b[1] <= y))
        return [
            (i, j)
            for x0, x1 in zip(xs[::2], xs[1::2])
            for i in range(math.ceil((x0 - rect[0]) / res - 0.5), math.floor((x1 - rect[0]) / res - 0.5) + 1)
        ]

    return [c for j in range(j0, j1 + 1) for c in row(j)]


def solid(poly: list):
    """A footprint as a valid shapely geometry (the sources contain the odd self-touching ring)."""
    g = Polygon(poly)
    return g if g.is_valid else g.buffer(0)


def parts(geom, min_area: float) -> list:
    """The polygons of a geometry at least min_area big, largest first (a stable order)."""
    polys = [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "Polygon" and g.area >= min_area]
    return sorted(polys, key=lambda g: (-round(g.area, 3), g.bounds))


def parts_of_line(geom) -> list:
    """The line strings of a geometry (an intersection with a polygon can be empty, a line or several)."""
    return [g for g in getattr(geom, "geoms", [geom]) if g.geom_type == "LineString" and g.length > 0.05]


def ring_of(g) -> list:
    """Outer ring of a polygon as a footprint: courtyards are filled in, corners within 0.25 m merged."""
    ring = g.simplify(0.25).exterior.coords[:-1]
    return ccw(dedupe([(round(x, 2), round(y, 2)) for x, y in ring]))


def runs_of(row: list) -> list:
    """(first column, length, value) of each run in a run-length encoded terrain row."""
    starts = [sum(row[1:k:2]) for k in range(0, len(row), 2)]
    return [(i, row[k + 1], row[k]) for i, k in zip(starts, range(0, len(row), 2))]


def ml_buildings(path: Path, osm: list, paths: list, terrain: dict, rect, inside) -> list:
    if not path.exists():
        return []
    taken = unary_union([solid(b["footprint"]) for b in osm]).buffer(ML_OSM_MARGIN)
    lanes = unary_union([LineString(p["points"]).buffer(p["width"] / 2 + ML_LANE_MARGIN, cap_style="flat") for p in paths])
    blocked = taken.union(lanes)
    grid, cell = terrain["_grid"], terrain["cell"]

    def is_land(c) -> bool:
        i, j = int((c[0] + 0.5) / cell), int((c[1] + 0.5) / cell)
        return 0 <= j < len(grid) and 0 <= i < len(grid[0]) and grid[j][i] != SEA

    def on_land(poly: list) -> bool:
        cells = polygon_cells(poly, rect, 1.0)
        return bool(cells) and sum(map(is_land, cells)) >= ML_MIN_LAND * len(cells)

    # The model also takes paved quays, car parks on the moles and cafe terraces across the seafront
    # road for roofs. What they share: nothing but open ground between them and the water, where a real
    # seafront house has the road in front of it.
    water = unary_union(
        [
            box(i * cell + rect[0], j * cell + rect[1], (i + n) * cell + rect[0], (j + 1) * cell + rect[1])
            for j, row in enumerate(terrain["runs"])
            for i, n, v in runs_of(row)
            if v in (SEA, PIER)
        ]
    )
    roads = unary_union([LineString(p["points"]) for p in paths if p["kind"] in ("Road", "Street")])

    def waterside(g) -> bool:
        c = g.centroid
        if c.distance(water) > ML_SHORE:
            return False
        return not LineString([c, nearest_points(c, water)[1]]).intersects(roads)

    def pieces(ring: list) -> list:
        poly = dedupe([to_local(lat, lon) for lon, lat in ring])
        if len(poly) < 3 or not inside(centroid(ccw(poly))):
            return []
        free = solid(poly).difference(blocked)
        # Opening: shrink and grow again, which removes slivers and necks narrower than a house.
        opened = free.buffer(-ML_MIN_WIDTH / 2).buffer(ML_MIN_WIDTH / 2, join_style="mitre").intersection(free)
        return [fp for g in parts(opened, ML_MIN_AREA) if not waterside(g) for fp in [ring_of(g)] if len(fp) >= 3 and on_land(fp)]

    with gzip.open(path, "rt", encoding="utf-8") as f:
        rings = [json.loads(line)["geometry"]["coordinates"][0] for line in f]
    return [
        {"id": ML_ID_BASE + k * 16 + n, "kind": "House", "height": 0.0, "footprint": fp}
        for k, ring in enumerate(rings)
        for n, fp in enumerate(pieces(ring)[:16])
    ]


# The photos of the town show no big flat-roofed blocks: every block is a huddle of houses, each a
# room or two wide, stepping up and down a storey from its neighbours. Both sources often draw such a
# block as one outline, so a large plain house footprint is cut into units across its long side (and
# into two rows when it is deep), each with its own height. Named buildings, churches and anything OSM
# gives a height or a storey count for are left whole.

SPLIT_AREA = 170.0  # footprints larger than this are a block, not a house
UNIT_WIDTH = (7.0, 12.0)  # street frontage of one house
ROW_DEPTH = 17.0  # deeper blocks are two rows of houses, back to back
UNIT_MIN_AREA = 9.0


def cuts(length: float, key: str) -> list:
    """Positions along a side where it is cut into house fronts of varied width."""
    widths = [UNIT_WIDTH[0] + (UNIT_WIDTH[1] - UNIT_WIDTH[0]) * stable_unit(f"{key}:{i}") for i in range(int(length / UNIT_WIDTH[0]) + 1)]
    edges = [sum(widths[: i + 1]) for i in range(len(widths))]
    inner = [e for e in edges if e < length - UNIT_WIDTH[0] / 2]
    return [0.0, *inner, length]


def split_block(b: dict) -> list:
    """A block-sized plain house as its houses; anything else unchanged."""
    block = solid(b["footprint"])
    if b["kind"] != "House" or "name" in b or b.get("_fixed") or block.area < SPLIT_AREA:
        return [b]
    frame = block.minimum_rotated_rectangle.exterior.coords
    o, p, q = frame[0], frame[1], frame[3]
    (o, p, q) = (o, p, q) if math.dist(o, p) >= math.dist(o, q) else (o, q, p)
    length, depth = math.dist(o, p), math.dist(o, q)
    u = ((p[0] - o[0]) / length, (p[1] - o[1]) / length)
    v = ((q[0] - o[0]) / depth, (q[1] - o[1]) / depth)
    rows = [0.0, depth] if depth < ROW_DEPTH else [0.0, depth * (0.42 + 0.16 * stable_unit(f"{b['id']}:row")), depth]

    def at(s: float, t: float) -> tuple:
        return (o[0] + u[0] * s + v[0] * t, o[1] + u[1] * s + v[1] * t)

    cells = [
        Polygon([at(s0, t0), at(s1, t0), at(s1, t1), at(s0, t1)])
        for r, (t0, t1) in enumerate(zip(rows, rows[1:]))
        for s0, s1 in zip(*(lambda c: (c, c[1:]))(cuts(length, f"{b['id']}:{r}")))
    ]
    units = [ring_of(g) for c in cells for g in parts(block.intersection(c), UNIT_MIN_AREA)]
    units = [fp for fp in units if len(fp) >= 3]
    return [{"id": b["id"] * 100 + n + 1, "kind": "House", "height": 0.0, "footprint": fp} for n, fp in enumerate(units[:99])] or [b]


# --- terrain raster ----------------------------------------------------------------------
#
# The OSM coastline around Parikia is a coarse import (source=PGS) that cuts straight through the
# old town. The real waterfront is better described by where people built and walked, so land is:
#   inside the coastline polygon  OR  near a building or a path,
# followed by a morphological close to fill the gaps between them. Piers are a separate cell value.

CELL = 2.0
# Cell values. Land is split by what covers it; 1 stays "paved town ground" so older readers still work.
SEA, PAVED, PIER, SCRUB, GRASS, SAND, WOOD, ROCK, DIRT, COURTYARD, GARDEN = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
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


def terrain_grid(rect, land, buildings, paths, piers, areas, rocks=()) -> dict:
    cols = int(math.ceil((rect[2] - rect[0]) / CELL))
    rows = int(math.ceil((rect[3] - rect[1]) / CELL))
    grid = [[SEA] * cols for _ in range(rows)]
    grid = [[LAND if land[j][i] else SEA for i in range(cols)] for j in range(rows)]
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
    for poly in rocks:
        fill_polygon(grid, poly, rect, ROCK, cols, rows)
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
            # Left normal is (-dy, dx); look beyond the pavement, out across a quay or a rock bank.
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            hits += any(
                sea(mx - dy / n * reach * sign, my + dx / n * reach * sign)
                for reach in (path["width"] / 2 + SIDEWALK_WIDTH + d for d in (6.0, 10.0, 14.0, 18.0))
            )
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


REVETMENT_REACH = 25.0


def point_in_polygon(p, poly) -> bool:
    inside = False
    for a, b in zip(poly, poly[1:] + poly[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0] + (p[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            inside = not inside
    return inside


def close_quays(terrain: dict, walls: list) -> dict:
    """The coarse coastline leaves strips and pockets of sea between the seafront road and the real
    quay edge or rock bank (a "canal" along the promenade). With the quay walls drawn in as a barrier,
    sea that no longer reaches open water is paved ground."""
    grid = [row[:] for row in terrain["_grid"]]
    cell, (ox, oy) = terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    barrier = [row[:] for row in grid]
    for wall in walls:
        for x, y in densify_line(wall, cell * 0.25):
            c, r = int((x - ox) / cell), int((y - oy) / cell)
            if 0 <= r < rows and 0 <= c < cols:
                barrier[r][c] = PAVED
    closed = fill_enclosed_sea(barrier, cols, rows)
    grid = [[PAVED if v == SEA and closed[r][c] != SEA else v for c, v in enumerate(row)] for r, row in enumerate(grid)]
    return {**terrain, "runs": [rle(row) for row in grid], "_grid": grid}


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
TRUNK_RADIUS = {"Pine": 0.22, "Olive": 0.26, "Palm": 0.24, "Tamarisk": 0.2, "Broadleaf": 0.4}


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


def plant_seafront(terrain: dict, paths: list, buildings: list, keep_clear: list, bays: list) -> list:
    """bays: the bodies of the surveyed parked vehicles. A palm is not planted in a parking bay: the
    aerial survey sees cars along the harbour road's land kerb and no palm row there."""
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
            and all(bay.distance(Point(x, y)) > TRUNK_RADIUS["Palm"] + 0.3 for bay in bays)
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
    """Elevation (m) at a lat/lon, bilinear over the Copernicus GLO-30 crop in dem_dir (a PNG in the
    Terrarium encoding on the model's own 1 arc-second lat/lon grid; crop_dem.py makes it)."""
    meta = json.loads((dem_dir / f"{DEM_NAME}.json").read_text(encoding="utf-8"))
    width, channels, rows = read_png_rgb(dem_dir / f"{DEM_NAME}.png")
    assert width == meta["width"] and len(rows) == meta["height"], f"{DEM_NAME}.png does not match its .json"

    def pixel(i: int, j: int) -> float:
        i, j = min(width - 1, max(0, i)), min(len(rows) - 1, max(0, j))
        r, g, b = rows[j][i * channels : i * channels + 3]
        return r * 256 + g + b / 256 - 32768

    def at(lat: float, lon: float) -> float:
        fx = (lon - meta["west"]) / meta["step"]
        fy = (meta["north"] - lat) / meta["step"]
        x0, y0 = math.floor(fx), math.floor(fy)
        tx, ty = fx - x0, fy - y0
        top = pixel(x0, y0) * (1 - tx) + pixel(x0 + 1, y0) * tx
        bottom = pixel(x0, y0 + 1) * (1 - tx) + pixel(x0 + 1, y0 + 1) * tx
        return top * (1 - ty) + bottom * ty

    return at


def to_latlon(x: float, y: float) -> tuple[float, float]:
    return ORIGIN[0] + y / M_PER_DEG_LAT, ORIGIN[1] + x / M_PER_DEG_LON


# --- elevation: from a surface model to the ground ------------------------------------------------
#
# Every free elevation model at 30 m is a surface model: it sees roofs, not streets, and it blurs the
# step between the town and the sea over a pixel or two (about 30-45 m). Measured against the waterfront
# (README, Decisions 2026-12-11) that put the harbour quays 3-5 m above the water and the town behind
# them several metres too high. So the converter rebuilds the ground in steps:
#   1. rooftops and tree tops: the buildings' share of the surface (ROOF_BIAS x their height x the
#      share of ground they cover, blurred as the model blurs) is taken off, and CANOPY_BIAS where the
#      pine grove stands; the rest is smoothed (GROUND_BLUR), as the model's noise is metres at its pixel;
#   2. the shore: quays, streets and squares are never below QUAY_LEVEL; behind the harbour quay
#      walls the broad level of the land is brought down to a flat harbour plain (harbour_plain), and
#      within the model's blur of the water the ground is no higher than a coastal plain rising from
#      QUAY_LEVEL at the edge (shore_cap); beach sand runs down to BEACH_FOOT and armour stone to ROCK_FOOT;
#   3. cliffs: where the coast is natural ground with no quay, road, beach or armour, and the land
#      just inland is high (the rocky coast south-west of the town), the top is held up to the
#      water's edge instead (hold_cliffs);
#   4. piers and quays at QUAY_LEVEL, roads levelled across (level_roads).
ROOF_BIAS = 0.75  # the model reads a built-up area this share of its building volume too high (fitted)
ROOF_BLUR = 15.0  # metres (Gaussian sigma): how far the model spreads a roof or a crown
CANOPY_BIAS = 4.0  # and reads the pine grove (wood cover) this much too high
GROUND_BLUR = 10.0  # metres (Gaussian sigma): what is left is smoothed, the model is noisy at its pixel size
SHORE_GRADE = 0.03  # within the model's blur of the water the ground rises 3 % from the quay ...
SHORE_CURVE = 0.0009  # ... and ever more steeply inland (9 % at 35 m, 21 % at 100 m), so hills keep their shape
HARBOUR_GRADE = 0.02  # behind the harbour quay walls a flat plain: 2 % for HARBOUR_PLAIN metres,
HARBOUR_PLAIN = 110.0  # about 3 m at the start, 110 m from the marina quay wall, as someone who knows the town puts it,
HARBOUR_CURVE = 0.0006  # then steepening (7 % at 150 m, 13 % at 200 m), so the hills behind keep their shape
HARBOUR_TREND = 40.0  # metres (Gaussian sigma): the broad level of the land that the harbour plain lowers
BEACH_FOOT = 0.3  # sand meets the sea this high
BEACH_GRADE = 0.06  # and rises this much per metre up the beach
CLIFF_REACH = 20.0  # metres inland over which a cliff top is held up to the water's edge
CLIFF_RISE = 4.0  # a natural shore is a cliff if the ground within CLIFF_REACH is at least this high
CLIFF_ROAD_CLEAR = 25.0  # no cliffs where a seafront road (one with a promenade) runs along the shore
CLIFF_PATH_CLEAR = 12.0  # nor where any road, street or lane runs this close to the water, low down
CLIFF_RELIEF = 20.0  # near a cliff the shore cap is lifted by this much, fading out over CLIFF_FADE
CLIFF_FADE = 80.0
ROAD_LEVEL_KINDS = ("Road", "Street", "Alley")
ROAD_BLEND = 2.5  # metres beyond a road's edge over which levelling fades out


def distance_field(grid, seeds, limit: int) -> list:
    """Chessboard distance in cells from the nearest seed cell, capped at limit (BFS)."""
    rows, cols = len(grid), len(grid[0])
    dist = [[limit] * cols for _ in range(rows)]
    frontier = [(r, c) for r, c in seeds if 0 <= r < rows and 0 <= c < cols]
    for r, c in frontier:
        dist[r][c] = 0
    for d in range(1, limit):
        nxt = []
        for r, c in frontier:
            for rr in (r - 1, r, r + 1):
                for cc in (c - 1, c, c + 1):
                    if 0 <= rr < rows and 0 <= cc < cols and dist[rr][cc] > d:
                        dist[rr][cc] = d
                        nxt.append((rr, cc))
        frontier = nxt
    return dist


def chamfer(seed, step: float) -> list:
    """Distance in metres from the nearest True cell of `seed` (two-pass chamfer, 1 and sqrt 2 per
    step: within 8 % of the straight-line distance, and round enough that a cap built on it has no
    corners). Far from every seed it is large, not infinite."""
    rows, cols = len(seed), len(seed[0])
    far = 1e6
    d = [[0.0 if seed[r][c] else far for c in range(cols)] for r in range(rows)]
    diag = math.sqrt(2) * step
    # Mutating one buffer in place is what makes a chamfer pass linear; it never leaves this function.
    for r in range(rows):
        row, up = d[r], d[r - 1] if r else None
        for c in range(cols):
            v = row[c]
            if c:
                v = min(v, row[c - 1] + step)
            if up is not None:
                v = min(v, up[c] + step, up[c - 1] + diag if c else far, up[c + 1] + diag if c + 1 < cols else far)
            row[c] = v
    for r in range(rows - 1, -1, -1):
        row, down = d[r], d[r + 1] if r + 1 < rows else None
        for c in range(cols - 1, -1, -1):
            v = row[c]
            if c + 1 < cols:
                v = min(v, row[c + 1] + step)
            if down is not None:
                v = min(v, down[c] + step, down[c - 1] + diag if c else far, down[c + 1] + diag if c + 1 < cols else far)
            row[c] = v
    return d


def blur(heights, sigma: float) -> list:
    """Separable Gaussian blur of a node grid (sigma in nodes), edges extended."""
    radius = int(3 * sigma) + 1
    weights = [math.exp(-0.5 * (k / sigma) ** 2) for k in range(-radius, radius + 1)]
    total = sum(weights)

    def line(v: list) -> list:
        n = len(v)
        return [sum(w * v[min(n - 1, max(0, i + k - radius))] for k, w in enumerate(weights)) / total for i in range(n)]

    across = [line(row) for row in heights]
    return transpose([line(col) for col in transpose(across)])


def roof_volume(buildings: list, rect, cols: int, rows: int) -> list:
    """Building height times the share of ground buildings cover, per elevation node (0 to cols, 0 to
    rows), counted on a 1 m raster: what the surface model sees above the ground there."""
    acc: dict = {}
    for b in buildings:
        for ci, cj in polygon_cells(b["footprint"], rect, 1.0):
            key = (int((cj + 0.5) / DEM_CELL + 0.5), int((ci + 0.5) / DEM_CELL + 0.5))
            acc[key] = acc.get(key, 0.0) + b["height"]
    area = DEM_CELL * DEM_CELL
    return [[acc.get((j, i), 0.0) / area for i in range(cols + 1)] for j in range(rows + 1)]


def shore_kinds(terrain: dict, bare, rect, paths: list, walls: list) -> tuple:
    """Split the water's edge into soft shore (quays, harbour edges, promenades, beaches, armour stone,
    town ground running down to the water), the harbour part of it (along the quay walls) and
    cliffs, as three seed masks of sea cells next to land.

    A shore is a cliff only where nothing built or sandy reaches the water (no seafront road within
    CLIFF_ROAD_CLEAR, no road, street or lane running low (bare ground under CLIFF_RISE) within
    CLIFF_PATH_CLEAR, no quay wall, beach, armour stone
    or pier) and the bare ground within CLIFF_REACH is at least CLIFF_RISE high. The old rule had only
    the first and third tests, so it held the harbour edges north of the ferry quay and by the
    marina at the height of the town behind them: walls of ground 3-5 m high at the quays."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])

    def cells_along(lines) -> list:
        return [(int((y - oy) / cell), int((x - ox) / cell)) for pts in lines for x, y in densify_line(pts, cell * 0.5)]

    def bare_at(x: float, y: float) -> float:
        j = min(len(bare) - 1, max(0, int((y - rect[1]) / DEM_CELL + 0.5)))
        return bare[j][min(len(bare[0]) - 1, max(0, int((x - rect[0]) / DEM_CELL + 0.5)))]

    prom = distance_field(grid, cells_along([p["points"] for p in paths if p.get("promenade", "None") != "None"]), int(CLIFF_ROAD_CLEAR / cell) + 1)
    # Only the low stretches of a lane keep a shore soft: the lanes along the SW cliff tops run high
    # above the water, and counting them notched the cliff with V-shaped gaps.
    low_lanes = [[(x, y) for x, y in densify_line(p["points"], cell * 0.5) if bare_at(x, y) < CLIFF_RISE] for p in paths if p["kind"] in ROAD_LEVEL_KINDS]
    lanes = distance_field(grid, [(int((y - oy) / cell), int((x - ox) / cell)) for pts in low_lanes for x, y in pts], int(CLIFF_PATH_CLEAR / cell) + 1)
    built = distance_field(
        grid,
        cells_along(walls) + [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] in (SAND, ROCK, PIER)],
        5,
    )
    reach = int(CLIFF_REACH / DEM_CELL)

    def rise(r: int, c: int) -> float:
        i, j = int((ox + (c + 0.5) * cell - rect[0]) / DEM_CELL + 0.5), int((oy + (r + 0.5) * cell - rect[1]) / DEM_CELL + 0.5)
        return max(
            bare[jj][ii]
            for jj in range(max(0, j - reach), min(len(bare), j + reach + 1))
            for ii in range(max(0, i - reach), min(len(bare[0]), i + reach + 1))
        )

    def neighbours(r: int, c: int):
        return ((rr, cc) for rr in (r - 1, r, r + 1) for cc in (c - 1, c, c + 1) if 0 <= rr < rows and 0 <= cc < cols)

    shore = [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] != SEA and any(grid[rr][cc] == SEA for rr, cc in neighbours(r, c))]
    cliff = {
        (r, c)
        for r, c in shore
        if prom[r][c] > int(CLIFF_ROAD_CLEAR / cell)
        and lanes[r][c] > int(CLIFF_PATH_CLEAR / cell)
        and built[r][c] >= 4
        and rise(r, c) >= CLIFF_RISE
    }
    soft_sea = [[False] * cols for _ in range(rows)]
    cliff_sea = [[False] * cols for _ in range(rows)]
    for r, c in shore:
        target = cliff_sea if (r, c) in cliff else soft_sea
        for rr, cc in neighbours(r, c):
            if grid[rr][cc] == SEA:
                target[rr][cc] = True
    # A sea cell between a cliff and a soft stretch counts for the cliff, so the cap stays off its top.
    soft_sea = [[s and not k for s, k in zip(srow, krow)] for srow, krow in zip(soft_sea, cliff_sea)]
    # Harbour edges: the water along the quay walls (seawalls: promenade quays near the harbour piers).
    # Not every jetty: the little ones along the west seafront stand below the old town's hill.
    quay = distance_field(grid, cells_along(walls), 4)
    harbour_sea = [[s and quay[r][c] <= 3 for c, s in enumerate(srow)] for r, srow in enumerate(soft_sea)]
    print(f"shore: {len(shore)} land cells at the water, {len(cliff)} of them cliff")
    return soft_sea, harbour_sea, cliff_sea


def at_nodes(field, terrain: dict, rect, cols: int, rows: int) -> list:
    """A terrain-raster field sampled at the elevation nodes."""
    cell, (ox, oy) = terrain["cell"], terrain["origin"]
    r_max, c_max = len(field) - 1, len(field[0]) - 1
    return [
        [field[min(r_max, max(0, int((rect[1] + j * DEM_CELL - oy) / cell)))][min(c_max, max(0, int((rect[0] + i * DEM_CELL - ox) / cell)))] for i in range(cols + 1)]
        for j in range(rows + 1)
    ]


def near_cover(terrain: dict, rect, j: int, i: int, covers: tuple, radius: int = 1) -> bool:
    """Whether a terrain cell within radius cells of node (j, i) has one of the covers."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    r, c = int((rect[1] + j * DEM_CELL - oy) / cell), int((rect[0] + i * DEM_CELL - ox) / cell)
    return any(
        grid[rr][cc] in covers
        for rr in range(r - radius, r + radius + 1)
        for cc in range(c - radius, c + radius + 1)
        if 0 <= rr < len(grid) and 0 <= cc < len(grid[0])
    )


def ground_floor(heights, rect, terrain: dict) -> list:
    """Land is never below the quays, except beach sand and armour stone, which run down to the sea."""
    return [
        [
            max(BEACH_FOOT if near_cover(terrain, rect, j, i, (SAND,), 2) else ROCK_FOOT if near_cover(terrain, rect, j, i, (ROCK,), 2) else QUAY_LEVEL, h)
            for i, h in enumerate(row)
        ]
        for j, row in enumerate(heights)
    ]


def shore_cap(heights, soft, cliff) -> list:
    """Near soft shore the ground is no higher than a coastal plain rising from the quay
    (QUAY_LEVEL + SHORE_GRADE d + SHORE_CURVE d^2 at d metres from the water). Close to a cliff the
    cap is lifted out of the way (CLIFF_RELIEF, fading over CLIFF_FADE), so a cliff top beside a
    little harbour keeps its height and the lift never makes a step. soft and cliff are distances
    in metres at each node."""

    def cap(d: float, dc: float) -> float:
        relief = CLIFF_RELIEF * max(0.0, 1.0 - max(0.0, dc - CLIFF_REACH) / CLIFF_FADE)
        return QUAY_LEVEL + SHORE_GRADE * d + SHORE_CURVE * d * d + relief

    return [[min(h, cap(d, dc)) for h, d, dc in zip(row, srow, crow)] for row, srow, crow in zip(heights, soft, cliff)]


def harbour_plain(heights, harbour) -> list:
    """Behind the harbour quay walls the land is a flat plain: its broad level (the heights blurred
    over HARBOUR_TREND) is brought down to QUAY_LEVEL + HARBOUR_GRADE d, steepening by HARBOUR_CURVE
    beyond HARBOUR_PLAIN metres. Only the broad level is lowered, by a smooth amount, so a rise on the
    plain such as the Kastro keeps its height above its surroundings (harbour: metres from the quay
    walls at each node)."""

    def plain(d: float) -> float:
        return QUAY_LEVEL + HARBOUR_GRADE * d + HARBOUR_CURVE * max(0.0, d - HARBOUR_PLAIN) ** 2

    trend = blur(heights, HARBOUR_TREND / DEM_CELL)
    excess = blur([[max(0.0, t - plain(d)) for t, d in zip(trow, drow)] for trow, drow in zip(trend, harbour)], ROOF_BLUR / DEM_CELL)
    return [[h - e for h, e in zip(row, erow)] for row, erow in zip(heights, excess)]


def hold_cliffs(heights, ground, rect, terrain: dict, cliff) -> list:
    """The 30 m model smooths the rocky coast south of the town into a slope down to the sea, but it
    ends in a cliff (someone who knows the town; aerial imagery). Land within CLIFF_REACH of a cliff
    shore (shore_kinds) is held at the highest ground just inland, so the drop happens at the
    water's edge, where the renderer and the rules already put a face."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    nodes = int(CLIFF_REACH / DEM_CELL)

    def cell_of(i: int, j: int) -> tuple[int, int]:
        x, y = rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL
        return min(rows - 1, max(0, int((y - oy) / cell))), min(cols - 1, max(0, int((x - ox) / cell)))

    def held(j: int, i: int) -> float:
        r, c = cell_of(i, j)
        if grid[r][c] == SEA or cliff[j][i] > CLIFF_REACH:
            return heights[j][i]
        inland = [
            ground[jj][ii]
            for jj in range(max(0, j - nodes), min(len(ground), j + nodes + 1))
            for ii in range(max(0, i - nodes), min(len(ground[0]), i + nodes + 1))
            if grid[cell_of(ii, jj)[0]][cell_of(ii, jj)[1]] != SEA
        ]
        return max([heights[j][i]] + inland)

    return [[held(j, i) for i in range(len(heights[0]))] for j in range(len(heights))]


ROCK_FOOT = 0.2  # armour stone meets the sea this high
ROCK_GRADE = 0.5  # and rises this much per metre towards the road


def slope_rocks(heights, rect, terrain: dict) -> list:
    """An armour-stone bank falls from the road to the water: on rock cells the ground is no higher
    than ROCK_FOOT plus ROCK_GRADE per metre from the sea."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    sea = distance_field(grid, [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == SEA], 16)

    def sloped(j: int, i: int) -> float:
        x, y = rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL
        r, c = min(rows - 1, max(0, int((y - oy) / cell))), min(cols - 1, max(0, int((x - ox) / cell)))
        near = [grid[rr][cc] for rr in (r - 1, r, r + 1) for cc in (c - 1, c, c + 1) if 0 <= rr < rows and 0 <= cc < cols]
        if ROCK not in near:
            return heights[j][i]
        return max(ROCK_FOOT, min(heights[j][i], ROCK_FOOT + ROCK_GRADE * sea[r][c] * cell))

    return [[sloped(j, i) for i in range(len(heights[0]))] for j in range(len(heights))]


def level_roads(heights, rect, paths: list) -> list:
    """Roads are level across: each node near a road takes the height of the nearest point on its
    centreline (so the road keeps its slope along its length), fading back to the ground beyond the
    edge. Where roads overlap, their levels are averaged by weight. Steps keep their slope."""
    rows, cols = len(heights), len(heights[0])

    def sample(x: float, y: float) -> float:
        fx = min(cols - 1.001, max(0.0, (x - rect[0]) / DEM_CELL))
        fy = min(rows - 1.001, max(0.0, (y - rect[1]) / DEM_CELL))
        i, j = int(fx), int(fy)
        tx, ty = fx - i, fy - j
        bottom = heights[j][i] * (1 - tx) + heights[j][i + 1] * tx
        top = heights[j + 1][i] * (1 - tx) + heights[j + 1][i + 1] * tx
        return bottom * (1 - ty) + top * ty

    acc: dict = {}
    for p in paths:
        if p["kind"] not in ROAD_LEVEL_KINDS:
            continue
        half = p["width"] / 2
        outer = half + ROAD_BLEND
        for a, b in zip(p["points"], p["points"][1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            if length2 < 1e-9:
                continue
            i0 = max(0, int((min(a[0], b[0]) - outer - rect[0]) / DEM_CELL))
            i1 = min(cols - 1, int((max(a[0], b[0]) + outer - rect[0]) / DEM_CELL) + 1)
            j0 = max(0, int((min(a[1], b[1]) - outer - rect[1]) / DEM_CELL))
            j1 = min(rows - 1, int((max(a[1], b[1]) + outer - rect[1]) / DEM_CELL) + 1)
            for j in range(j0, j1 + 1):
                for i in range(i0, i1 + 1):
                    x, y = rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL
                    t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / length2))
                    cx, cy = a[0] + dx * t, a[1] + dy * t
                    d = math.hypot(x - cx, y - cy)
                    if d >= outer:
                        continue
                    w = 1.0 if d <= half else 1.0 - (d - half) / ROAD_BLEND
                    sw, sh, best = acc.get((j, i), (0.0, 0.0, 0.0))
                    acc[(j, i)] = (sw + w, sh + w * sample(cx, cy), max(best, w))

    def levelled(j: int, i: int) -> float:
        if (j, i) not in acc:
            return heights[j][i]
        sw, sh, w = acc[(j, i)]
        return heights[j][i] * (1 - w) + (sh / sw) * w

    return [[levelled(j, i) for i in range(cols)] for j in range(rows)]


def slope_beaches(heights, rect, terrain: dict, sea) -> list:
    """Beach sand runs down into the water: near sand the ground is no higher than BEACH_FOOT plus
    BEACH_GRADE per metre from the sea (sea: distance in metres at each node)."""
    return [
        [min(h, BEACH_FOOT + BEACH_GRADE * d) if near_cover(terrain, rect, j, i, (SAND,)) else h for i, (h, d) in enumerate(zip(row, srow))]
        for j, (row, srow) in enumerate(zip(heights, sea))
    ]


def flatten_piers(heights, rect, terrain: dict) -> list:
    """Piers and moles are decks at QUAY_LEVEL: the renderer draws them flat there (PIER_TOP in the
    client), so the rules must stand the player at the same height."""
    return [[QUAY_LEVEL if near_cover(terrain, rect, j, i, (PIER,)) else h for i, h in enumerate(row)] for j, row in enumerate(heights)]


def elevation_grid(rect, dem, terrain: dict, paths: list, buildings: list, walls: list) -> dict:
    """Heights at grid nodes every DEM_CELL metres: the surface model with the rooftops taken off,
    the shore rebuilt (ground_floor, shore_cap, hold_cliffs, slope_rocks, slope_beaches,
    flatten_piers) and roads levelled across (level_roads). See "elevation: from a surface model to
    the ground" above.

    The grid describes the land surface everywhere; whether a point is sea is the terrain raster's
    business. That keeps interpolated heights on the waterfront from dipping under the sea."""
    cols = int(math.ceil((rect[2] - rect[0]) / DEM_CELL))
    rows = int(math.ceil((rect[3] - rect[1]) / DEM_CELL))
    raw = [[dem(*to_latlon(rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL)) for i in range(cols + 1)] for j in range(rows + 1)]
    cell = terrain["cell"]
    grid = terrain["_grid"]
    roofs = blur(roof_volume(buildings, rect, cols, rows), ROOF_BLUR / DEM_CELL)
    crowns = blur(at_nodes([[float(v == WOOD) for v in row] for row in grid], terrain, rect, cols, rows), ROOF_BLUR / DEM_CELL)
    bare = [
        [h - ROOF_BIAS * v - CANOPY_BIAS * w for h, v, w in zip(hrow, vrow, wrow)] for hrow, vrow, wrow in zip(raw, roofs, crowns)
    ]
    smooth = ground_floor(blur(bare, GROUND_BLUR / DEM_CELL), rect, terrain)
    soft_sea, harbour_sea, cliff_sea = shore_kinds(terrain, smooth, rect, paths, walls)
    soft = at_nodes(chamfer(soft_sea, cell), terrain, rect, cols, rows)
    harbour = at_nodes(chamfer(harbour_sea, cell), terrain, rect, cols, rows)
    cliff = at_nodes(chamfer(cliff_sea, cell), terrain, rect, cols, rows)
    sea = at_nodes(chamfer([[v == SEA for v in row] for row in grid], cell), terrain, rect, cols, rows)
    lowered = ground_floor(harbour_plain(smooth, harbour), rect, terrain)
    shore = hold_cliffs(shore_cap(lowered, soft, cliff), smooth, rect, terrain, cliff)
    heights = level_roads(flatten_piers(slope_beaches(slope_rocks(shore, rect, terrain), rect, terrain, sea), rect, terrain), rect, paths)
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


# --- surveyed detail ---------------------------------------------------------------------------
#
# OSM is thin in places that matter for the game (no parking, no lot surfaces, missing lanes), so
# small areas get surveyed by hand from aerial imagery and photos (see docs/spawn-area.md): one
# JSON file per area in assets/source/, all in the game's local frame. Add a file to SURVEYS to
# bring in another area; every reader below takes the whole list. Only what a survey is fairly
# sure of is used: "low" confidence items stay suggestions.
SURVEYS = [ASSETS / "source" / "spawn-area.json", ASSETS / "source" / "start-and-seafront.json"]
TRUSTED = ("high", "medium")
SURVEY_PATH_ID_BASE = 8_000_000_000_000  # clear of OSM way ids and below the ML footprints' base
VEHICLE_KINDS = {"car": "Car", "van": "Van", "scooter": "Scooter"}
# Length along the heading and width, metres. Must match VehicleKind::size in crates/core/src/world.rs
# (and SIZE in blender_vehicles.py), so what is checked here is what the player bumps into.
VEHICLE_SIZE = {"Car": (4.2, 1.78), "Van": (4.5, 1.86), "Scooter": (1.85, 0.7)}
# Bare earth and pale gravel look alike from above and both read as "unpaved lot": one cover.
SURVEY_COVER = {"Dirt": DIRT, "Gravel": DIRT}


def load_surveys(paths: list) -> list:
    """Each existing survey file, tagged with its name (the prefix of the ids made from it)."""
    return [{**json.loads(p.read_text(encoding="utf-8")), "_name": p.stem} for p in paths if p.exists()]


def trusted(surveys: list, key: str) -> list:
    """(survey name, item) for every trusted item of one kind across the surveys."""
    return [(s["_name"], item) for s in surveys for item in s.get(key, []) if item.get("confidence") in TRUSTED]


def survey_paths(surveys: list) -> list:
    """Lanes OSM is missing, in world.json's path shape, so they cut buildings, pave the terrain and
    level the ground exactly like the OSM ones. Ids are a stable hash of the survey's string id."""
    return [
        {
            "id": SURVEY_PATH_ID_BASE + int(hashlib.sha256(f"{name}/{p['id']}".encode()).hexdigest()[:9], 16),
            "kind": p["kind"],
            "width": p["width"],
            "surface": p["surface"],
            "sidewalk": "None",
            "markings": "None",
            "points": [tuple(q) for q in p["points"]],
        }
        for name, p in trusted(surveys, "paths")
    ]


CENTRELINE_STEP = 4.0  # metres between the vertices of a moved centreline, so its offset can vary smoothly


def shifted_centreline(points: list, anchors: list) -> list:
    """A surveyed centreline: each vertex of the OSM line moved sideways by an offset that varies
    along it (anchors: [x, y, offset], a point on the line and metres to the left of the way's
    direction). Between anchors the offset eases in and out (smoothstep), so the road bends gently
    away from the OSM line and back; before the first and after the last anchor it is 0, which is
    why the anchors at both ends are 0. Returns (old vertex, new vertex) pairs, densified to
    CENTRELINE_STEP, the original vertices among them."""
    raw = densify_line(list(points), CENTRELINE_STEP)
    dense = [q for k, q in enumerate(raw) if k == 0 or math.dist(q, raw[k - 1]) > 1e-6]
    along = [0.0]
    for a, b in zip(dense, dense[1:]):
        along.append(along[-1] + math.dist(a, b))

    def station(x: float, y: float) -> float:
        # Arc length of the nearest point of the line to (x, y).
        best = min(
            range(len(dense) - 1),
            key=lambda k: point_segment_distance((x, y), dense[k], dense[k + 1]),
        )
        a, b = dense[best], dense[best + 1]
        seg = math.dist(a, b)
        t = max(0.0, min(1.0, ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / (seg * seg)))
        return along[best] + t * seg

    marks = sorted((station(x, y), offset) for x, y, offset in anchors)

    def offset_at(s: float) -> float:
        spans = [(s0, o0, s1, o1) for (s0, o0), (s1, o1) in zip(marks, marks[1:]) if s0 <= s <= s1]
        if not spans:
            return 0.0
        s0, o0, s1, o1 = spans[0]
        t = (s - s0) / (s1 - s0) if s1 > s0 else 0.0
        return o0 + (o1 - o0) * t * t * (3 - 2 * t)

    def normal(k: int) -> tuple[float, float]:
        # Left normal of the line at vertex k: the mean of the two segments' directions.
        a, b = dense[max(0, k - 1)], dense[min(len(dense) - 1, k + 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1.0
        return -dy / n, dx / n

    return [(q, (q[0] + normal(k)[0] * offset_at(s), q[1] + normal(k)[1] * offset_at(s))) for k, (q, s) in enumerate(zip(dense, along))]


def survey_corrections(surveys: list, paths: list) -> list:
    """Apply the trusted path corrections (width, and a surveyed centreline); say which corrections
    are not applied and why. A moved road takes the ends of the side streets that meet it along, so
    junctions stay joined."""
    corrections = [c for _, c in trusted(surveys, "corrections")]
    widths = {c["id"]: c["value"] for c in corrections if c["target"] == "path" and c["field"] == "width"}
    lines = {c["id"]: c["value"] for c in corrections if c["target"] == "path" and c["field"] == "centreline"}
    for c in corrections:
        if not (c["target"] == "path" and c["field"] in ("width", "centreline")):
            print(f"survey: correction of {c['target']} {c['id']} ({c['field']}) not applied: no rule for it")
    found = {p["id"] for p in paths} & (set(widths) | set(lines))
    for missing in sorted((set(widths) | set(lines)) - found):
        print(f"survey: path {missing} to correct is not in the map")
    for pid in sorted(found & set(widths)):
        print(f"survey: path {pid} width -> {widths[pid]} m")
    moved = {p["id"]: shifted_centreline(p["points"], lines[p["id"]]) for p in paths if p["id"] in lines}
    for pid, pairs in moved.items():
        print(f"survey: path {pid} centreline moved by up to {max(math.dist(a, b) for a, b in pairs):.1f} m")
    # Old vertex -> new vertex of every moved road, to carry the junctions with it.
    shift = {(round(a[0], 3), round(a[1], 3)): b for pairs in moved.values() for a, b in pairs}

    def joined(q):
        return shift.get((round(q[0], 3), round(q[1], 3)), q)

    return [
        p
        | ({"width": widths[p["id"]]} if p["id"] in widths else {})
        | ({"points": [b for _, b in moved[p["id"]]]} if p["id"] in moved else {"points": [joined(q) for q in p["points"]]})
        for p in paths
    ]


def survey_areas(surveys: list) -> list:
    """(cover, polygon) for the trusted ground patches whose surface the game has a cover for."""
    return [
        (SURVEY_COVER[a["surface"]], ccw([tuple(q) for q in a["polygon"]]))
        for _, a in trusted(surveys, "areas")
        if a["surface"] in SURVEY_COVER
    ]


# Crown radius of a Broadleaf model at size 1 (blender_trees.py BROADLEAF_CANOPY): a surveyed canopy
# of radius R is planted at size R / 5.
BROADLEAF_CANOPY = 5.0
# The same for an olive (blender_trees.py olive crowns are about this wide at size 1).
OLIVE_CANOPY = 2.4
SURVEY_TREE_KINDS = {"Broadleaf": "Broadleaf", "Olive": "Olive", "Araucaria": "Araucaria"}
CANOPY_AT_SIZE_1 = {"Broadleaf": BROADLEAF_CANOPY, "Olive": OLIVE_CANOPY}


def survey_trees(surveys: list, buildings: list) -> list:
    """The trusted surveyed trees, sized to their measured canopy. A trunk that would stand inside
    a building is left out and reported."""
    houses = [(solid(b["footprint"]), b["id"]) for b in buildings]

    def tree(name: str, t: dict) -> dict:
        kind = SURVEY_TREE_KINDS[t["kind"]]
        # A Norfolk pine is sized by its measured height, the others by their canopy.
        size = t["height"] / ARAUCARIA_HEIGHT if kind == "Araucaria" else t["canopy_radius"] / CANOPY_AT_SIZE_1[kind]
        key = f"{name}/{t['id']}"
        return {
            "kind": kind,
            "pos": [round(t["pos"][0], 2), round(t["pos"][1], 2)],
            "size": round(size, 3),
            "trunk": round(t["trunk_radius"] if "trunk_radius" in t else TRUNK_RADIUS[kind] * size, 3),
            "turn": round(stable_unit(key + ":turn") * math.tau, 3),
        }

    candidates = [(f"{name}/{t['id']}", tree(name, t)) for name, t in trusted(surveys, "trees") if t["kind"] in SURVEY_TREE_KINDS]
    clashes = {
        key: [bid for poly, bid in houses if poly.intersects(Point(t["pos"]).buffer(t["trunk"]))] for key, t in candidates
    }
    for key, hit in clashes.items():
        if hit:
            print(f"survey: tree {key} left out: trunk inside building {', '.join(map(str, hit))}")
    print(f"survey: {sum(1 for h in clashes.values() if not h)} trees planted")
    return [t for key, t in candidates if not clashes[key]]


# Surveyed walls, hedges and kerbs. Thickness across the drawn line, metres: must match
# BarrierKind::thickness in crates/core/src/world.rs, which cuts the same lines into the solids the
# player bumps into. Kerbs are drawn but stepped over (BarrierKind::contact).
BARRIER_THICKNESS = {"Wall": 0.45, "Hedge": 1.0, "Kerb": 0.25}
SOLID_BARRIERS = ("Wall", "Hedge")
HEDGE_GIVE = 0.25


BARRIER_MIN = 2.0  # a trimmed stretch of hedge or wall shorter than this is dropped


def survey_barriers(surveys: list, buildings: list) -> list:
    """The trusted walls, hedges and kerbs, in world.json's shape ({id, kind, height, points}).
    Not moved: where a wall or hedge runs into a building (the survey drew it across a house the
    map has there), it stops at the building and goes on beyond it, as separate stretches. The
    ones the survey trusts too little are listed and left out."""
    for name, w in ((s["_name"], w) for s in surveys for w in s.get("walls", [])):
        if w.get("confidence") not in TRUSTED:
            print(f"survey: {w['kind'].lower()} {name}/{w['id']} left out: {w.get('confidence')} confidence")
    houses = [(solid(b["footprint"]), b["id"]) for b in buildings]

    def stretches(w: dict) -> list:
        line = LineString(w["points"])
        if w["kind"] not in SOLID_BARRIERS:
            return [list(line.coords)]
        hit = [(poly, bid) for poly, bid in houses if poly.buffer(BARRIER_THICKNESS[w["kind"]] / 2).intersects(line)]
        if not hit:
            return [list(line.coords)]
        rest = line.difference(unary_union([poly.buffer(BARRIER_THICKNESS[w["kind"]] / 2) for poly, _ in hit]))
        parts = [g for g in getattr(rest, "geoms", [rest]) if g.length >= BARRIER_MIN]
        print(
            f"survey: {w['kind'].lower()} {w['id']} stops at building {', '.join(str(b) for _, b in hit)}: "
            f"{len(parts)} stretches, {line.length - sum(g.length for g in parts):.1f} of {line.length:.1f} m left out"
        )
        return [list(g.coords) for g in parts]

    kept = [
        {
            "id": f"{name}/{w['id']}" + (f"-{k + 1}" if len(parts) > 1 else ""),
            "kind": w["kind"],
            "height": w["height"],
            "points": [[round(x, 2), round(y, 2)] for x, y in part],
        }
        for name, w in trusted(surveys, "walls")
        for parts in [stretches(w)]
        for k, part in enumerate(parts)
    ]
    print(f"survey: {len(kept)} stretches of wall, hedge and kerb built")
    return kept


def barrier_body(w: dict) -> Polygon:
    return LineString(w["points"]).buffer(BARRIER_THICKNESS[w["kind"]] / 2, cap_style="flat", join_style="mitre")


def clear_of_barriers(trees: list, barriers: list) -> list:
    """Generated trees whose trunk would stand inside a wall or hedge are not planted there."""
    bodies = [barrier_body(w) for w in barriers if w["kind"] in SOLID_BARRIERS]
    inside = [t for t in trees if any(b.intersects(Point(t["pos"]).buffer(t["trunk"])) for b in bodies)]
    if inside:
        print(f"survey: {len(inside)} trees not planted: inside a surveyed wall or hedge")
    return [t for t in trees if t not in inside]


def vehicle_rectangle(x: float, y: float, heading: float, kind: str) -> Polygon:
    length, width = VEHICLE_SIZE[kind]
    ax, ay = math.cos(heading) * length / 2, math.sin(heading) * length / 2
    cx, cy = -math.sin(heading) * width / 2, math.cos(heading) * width / 2
    return Polygon([(x + ax - cx, y + ay - cy), (x + ax + cx, y + ay + cy), (x - ax + cx, y - ay + cy), (x - ax - cx, y - ay - cy)])


def survey_vehicles(surveys: list, buildings: list, terrain: dict, trees: list, barriers: list) -> list:
    """Parked vehicles at the trusted parking spots. Nothing is moved: a vehicle whose body would
    overlap a building, a tree trunk, a wall or hedge or another vehicle, or stand over the sea, is
    left out and reported, so a bad spot shows up instead of being quietly fixed."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    houses = [(solid(b["footprint"]), b["id"]) for b in buildings]
    trunks = [(Point(t["pos"]).buffer(t["trunk"]), t["kind"], t["pos"]) for t in trees]
    # A car nosed in against a hedge pushes into its foliage (the NE lot's east row, in the
    # imagery): only a hedge's core, HEDGE_GIVE in from each face, keeps a vehicle out.
    fences = [
        (barrier_body(w).buffer(-HEDGE_GIVE if w["kind"] == "Hedge" else 0.0), w["id"]) for w in barriers if w["kind"] in SOLID_BARRIERS
    ]

    def at(x, y) -> int:
        c, r = int((x - ox) / cell), int((y - oy) / cell)
        return grid[r][c] if 0 <= r < rows and 0 <= c < cols else SEA

    def clashes(body, spot, placed) -> list:
        probes = list(body.exterior.coords)[:4] + [(spot["x"], spot["y"])]
        return (
            [f"building {bid}" for poly, bid in houses if poly.intersects(body)]
            + [f"{kind} trunk at {pos}" for trunk, kind, pos in trunks if trunk.intersects(body)]
            + [f"barrier {bid}" for fence, bid in fences if fence.intersects(body)]
            + [f"vehicle {v['id']}" for v, other in placed if other.intersects(body)]
            + (["the sea"] if any(at(*q) == SEA for q in probes) else [])
        )

    # A fold over the spots: each one is checked against the vehicles placed before it.
    placed, dropped = [], []
    for name, spot in trusted(surveys, "parking"):
        kind = VEHICLE_KINDS[spot["kind"]]
        body = vehicle_rectangle(spot["x"], spot["y"], spot["heading"], kind)
        vehicle = {"id": f"{name}/{spot['id']}", "kind": kind, "pos": [spot["x"], spot["y"]], "heading": round(spot["heading"], 4)}
        reasons = clashes(body, spot, placed)
        if reasons:
            dropped.append((vehicle["id"], reasons))
        else:
            placed.append((vehicle, body))
    for vid, reasons in dropped:
        print(f"survey: vehicle {vid} left out: overlaps {', '.join(reasons)}")
    print(f"survey: {len(placed)} vehicles placed, {len(dropped)} left out")
    return [v for v, _ in placed]


# --- surveyed buildings ------------------------------------------------------------------------
#
# Where aerial imagery shows OSM or the ML footprints wrong, a survey says so (`buildings` in a
# survey file, docs/spawn-area.md): imagery overrides both sources. Each item is one operation:
#   add      a building neither source has: `footprint` (local metres) and `storeys`
#   remove   the building at `at` (a point inside it) or with `id`: it does not exist
#   replace  the building at `at` / with `id` gets `footprint` (and `storeys`, if given)
#   storeys  the building at `at` / with `id` is this many storeys high (read from its shadow)
# Points rather than ids pick ML footprints and the houses cut out of blocks, whose ids follow
# from the cutting and so can change. An item that finds nothing to change is reported.
SURVEY_BUILDING_ID_BASE = 7_000_000_000_000  # below the surveyed paths' base, clear of OSM way ids


def survey_buildings(surveys: list) -> list:
    """(survey name, item) of every trusted building operation, in file order."""
    return trusted(surveys, "buildings")


def surveyed_height(storeys: int) -> float:
    return round(storeys * LEVEL_HEIGHT + PARAPET, 2)


def survey_added(ops: list) -> list:
    """The buildings surveys add, whole (never cut into units: the survey drew one house)."""
    added = [
        {
            "id": SURVEY_BUILDING_ID_BASE + int(hashlib.sha256(f"{name}/{op['ref']}".encode()).hexdigest()[:9], 16),
            "kind": "House",
            "height": surveyed_height(op["storeys"]),
            "footprint": ccw([tuple(q) for q in op["footprint"]]),
            "_fixed": True,
        }
        for name, op in ops
        if op["op"] == "add"
    ]
    if added:
        print(f"survey: {len(added)} buildings added")
    return added


def survey_edited(ops: list, buildings: list) -> list:
    """The buildings after the surveys' remove, replace and storeys operations (on the final,
    cut-up list, so a point picks exactly the house the imagery shows)."""
    edits = [(name, op) for name, op in ops if op["op"] in ("remove", "replace", "storeys")]

    def target(op: dict):
        if "id" in op:
            return lambda b: b["id"] == int(op["id"])
        pt = Point(op["at"])
        return lambda b: solid(b["footprint"]).contains(pt)

    def apply(buildings: list, edit) -> list:
        name, op = edit
        hit = [b for b in buildings if target(op)(b)]
        if not hit:
            print(f"survey: building {name}/{op['ref']} ({op['op']}) finds no building")
            return buildings
        print(f"survey: {op['op']} building {', '.join(str(b['id']) for b in hit)} ({name}/{op['ref']})")
        if op["op"] == "remove":
            return [b for b in buildings if b not in hit]
        changed = {
            "replace": lambda b: {**b, "footprint": ccw([tuple(q) for q in op["footprint"]])}
            | ({"height": surveyed_height(op["storeys"])} if "storeys" in op else {}),
            "storeys": lambda b: {**b, "height": surveyed_height(op["storeys"])} | ({"roof_edge": op["roof_edge"]} if "roof_edge" in op else {}),
        }[op["op"]]
        return [changed(b) if b in hit else b for b in buildings]

    # A fold over the edits, in file order.
    result = buildings
    for edit in edits:
        result = apply(result, edit)
    return result


# --- barriers never stand on a street ------------------------------------------------------
#
# A surveyed wall or hedge is drawn by eye on blurry imagery; a generated yard wall follows the
# edge of a block. Neither may stand on a road, street, lane or steps: each is clipped where its
# body would reach the path's surface (kerbs: where they would lie on it), and the stretches that
# remain are kept if long enough. Everything cut is reported.
STREET_CLEARANCE = 0.1  # metres between the face of a wall or hedge and the edge of a path


def street_body(p: dict):
    # Round ends: where a lane stops, its surface still reaches half its width past the last point.
    return LineString(p["points"]).buffer(p["width"] / 2)


def off_the_streets(barriers: list, paths: list) -> list:
    surfaces = [(street_body(p), p) for p in paths]

    def clipped(w: dict) -> list:
        line = LineString(w["points"])
        reach = BARRIER_THICKNESS[w["kind"]] / 2 + (STREET_CLEARANCE if w["kind"] in SOLID_BARRIERS else 0.0)
        near = [g.buffer(reach) for g, _ in surfaces if g.distance(line) < reach]
        if not near:
            return [w]
        rest = line.difference(unary_union(near))
        parts = [g for g in getattr(rest, "geoms", [rest]) if g.geom_type == "LineString" and g.length >= BARRIER_MIN]
        cut = line.length - sum(g.length for g in parts)
        if cut > 0.01:
            print(f"barrier {w['id']}: {cut:.1f} of {line.length:.1f} m on a street cut away, {len(parts)} stretches left")
        return [
            {**w, "id": w["id"] + (f"-s{k + 1}" if len(parts) > 1 else ""), "points": [[round(x, 2), round(y, 2)] for x, y in g.coords]}
            for k, g in enumerate(parts)
        ]

    return [part for w in barriers for part in clipped(w)]


# --- yards, patios and gardens ---------------------------------------------------------------
#
# Between the houses of a block the town is not open paving: aerial imagery shows walled private
# yards, paved patios and gardens with shrubs and small trees, behind low whitewashed walls with a
# gate onto the lane. OSM maps none of it, so:
#   * the blocks are the faces the street network encloses (roads, streets, lanes, steps);
#   * a yard is open ground in a block within YARD_REACH of a house, that is town ground now and
#     is not public: not within YARD_STREET_CLEAR of a street (YARD_ROAD_CLEAR of a main road,
#     whose forecourts and pavements stay open), not a tagged square, park, car park or lot, not by
#     the water;
#   * inside a survey's yard area (`yards` in a survey file) the imagery decides what each yard is
#     (Courtyard, Garden, Dirt, or Open: not a private yard at all); elsewhere a stable hash makes
#     about YARD_GARDEN_SHARE of the larger ones gardens and the rest courtyards;
#   * a low wall runs along each yard's edge where it faces a street, lane or steps (never along a
#     main road, a house or a neighbouring yard), with a gate gap in every stretch longer than
#     GATE_FROM and then every GATE_EVERY metres; it stops short of houses, parked cars and people.
YARD_REACH = 10.0
YARD_STREET_CLEAR = 0.6
YARD_ROAD_CLEAR = 3.0
YARD_SEA_CLEAR = 12.0
YARD_MIN_AREA = 10.0
YARD_MIN_WIDTH = 1.6
# A piece narrower than this overall (the short side of its smallest enclosing rectangle) is the
# margin between a facade and the street, or a side passage: houses here front straight onto the
# street (the start house, the Trata building), so it is left as town ground with no wall.
YARD_MIN_DEPTH = 3.0
YARD_BLOCK_MAX = 30_000.0  # m²: a bigger face of the street network is open country, not a block
YARD_GARDEN_SHARE = 0.45
YARD_GARDEN_MIN = 25.0  # m²: smaller yards are paved
YARD_COVER = {"Courtyard": COURTYARD, "Garden": GARDEN, "Dirt": DIRT}
YARD_WALL_HEIGHT = (1.3, 1.8)
YARD_WALL_CLEAR = 1.5  # from people, the spawn and shop doors
GATE = 1.2
GATE_FROM = 5.0
GATE_EVERY = 12.0
GARDEN_TREE_CHANCE = 0.03  # per 2 m garden cell: a small olive


def street_reach(p: dict, extra: float = 0.0) -> float:
    """How far from a path's centre line public space reaches: its surface, its pavement, then a
    clearance (wider by a main road)."""
    pavement = SIDEWALK_WIDTH if p.get("sidewalk", "None") != "None" or p.get("promenade", "None") != "None" else 0.0
    clear = YARD_ROAD_CLEAR if p["kind"] == "Road" else YARD_STREET_CLEAR
    return p["width"] / 2 + pavement + clear + extra


def yard_survey(surveys: list):
    """The surveyed yard area (a union of polygons) and its labelled points: (point, kind, ref)."""
    items = [(name, y) for name, y in ((s["_name"], s.get("yards")) for s in surveys) if y]
    area = unary_union([Polygon(a) for _, y in items for a in y.get("areas", [])])
    labels = [
        (Point(k["at"]), k["kind"], f"{name}/{k['id']}")
        for name, y in items
        for k in y.get("kinds", [])
        if k.get("confidence") in TRUSTED
    ]
    return area, labels


def yards(paths: list, buildings: list, areas: list, terrain: dict, rect, surveys: list) -> list:
    """The private yards: [{id, kind, polygon (shapely), source}], kind as in YARD_COVER."""
    grid, cell = terrain["_grid"], terrain["cell"]
    network = [p for p in paths if p["kind"] in ("Road", "Street", "Alley", "Steps")]
    faces = [f for f in polygonize(unary_union([LineString(p["points"]) for p in network])) if f.area <= YARD_BLOCK_MAX]
    houses = unary_union([solid(b["footprint"]) for b in buildings])
    water = unary_union(
        [
            box(i * cell + rect[0], j * cell + rect[1], (i + n) * cell + rect[0], (j + 1) * cell + rect[1])
            for j, row in enumerate(terrain["runs"])
            for i, n, v in runs_of(row)
            if v in (SEA, PIER)
        ]
    )
    public = unary_union(
        [LineString(p["points"]).buffer(street_reach(p)) for p in paths]
        + [Polygon(poly).buffer(0) for _, poly in areas]
        + [water.buffer(YARD_SEA_CLEAR)]
    )
    survey_area, labels = yard_survey(surveys)

    def town_ground(g) -> bool:
        # Mostly town ground now (not scrub, grass, a lot or the beach).
        cells = area_cells(g, rect, cell) if g.area >= cell * cell else []
        paved = [grid[j][i] == PAVED for i, j in cells if 0 <= j < len(grid) and 0 <= i < len(grid[0])]
        return bool(paved) and sum(paved) >= 0.6 * len(paved)

    centres = [solid(b["footprint"]).representative_point() for b in buildings]

    def plots(f) -> list:
        # The block's open ground, shared out to its houses: each house gets the part nearest it.
        free = f.intersection(houses.buffer(YARD_REACH)).difference(public).difference(houses)
        mine = [c for c in centres if f.buffer(YARD_REACH).contains(c)]
        cells = list(voronoi_diagram(MultiPoint(mine), envelope=f.buffer(YARD_REACH)).geoms) if len(mine) >= 2 else [f]
        return [
            g
            for c in cells
            for g in parts(
                free.intersection(c).buffer(-YARD_MIN_WIDTH / 2).buffer(YARD_MIN_WIDTH / 2, join_style="mitre"),
                YARD_MIN_AREA,
            )
        ]

    def depth(g) -> float:
        ring = list(g.minimum_rotated_rectangle.exterior.coords)
        return min(Point(a).distance(Point(b)) for a, b in zip(ring[:2], ring[1:3]))

    pieces = [g for f in faces for g in plots(f) if depth(g) >= YARD_MIN_DEPTH]
    pieces = sorted((g for g in pieces if town_ground(g)), key=lambda g: (round(g.centroid.x, 1), round(g.centroid.y, 1)))

    def kind_of(g) -> tuple:
        mine = [(kind, ref) for pt, kind, ref in labels if g.contains(pt)]
        if mine:
            return mine[0]
        if not survey_area.is_empty and survey_area.contains(g.representative_point()):
            return "Courtyard", "survey area, unlabelled"
        key = f"yard:{g.centroid.x:.0f}:{g.centroid.y:.0f}"
        garden = g.area >= YARD_GARDEN_MIN and stable_unit(key) < YARD_GARDEN_SHARE
        return ("Garden" if garden else "Courtyard"), "generic"

    out = [
        {"id": f"yards/{k}", "kind": kind, "polygon": g, "source": ref}
        for k, g in enumerate(pieces)
        for kind, ref in [kind_of(g)]
        if kind != "Open"
    ]
    counts = {kd: sum(1 for y in out if y["kind"] == kd) for kd in YARD_COVER}
    surveyed = sum(1 for y in out if y["source"] not in ("generic", "survey area, unlabelled"))
    print(f"yards: {len(out)} ({counts}), {surveyed} classified by a survey, {len(pieces) - len(out)} left open by a survey")
    return out


def area_cells(g, rect, res: float) -> list:
    """Cells of a res-metre raster whose centres lie in a polygon with holes (houses inside a yard)."""
    holes = {c for ring in g.interiors for c in polygon_cells(list(ring.coords)[:-1], rect, res)}
    return [c for c in polygon_cells(list(g.exterior.coords)[:-1], rect, res) if c not in holes]


def paint_yards(terrain: dict, rect, yard_list: list) -> dict:
    """Yard cells take their cover; only town ground is painted over."""
    grid = [row[:] for row in terrain["_grid"]]
    cell = terrain["cell"]
    for y in yard_list:
        for i, j in area_cells(y["polygon"], rect, cell):
            if 0 <= j < len(grid) and 0 <= i < len(grid[0]) and grid[j][i] == PAVED:
                grid[j][i] = YARD_COVER[y["kind"]]
    return {**terrain, "runs": [rle(row) for row in grid], "_grid": grid}


def with_gates(line, key: str) -> list:
    """A wall's stretch with gate gaps: one in the middle of a stretch longer than GATE_FROM, more
    every GATE_EVERY metres along a long one; pieces shorter than BARRIER_MIN are dropped."""
    n = 0 if line.length < GATE_FROM else max(1, round(line.length / GATE_EVERY))
    centres = [line.length * (k + 0.5) / n for k in range(n)]
    shift = (stable_unit(key) - 0.5) * 0.3 * (line.length / max(1, n))
    cuts = [0.0] + [c + shift + d for c in centres for d in (-GATE / 2, GATE / 2)] + [line.length]
    return [g for a, b in zip(cuts[::2], cuts[1::2]) if b - a >= BARRIER_MIN for g in [substring(line, a, b)]]


def yard_walls(yard_list: list, paths: list, buildings: list, bays: list, keep_clear: list) -> list:
    """Low whitewashed walls where the yards meet a street, lane or steps, with gates."""
    lanes = unary_union([LineString(p["points"]).buffer(street_reach(p, 0.35)) for p in paths if p["kind"] != "Road"])
    roads = unary_union([LineString(p["points"]).buffer(street_reach(p, 0.5)) for p in paths if p["kind"] == "Road"])
    blocked = unary_union(
        [solid(b["footprint"]).buffer(0.5) for b in buildings]
        + [bay.buffer(0.4) for bay in bays]
        + [Point(q).buffer(YARD_WALL_CLEAR) for q in keep_clear]
    )

    def stretches(y: dict) -> list:
        edge = y["polygon"].exterior.intersection(lanes).difference(roads).difference(blocked)
        lines = [g for g in getattr(edge, "geoms", [edge]) if g.geom_type in ("LineString", "MultiLineString")]
        segments = [c for g in lines for c in getattr(g, "geoms", [g]) if not c.is_empty and c.length > 0]
        merged = linemerge(MultiLineString(segments)) if segments else None
        return [g for g in getattr(merged, "geoms", [merged]) if g is not None and not g.is_empty and g.length >= BARRIER_MIN]

    walls = [
        {
            "id": f"{y['id']}-{k + 1}",
            "kind": "Wall",
            "height": round(YARD_WALL_HEIGHT[0] + (YARD_WALL_HEIGHT[1] - YARD_WALL_HEIGHT[0]) * stable_unit(y["id"]), 2),
            "points": [[round(x, 2), round(yy, 2)] for x, yy in part.simplify(0.15).coords],
        }
        for y in yard_list
        for k, part in enumerate(g for s in stretches(y) for g in with_gates(s, y["id"]))
    ]
    print(f"yards: {len(walls)} stretches of yard wall, {sum(LineString(w['points']).length for w in walls):.0f} m")
    return walls


def garden_trees(terrain: dict, yard_list: list, buildings: list, walls: list, keep_clear: list) -> list:
    """A few small olives in the generic gardens, clear of houses, walls and each other (inside a
    survey's yard area the trees are the canopies read from the imagery instead)."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    houses = unary_union([solid(b["footprint"]) for b in buildings])
    fences = unary_union([LineString(w["points"]) for w in walls]) if walls else Polygon()
    gardens = unary_union([y["polygon"] for y in yard_list if y["kind"] == "Garden" and y["source"] == "generic"])
    picks = [
        (ox + (c + stable_unit(f"g:{r}:{c}:x")) * cell, oy + (r + stable_unit(f"g:{r}:{c}:y")) * cell, f"garden:{r}:{c}")
        for r, row in enumerate(grid)
        for c, v in enumerate(row)
        if v == GARDEN and stable_unit(f"garden:{r}:{c}") < GARDEN_TREE_CHANCE
    ]

    def clear(x: float, y: float, planted: list) -> bool:
        p = Point(x, y)
        return (
            gardens.contains(p)
            and houses.distance(p) > 1.6
            and fences.distance(p) > 1.2
            and all(math.hypot(x - q[0], y - q[1]) > TREE_CLEARANCE for q in keep_clear)
            and all(math.hypot(x - t["pos"][0], y - t["pos"][1]) > 3.0 for t in planted)
        )

    planted: list = []
    for x, y, key in picks:
        if clear(x, y, planted):
            size = 0.5 + stable_unit(key + ":size") * 0.3
            planted.append(
                {"kind": "Olive", "pos": [round(x, 2), round(y, 2)], "size": round(size, 3), "trunk": round(TRUNK_RADIUS["Olive"] * size, 3), "turn": round(stable_unit(key + ":turn") * math.tau, 3)}
            )
    print(f"yards: {len(planted)} small olives in the gardens")
    return planted


# --- main ---------------------------------------------------------------------------------


# --- garden ground right up to the walls ---------------------------------------------------------
#
# The ground mesh takes each vertex from the four cells round it and smooths a little, so a yard cell
# next to a house also takes the paved cells under the house: the lane flagstones crept into gardens
# along every wall. Cells under a house are never seen, so they take the cover of the yard beside them
# (YARD_UNDER_HOUSE cells deep): the paving then meets the yard only where a lane does.
YARD_UNDER_HOUSE = 2


def yards_under_houses(terrain: dict, rect, buildings: list) -> dict:
    grid = terrain["_grid"]
    rows, cols = len(grid), len(grid[0])
    under = {(i, j) for b in buildings for i, j in polygon_cells(b["footprint"], rect, terrain["cell"]) if 0 <= j < rows and 0 <= i < cols}
    covers = (COURTYARD, GARDEN, DIRT)

    def grow(g: list, _) -> list:
        def cover(i, j):
            if (i, j) not in under or g[j][i] != PAVED:
                return g[j][i]
            near = [g[b][a] for a, b in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)) if 0 <= a < cols and 0 <= b < rows and g[b][a] in covers]
            return near[0] if near else g[j][i]

        return [[cover(i, j) for i in range(cols)] for j in range(rows)]

    from functools import reduce

    out = reduce(grow, range(YARD_UNDER_HOUSE), grid)
    return {**terrain, "runs": [rle(row) for row in out], "_grid": out}


# --- harbours: mole decks and moored boats -------------------------------------------------------
#
# assets/source/harbours.json (docs/spawn-area.md): the surveyed mole decks OSM lacks, and rows of
# moored boats read off aerial imagery and photos. A mole is a deck `deck_width` wide on one side of
# its line, painted as pier over whatever the terrain had there and laid at QUAY_LEVEL.
HARBOURS = ASSETS / "source" / "harbours.json"
MOLE_ID_BASE = 6_000_000_000_000


# Surveyed shore (harbours.json, 2026-12-20). The terrain raster is 2 m, so on its own it draws a
# straight quay as a staircase, and where it was grown from the seafront road and the OSM coastline it
# missed the real quay by up to 11 m. The survey gives the quay edges as lines (`quays`: land on the
# left, water on the right, like the OSM coastline) and the piers and moles as outlines (`piers`), read
# off the imagery; they are authoritative: the raster is made to agree with them (`burn_shore`), and
# within SHORE_SNAP of a quay line the line itself decides land or water, in the rules
# (`World::ground_at`) and in the client's ground mesh, which ends exactly on it.
SHORE_SNAP = 3.0  # = core's SHORE_SNAP and the client's: the reach of a quay line over the raster
WATER_BURN = 14.0  # cells this far out on the water side of a quay line are water
LAND_BURN = 5.0  # and this far in on its land side are land
OSM_WALL_CLEAR = 12.0  # OSM-derived quay walls this close to a surveyed quay or pier give way to it
BEACH_CLEAR = 4.0  # no quay wall along a beach


def survey_piers(harbours: dict) -> tuple:
    """(pier records, OSM ids they replace) for every trusted surveyed pier or mole."""
    items = [p for p in harbours.get("piers", []) if p.get("confidence") in TRUSTED]
    piers = [
        {"id": MOLE_ID_BASE + k, "kind": "Pier", "shape": {"kind": "Area", "polygon": ccw([tuple(q) for q in p["polygon"]])}}
        for k, p in enumerate(items)
    ]
    return piers, {i for p in items for i in p.get("replaces", [])}


def survey_quays(harbours: dict) -> list:
    return [[tuple(q) for q in w["points"]] for w in harbours.get("quays", []) if w.get("confidence") in TRUSTED]


def survey_land(harbours: dict, key: str = "land") -> list:
    """The trusted `land` (or `water`) polygons of the harbour survey: ground the raster had wrong."""
    return [[tuple(q) for q in a["polygon"]] for a in harbours.get(key, []) if a.get("confidence") in TRUSTED]


def shore_side(p, walls: list, reach: float):
    """(distance, "water" | "land") of p from the nearest quay line within reach, or None (none
    within reach, or the nearest point is the open end of a line). Water lies right of each line.
    At a corner between two segments the side is read against the mean of their normals, so a
    point off a convex corner is water and one inside a concave corner land. Mirrors
    `world::shore_side` in core and `shoreSide` in the client."""
    best = None
    for line in walls:
        n = len(line)
        for k in range(n - 1):
            (ax, ay), (bx, by) = line[k], line[k + 1]
            dx, dy = bx - ax, by - ay
            ll = dx * dx + dy * dy
            if ll < 1e-9:
                continue
            t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / ll))
            cx, cy = ax + dx * t, ay + dy * t
            d = math.hypot(p[0] - cx, p[1] - cy)
            if d > reach or (best is not None and d >= best[0] - 1e-9):
                continue
            if 0.0 < t < 1.0:
                side = "water" if dx * (p[1] - ay) - dy * (p[0] - ax) < 0 else "land"
            else:
                v = k if t == 0.0 else k + 1
                if v == 0 or v == n - 1:
                    best = (d, None)
                    continue
                (px, py), (qx, qy), (rx, ry) = line[v - 1], line[v], line[v + 1]
                n1 = math.hypot(qx - px, qy - py) or 1.0
                n2 = math.hypot(rx - qx, ry - qy) or 1.0
                # right normals (dy, -dx) of both segments, summed
                nx, ny = (qy - py) / n1 + (ry - qy) / n2, -(qx - px) / n1 - (rx - qx) / n2
                side = "water" if (p[0] - qx) * nx + (p[1] - qy) * ny > 0 else "land"
            best = (d, side)
    return None if best is None or best[1] is None else best


def clip_osm_walls(osm: list, surveyed: list, piers: list, terrain: dict) -> list:
    """The OSM-derived quay walls that the survey does not replace: points within OSM_WALL_CLEAR of a
    surveyed quay or pier, or within BEACH_CLEAR of beach sand, are dropped and the rest split into runs."""
    near = unary_union([LineString(w) for w in surveyed] + [Polygon(p["shape"]["polygon"]) for p in piers]).buffer(OSM_WALL_CLEAR)
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    reach = int(math.ceil(BEACH_CLEAR / cell))

    def beach(x, y) -> bool:
        c, r = int((x - ox) / cell), int((y - oy) / cell)
        return any(0 <= rr < rows and 0 <= cc < cols and grid[rr][cc] == SAND for rr in range(r - reach, r + reach + 1) for cc in range(c - reach, c + reach + 1))

    runs = []
    for w in osm:
        current = []
        for pt in w:
            if near.contains(Point(pt)) or beach(*pt):
                if len(current) >= 3:
                    runs.append(current)
                current = []
            else:
                current.append(pt)
        if len(current) >= 3:
            runs.append(current)
    return runs


def burn_shore(terrain: dict, rect, walls: list, piers: list, land: list, water: list, buildings: list) -> dict:
    """Make the raster agree with the quay lines: water side cells (centres) within WATER_BURN of
    their nearest line become sea, land side ones within LAND_BURN that were sea become paved; surveyed
    land is paved and surveyed water is sea; then every pier outline is filled with pier again (a
    pier stands in the water)."""
    grid = [row[:] for row in terrain["_grid"]]
    rows, cols = len(grid), len(grid[0])
    housed = [[False] * cols for _ in range(rows)]
    for b in buildings:
        fill_polygon(housed, b["footprint"], rect, True, cols, rows)
    for poly in land:
        fill_polygon(grid, poly, rect, PAVED, cols, rows)
    candidates: dict = {}
    for w in walls:
        x0, y0 = min(x for x, _ in w) - WATER_BURN, min(y for _, y in w) - WATER_BURN
        x1, y1 = max(x for x, _ in w) + WATER_BURN, max(y for _, y in w) + WATER_BURN
        for r in range(max(0, int((y0 - rect[1]) / CELL)), min(rows, int((y1 - rect[1]) / CELL) + 1)):
            for c in range(max(0, int((x0 - rect[0]) / CELL)), min(cols, int((x1 - rect[0]) / CELL) + 1)):
                candidates[(r, c)] = True
    to_sea = to_land = 0
    for r, c in candidates:
        if housed[r][c]:
            continue
        side = shore_side((rect[0] + (c + 0.5) * CELL, rect[1] + (r + 0.5) * CELL), walls, WATER_BURN)
        if side is None:
            continue
        d, kind = side
        if kind == "water" and grid[r][c] != SEA:
            grid[r][c] = SEA
            to_sea += 1
        elif kind == "land" and d <= LAND_BURN and grid[r][c] == SEA:
            grid[r][c] = PAVED
            to_land += 1
    for poly in water:
        fill_polygon(grid, poly, rect, SEA, cols, rows)
    for p in piers:
        fill_polygon(grid, p["shape"]["polygon"], rect, PIER, cols, rows)
    print(f"shore: {to_sea} cells made water and {to_land} made land along {len(walls)} quay lines")
    return {**terrain, "runs": [rle(row) for row in grid], "_grid": grid}


def ground_at(terrain: dict, walls: list, piers: list, p) -> int:
    """The ground at p as the rules see it (`World::ground_at`): pier inside a pier outline; else
    within SHORE_SNAP of a quay line, its side; else the raster (a pier cell outside every outline is
    what its nearest other neighbour is)."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    c, r = math.floor((p[0] - ox) / cell), math.floor((p[1] - oy) / cell)
    v = grid[r][c] if 0 <= r < rows and 0 <= c < cols else SEA
    if any(point_in_polygon(p, q["shape"]["polygon"]) for q in piers):
        return PIER
    side = shore_side(p, walls, SHORE_SNAP)
    if side is not None:
        if side[1] == "water":
            return SEA
        if v in (SEA, PIER):
            return PAVED
        return v
    if v == PIER:
        others = [
            (max(abs(p[0] - (ox + (cc + 0.5) * cell)), abs(p[1] - (oy + (rr + 0.5) * cell))), grid[rr][cc])
            for rr in (r - 1, r, r + 1)
            for cc in (c - 1, c, c + 1)
            if 0 <= rr < rows and 0 <= cc < cols and grid[rr][cc] != PIER
        ]
        return min(others)[1] if others else SEA
    return v


# Hull outlines: must match BoatKind::hull and Boat::new in crates/core/src/world.rs (and HULL in
# blender_boats.py). length, beam, stern share of the half beam.
BOAT_HULL = {
    "Varka": (5.5, 2.0, 0.55),
    "Caique": (9.0, 3.0, 0.3),
    "Rib": (6.0, 2.4, 0.9),
    "Yacht": (13.0, 4.0, 0.85),
    "Cruiser": (11.0, 3.6, 0.9),
}
BOAT_CLEAR = 0.1  # from quays, piers and land
BOAT_GAP = 0.2  # between hulls
BOAT_SLIDE = 8.0  # metres a boat may be moved out along its heading to clear the quay
BOAT_JITTER = 0.06  # radians of heading jitter


def hull_outline(pos, heading: float, kind: str, length: float) -> Polygon:
    hull_len, beam, stern = BOAT_HULL[kind]
    half = beam * (length / hull_len) / 2
    ax, ay = math.cos(heading), math.sin(heading)
    lx, ly = -ay, ax

    def at(x, y):
        return (pos[0] + ax * x * length + lx * y * half, pos[1] + ay * x * length + ly * y * half)

    return Polygon([at(0.5, 0), at(0.28, 0.82), at(-0.08, 1), at(-0.5, stern), at(-0.5, -stern), at(-0.08, -1), at(0.28, -0.82)])


def moor_boats(harbours: dict, terrain: dict, rect, walls: list, piers: list, buildings: list, vehicles: list, trees: list, barriers: list) -> list:
    """Every trusted row and single boat, as Boat records for the core. A fold: each boat is placed
    clear of land, piers and the boats before it, moved out along its heading (and a little sideways)
    up to BOAT_SLIDE metres if it must be; one that still does not fit is left out and reported.

    Afloat means: every point along its outline (grown by BOAT_CLEAR) and its middle is water as the
    rules see it (`ground_at`: the surveyed quay lines and pier outlines, then the raster), so a boat
    lies right against a quay, as moored boats do, and the core's test of the same points holds."""
    grid, cell = terrain["_grid"], terrain["cell"]
    rows, cols = len(grid), len(grid[0])
    near_walls = lambda body: [w for w in walls if LineString(w).distance(body) < SHORE_SNAP + 1.0]
    near_piers = lambda body: [p for p in piers if Polygon(p["shape"]["polygon"]).distance(body) < 1.0]

    def wet(body) -> bool:
        ring = body.exterior
        samples = [ring.interpolate(k * 0.25) for k in range(int(ring.length / 0.25) + 1)] + [body.centroid]
        ws, ps = near_walls(body), near_piers(body)
        if any(Polygon(p["shape"]["polygon"]).intersects(body) for p in ps):
            return False
        if not all(ground_at(terrain, ws, ps, (q.x, q.y)) == SEA for q in samples):
            return False
        # and no land cell lies wholly inside it (beyond the quay lines' reach)
        x0, y0, x1, y1 = body.bounds
        return all(
            not (0 <= j < rows and 0 <= i < cols) or grid[j][i] == SEA or not body.contains(Point(rect[0] + (i + 0.5) * cell, rect[1] + (j + 0.5) * cell))
            or shore_side((rect[0] + (i + 0.5) * cell, rect[1] + (j + 0.5) * cell), ws, SHORE_SNAP) is not None
            for j in range(int((y0 - rect[1]) // cell), int((y1 - rect[1]) // cell) + 1)
            for i in range(int((x0 - rect[0]) // cell), int((x1 - rect[0]) // cell) + 1)
        )

    def dry(body) -> bool:
        x0, y0, x1, y1 = body.bounds
        i0, i1 = int((x0 - rect[0]) // cell), int((x1 - rect[0]) // cell)
        j0, j1 = int((y0 - rect[1]) // cell), int((y1 - rect[1]) // cell)
        return all(0 <= j < rows and 0 <= i < cols and grid[j][i] not in (SEA, PIER) for j in range(j0, j1 + 1) for i in range(i0, i1 + 1))

    obstacles = (
        [solid(b["footprint"]) for b in buildings]
        + [vehicle_rectangle(v["pos"][0], v["pos"][1], v["heading"], v["kind"]) for v in vehicles]
        + [Point(t["pos"]).buffer(max(t["trunk"], 0.3)) for t in trees]
        + [barrier_body(w) for w in barriers if w["kind"] in SOLID_BARRIERS]
    )

    def pick(weights: dict, key: str) -> str:
        total = sum(weights.values())
        r = stable_unit(key) * total
        acc = 0.0
        for kind, w in sorted(weights.items()):
            acc += w
            if r < acc:
                return kind
        return sorted(weights)[-1]

    def wanted() -> list:
        """(id, kind, berth, stern-or-centre anchor, heading, length, from_stern) for each boat asked for."""
        out = []
        for row in harbours.get("rows", []):
            if row.get("confidence") not in TRUSTED:
                continue
            (fx, fy), (tx, ty) = row["from"], row["to"]
            n = row["count"]
            span = math.hypot(tx - fx, ty - fy)
            along = math.atan2(ty - fy, tx - fx)
            pitch = span / max(1, n)
            for k in range(n):
                key = f"{row['id']}/{k}"
                kind = pick(row["kinds"], key + ":kind")
                hull_len, beam, _ = BOAT_HULL[kind]
                lo, hi = row["length"]
                length = lo + (hi - lo) * stable_unit(key + ":len")
                alongside = row["heading"] == "along" and k % 2 == 0 or row["heading"] == "along" and n == 1
                heading = along if row["heading"] == "along" else float(row["heading"])
                if row["heading"] == "along" and not alongside:
                    heading = along - math.pi / 2
                if not alongside:
                    # side by side: a boat's beam must fit its share of the row
                    length = max(0.7 * hull_len, min(length, (pitch - BOAT_GAP - 0.1) / beam * hull_len))
                heading += (stable_unit(key + ":turn") - 0.5) * 2 * BOAT_JITTER
                t = (k + 0.5) / n
                anchor = (fx + (tx - fx) * t, fy + (ty - fy) * t)
                out.append((key, kind, "Afloat", anchor, heading, round(length, 2), not alongside))
        for b in harbours.get("boats", []):
            if b.get("confidence") not in TRUSTED:
                continue
            out.append((b["id"], b["kind"], b.get("berth", "Afloat"), tuple(b["pos"]), float(b["heading"]), float(b["length"]), False))
        return out

    placed, dropped, moved = [], [], []
    for key, kind, berth, anchor, heading, length, from_stern in wanted():
        dx, dy = math.cos(heading), math.sin(heading)
        start = (anchor[0] + dx * length / 2, anchor[1] + dy * length / 2) if from_stern else anchor
        tries = [(s, side) for s in [k * 0.5 for k in range(int(BOAT_SLIDE / 0.5) + 1)] for side in (0.0, 0.4, -0.4)]
        if berth == "Ashore":
            tries = [(0.0, 0.0)]
        elif not from_stern:
            # a single boat or one alongside: moved either way along its heading and sideways
            tries = sorted(
                ((s, side) for s in [k * 0.5 for k in range(-16, 17)] for side in [k * 0.5 for k in range(-6, 7)]),
                key=lambda e: (abs(e[0]) + abs(e[1]), e),
            )

        def fits(pos) -> bool:
            body = hull_outline(pos, heading, kind, length)
            if berth == "Ashore":
                return dry(body) and not any(o.intersects(body) for o in obstacles) and not any(p.intersects(body) for _, p in placed)
            return wet(body.buffer(BOAT_CLEAR)) and not any(p.intersects(body.buffer(BOAT_GAP)) for _, p in placed)

        spot = next(
            ((s, side, pos) for s, side in tries for pos in [(start[0] + dx * s - dy * side, start[1] + dy * s + dx * side)] if fits(pos)),
            None,
        )
        if spot is None:
            dropped.append(key)
            continue
        s, side, pos = spot
        if s or side:
            moved.append((key, math.hypot(s, side)))
        boat = {
            "id": key,
            "kind": kind,
            "berth": berth,
            "pos": [round(pos[0], 2), round(pos[1], 2)],
            "heading": round(heading, 4),
            "length": length,
        }
        placed.append((boat, hull_outline(pos, heading, kind, length)))
    if dropped:
        print(f"harbours: {len(dropped)} boats left out (no clear water within {BOAT_SLIDE} m): {', '.join(dropped)}")
    far = [f"{k} {s:.1f} m" for k, s in moved if s > 3.0]
    print(f"harbours: {len(placed)} boats moored, {len(moved)} moved out to clear the quay ({len(far)} by more than 3 m: {', '.join(far)})")
    return [b for b, _ in placed]


# --- seafront shops ------------------------------------------------------------------------------
#
# assets/source/seafront-businesses.json: the businesses along the seafront (names from OSM, ODbL, and
# Overture Maps, CDLA Permissive 2.0). Each becomes a shopfront on the wall of its building nearest
# the surveyed facade point: a glazed front, a sign board with its name, an awning; tavernas and cafés
# get a terrace out to the road where there is room. At most SHOPS_PER_BUILDING per building.
BUSINESSES = ASSETS / "source" / "seafront-businesses.json"
SHOPS_PER_BUILDING = 3
SHOP_TERRACE_KINDS = ("Taverna", "Cafe", "Bar", "IceCream", "Bakery")
SHOP_TERRACE_MAX = 7.0
SHOP_TERRACE_MIN = 1.6
# Shutters, doors and awnings of the Cyclades: island blue, green, ochre, oxblood, turquoise, aubergine.
CYCLADIC = ("#1f5fa8", "#2f7a4f", "#c8902f", "#9a3a2f", "#2b8f8f", "#6a3a5a", "#2a4f8f")
# Known looks (owner's photos, research2): name fragment -> (colour, awning).
SHOP_LOOKS = {"trata": ("#1f5fa8", "Stripes"), "τράτα": ("#1f5fa8", "Stripes"), "aeoli": ("#d8c9a0", "Cream"), "αίολοι": ("#d8c9a0", "Cream")}
SHOP_ID_BASE = 0


def seafront_shops(data: dict, buildings: list, paths: list, terrain: dict, rect, elev: dict) -> list:
    grid, cell = terrain["_grid"], terrain["cell"]
    rows, cols = len(grid), len(grid[0])
    by_id = {b["id"]: b for b in buildings}
    roads = unary_union([LineString(p["points"]).buffer(p["width"] / 2) for p in paths if p["kind"] in ("Road", "Street")])
    houses = unary_union([solid(b["footprint"]) for b in buildings])

    def at(x, y) -> int:
        c, r = int((x - rect[0]) / cell), int((y - rect[1]) / cell)
        return grid[r][c] if 0 <= r < rows and 0 <= c < cols else SEA

    def building_of(entry: dict):
        want = entry.get("building")
        facade = Point(entry["facade"])
        cands = [b for b in buildings if want is not None and (b["id"] == want or str(b["id"]).startswith(str(want)) and len(str(b["id"])) == len(str(want)) + 2)]
        cands = cands or buildings
        best = min(cands, key=lambda b: solid(b["footprint"]).exterior.distance(facade))
        return best if solid(best["footprint"]).exterior.distance(facade) < 12.0 else None

    def wall(b: dict, p) -> tuple:
        poly = b["footprint"]
        return min(
            ((a, c) for a, c in zip(poly, poly[1:] + poly[:1]) if math.dist(a, c) >= 2.5),
            key=lambda e: point_segment_distance(p, e[0], e[1]),
        )

    entries = [e for e in data["businesses"] if e.get("confidence") in TRUSTED]
    groups: dict = {}
    for e in entries:
        b = building_of(e)
        if b is None:
            print(f"shops: no building near {e.get('name') or e['kind']} at {e['facade']}; left out")
            continue
        groups.setdefault(b["id"], []).append(e)

    shops = []
    for bid, group in sorted(groups.items()):
        b = by_id[bid]
        chosen = sorted(group, key=lambda e: (e["name"] is None, e["kind"] not in SHOP_TERRACE_KINDS))[:SHOPS_PER_BUILDING]
        # shops on one wall share it out
        walls: dict = {}
        for e in chosen:
            walls.setdefault(wall(b, e["facade"]), []).append(e)
        for (a, c), on_wall in walls.items():
            (ax, ay), (cx, cy) = a, c
            n = math.dist(a, c)
            ux, uy = (cx - ax) / n, (cy - ay) / n
            facing = math.atan2(-ux, uy)  # CCW footprint: outward is to the right
            ox, oy = math.cos(facing), math.sin(facing)
            share = n / len(on_wall)
            width = round(max(1.8, min(share - 0.6, 5.0)), 2)
            ts = sorted(((ux * (e["facade"][0] - ax) + uy * (e["facade"][1] - ay)), k) for k, e in enumerate(on_wall))
            for slot, (_, k) in enumerate(ts):
                e = on_wall[k]
                t = share * (slot + 0.5)
                px, py = ax + ux * t, ay + uy * t
                key = f"shop:{bid}:{e.get('name') or e['kind']}"

                def free(d: float) -> bool:
                    q = (px + ox * d, py + oy * d)
                    side = [(q[0] + ux * s * width / 2, q[1] + uy * s * width / 2) for s in (-1, 0, 1)]
                    return all(at(*r) not in (SEA, PIER) and not roads.contains(Point(r)) and not houses.contains(Point(r)) for r in side)

                depth = 0.0
                if e["kind"] in SHOP_TERRACE_KINDS:
                    steps = [k2 * 0.5 for k2 in range(1, int(SHOP_TERRACE_MAX / 0.5) + 1)]
                    clear = [d for d in steps if all(free(x) for x in steps if x <= d)]
                    depth = clear[-1] - 0.3 if clear else 0.0
                    depth = depth if depth >= SHOP_TERRACE_MIN else 0.0
                name = e.get("name")
                look = next((v for frag, v in SHOP_LOOKS.items() if name and frag in name.lower()), None)
                colour = look[0] if look else CYCLADIC[int(stable_unit(key) * len(CYCLADIC))]
                awning = look[1] if look else ("Plain" if stable_unit(key + ":awning") < 0.75 else "None")
                shops.append(
                    {
                        "id": f"shops/{len(shops)}",
                        "kind": e["kind"],
                        "name": name,
                        "source": e["name_source"] if name else None,
                        "pos": [round(px, 2), round(py, 2)],
                        "z": round(height_at(elev, (px + ox, py + oy)), 2),
                        "facing": round(facing, 4),
                        "width": width,
                        "height": round(b["top"] - b["base"], 2),
                        "terrace": round(depth, 2),
                        "colour": colour,
                        "awning": "None" if e["kind"] in ("Hotel", "Bank", "PostOffice", "Pharmacy") else awning,
                        "_building": bid,
                    }
                )
    counts = {k: sum(1 for s in shops if s["kind"] == k) for k in sorted({s["kind"] for s in shops})}
    print(f"shops: {len(shops)} shopfronts ({counts}), {sum(1 for s in shops if s['terrace'])} with a terrace, {sum(1 for s in shops if s['name'])} named")
    return shops


SHOP_CLEAR = 3.6  # metres above the street a shopfront's sign and awning reach: no generic window or door below it
SHOP_SPAN_MARGIN = 0.4  # nor within this of either end of the front


def with_shop_spans(buildings: list, shops: list) -> list:
    """Buildings with a shopfront list where it is (`shopfronts`: the front's ends on its wall, and
    how high above the street its sign and awning reach), so the client keeps its generic shutters,
    doors and balconies off the sign and the awning on every such building."""
    spans: dict = {}
    for s in shops:
        ux, uy = -math.sin(s["facing"]), math.cos(s["facing"])  # along the wall
        half = s["width"] / 2 + SHOP_SPAN_MARGIN
        (px, py) = s["pos"]
        spans.setdefault(s["_building"], []).append(
            {"a": [round(px - ux * half, 2), round(py - uy * half, 2)], "b": [round(px + ux * half, 2), round(py + uy * half, 2)], "clear": SHOP_CLEAR}
        )
    return [b | {"shopfronts": spans[b["id"]]} if b["id"] in spans else b for b in buildings]


def shop_terraces(data: dict, buildings: list, paths: list, elev: dict) -> list:
    """Covered terraces: a polygon given outright, or the largest open piece of an area box."""
    houses = unary_union([solid(b["footprint"]) for b in buildings])
    streets = unary_union([LineString(p["points"]).buffer(p["width"] / 2 + 0.3) for p in paths])

    def shape(t: dict):
        if "polygon" in t:
            return Polygon(t["polygon"])
        free = Polygon(t["area"]).difference(houses.buffer(0.2)).difference(streets)
        pieces = parts(free, 6.0)
        return max(pieces, key=lambda g: g.area).buffer(-0.3).simplify(0.3) if pieces else None

    out = []
    for t in data.get("terraces", []):
        g = shape(t)
        if g is None or g.is_empty or g.geom_type != "Polygon":
            print(f"shops: terrace {t['id']} has no open ground; left out")
            continue
        ring = ccw([(round(x, 2), round(y, 2)) for x, y in list(g.exterior.coords)[:-1]])
        out.append(
            {
                "id": f"terraces/{t['id']}",
                "style": t["style"],
                "polygon": [list(p) for p in ring],
                "z": round(min(height_at(elev, p) for p in ring), 2),
                "height": t["height"],
            }
        )
    print(f"shops: {len(out)} covered terraces")
    return out


# --- the iconic Norfolk Island pine ----------------------------------------------------------
#
# A surveyed Araucaria is a landmark: drawn from base.json (every tile, near and far) and kept clear
# of other trees, generated ones further than surveyed ones (a palm must never grow through it).
ARAUCARIA_HEIGHT = 21.0  # the model's height at size 1 (blender_trees.py)
ARAUCARIA_CLEAR = {"generated": 5.0, "surveyed": 3.0}


def clear_round_landmarks(trees: list, surveyed_ids: set) -> list:
    pines = [t for t in trees if t["kind"] == "Araucaria"]

    def ok(t: dict) -> bool:
        reach = ARAUCARIA_CLEAR["surveyed" if id(t) in surveyed_ids else "generated"]
        return t["kind"] == "Araucaria" or all(math.dist(t["pos"], p["pos"]) > reach for p in pines)

    kept = [t for t in trees if ok(t)]
    if len(kept) < len(trees):
        print(f"landmarks: {len(trees) - len(kept)} trees taken out from under the Norfolk pine")
    return kept


def landmarks_of(trees: list) -> list:
    return [{"kind": t["kind"], "pos": t["pos"], "size": t["size"], "turn": t["turn"]} for t in trees if t["kind"] == "Araucaria"]


# --- the home: a hand-described house --------------------------------------------------------
#
# A survey `details` entry describes one building closely (docs/spawn-area.md), in a local frame
# (u along the street, v away from it): roof height, parapet, terrace finishes, rooftop rooms,
# openings, furniture. The converter gives the rules their parts (parapet walls, rooms) and passes
# the rest to Blender and the client as `detail` on the building.


def survey_details(surveys: list, buildings: list, elev: dict) -> list:
    details = {d["building"]: d for _, d in trusted(surveys, "details")}

    def detailed(b: dict) -> dict:
        d = details[b["id"]]
        fr = d["frame"]
        (ox, oy), (ux, uy), (vx, vy) = fr["origin"], fr["u"], fr["v"]

        def xy(u, v):
            return [round(ox + ux * u + vx * v, 2), round(oy + uy * u + vy * v, 2)]

        def face(f: str) -> float:
            sign = -1.0 if f[0] == "-" else 1.0
            ax, ay = (ux, uy) if f[-1] == "u" else (vx, vy)
            return round(math.atan2(sign * ay, sign * ax), 4)

        street = height_at(elev, xy(*d["street_door"]))
        roof = round(street + d["roof_above_street"], 2)
        par = d["parapet"]
        fp = b["footprint"]
        poly = Polygon(fp)

        def inward(a, c):
            (ax, ay), (cx, cy) = a, c
            n = math.hypot(cx - ax, cy - ay)
            nx, ny = -(cy - ay) / n * par["thickness"], (cx - ax) / n * par["thickness"]
            return [[round(ax, 2), round(ay, 2)], [round(cx, 2), round(cy, 2)], [round(cx + nx, 2), round(cy + ny, 2)], [round(ax + nx, 2), round(ay + ny, 2)]]

        parapet = [
            {"kind": "Parapet", "top": round(roof + par["height"], 2), "footprint": inward(a, c)}
            for a, c in zip(fp, fp[1:] + fp[:1])
            if math.dist(a, c) > 0.3
        ]
        rooms = [
            {"kind": "Rooftop", "top": round(roof + r["height"], 2), "footprint": [xy(r["rect"][0], r["rect"][1]), xy(r["rect"][2], r["rect"][1]), xy(r["rect"][2], r["rect"][3]), xy(r["rect"][0], r["rect"][3])]}
            for r in d["rooftop"]
        ]
        room_top = {r["kind"]: roof + r["height"] for r in d["rooftop"]}

        def item_z(it: dict) -> float:
            on = it.get("on")
            return round(room_top.get(on, roof + par["height"] if on == "Parapet" else roof) + (it.get("z", 0.0) if on is None else 0.0), 2)

        chimneys = [
            {"kind": "Rooftop", "top": round(item_z(it) + it["height"], 2), "footprint": [xy(it["at"][0] + du, it["at"][1] + dv) for du, dv in ((-0.25, -0.25), (0.25, -0.25), (0.25, 0.25), (-0.25, 0.25))]}
            for it in d["items"]
            if it["kind"] == "Chimney"
        ]
        # The terrace finishes: the bare side of the split line and the tiled rest.
        su = d["terrace"]["split_u"]
        interior = home_interior.read_source()
        frame = home_interior.frame_of(fp)
        head = next(f["rect"] for f in interior["fills"] if f["z"][1] == interior["heights"]["stair_head"])
        stair_head = Polygon([home_interior.to_world(frame, x, y) for x, y in ((head[0], head[1]), (head[2], head[1]), (head[2], head[3] + 1.0), (head[0], head[3] + 1.0))])
        far = 100.0
        bare_half = Polygon([xy(su - far, -far), xy(su, -far), xy(su, far), xy(su - far, far)])
        # the stair head (home-interior.json) stands on neither, and is open to the stairs below
        inner = poly.buffer(-par["thickness"], join_style="mitre").difference(stair_head)

        def ring(g):
            g = max(parts(g, 0.5), key=lambda q: q.area) if g.geom_type != "Polygon" else g
            return [[round(x, 2), round(y, 2)] for x, y in ccw(list(g.exterior.coords)[:-1])]

        f = d["facade"]
        # The street front's items stand on the street wall itself: the frame's v is a hand-measured
        # offset, and the wall is not quite parallel to u (0.5 m off over its length), so each item
        # is projected onto the footprint edge nearest the entrance.
        edges = [(a, c) for a, c in zip(fp, fp[1:] + fp[:1]) if math.dist(a, c) > 2.0]
        entrance = f["entrance"]
        door_at = xy(*entrance["at"])
        front = min(edges, key=lambda e: point_segment_distance(door_at, e[0], e[1]))

        def project(edge, p) -> list:
            (ax, ay), (cx, cy) = edge
            n2 = (cx - ax) ** 2 + (cy - ay) ** 2
            t = ((p[0] - ax) * (cx - ax) + (p[1] - ay) * (cy - ay)) / n2
            return [round(ax + (cx - ax) * t, 2), round(ay + (cy - ay) * t, 2)]

        def outward(edge) -> float:
            # CCW footprint: outward is to the right of a -> c
            (ax, ay), (cx, cy) = edge
            return round(math.atan2(-(cx - ax), cy - ay), 4)

        def fxy(u, v) -> list:
            return project(front, xy(u, v))

        out = outward(front)

        walls = [(a, c) for a, c in zip(fp, fp[1:] + fp[:1]) if math.dist(a, c) > 1.0]

        def wall_of(item: dict):
            # "on": "Side" puts an item on the wall nearest its point (round the outside space at the
            # SE end: the back wing's balcony, the small side window); the rest are on the
            # street wall.
            p = xy(*item["at"])
            return min(walls, key=lambda e: point_segment_distance(p, e[0], e[1])) if item.get("on") == "Side" else front

        def on_wall(item: dict) -> dict:
            wall = wall_of(item)
            return {"pos": project(wall, xy(*item["at"])), "facing": outward(wall)}

        # The lean-to over the outside space at the SE end (the footprint's notch): the surveyed
        # rectangle less the house, so it stops at the house's walls and the building line; posts
        # only where it does not rest on a wall, rafters along v; its corrugated roof falls from
        # `high` at the back (v1) to `low` at the street (v0).
        lt = f["lean_to"]
        u0, v0, u1, v1 = lt["rect"]
        region = Polygon([xy(u0, v0), xy(u1, v0), xy(u1, v1), xy(u0, v1)]).difference(poly)
        region = max(parts(region, 0.5), key=lambda q: q.area) if region.geom_type != "Polygon" else region
        pring = [[round(x, 2), round(y, 2)] for x, y in ccw(list(region.exterior.coords)[:-1])]
        house_edge = poly.exterior
        ox, oy = fr["origin"]

        def lean_z(p) -> float:
            v = (p[0] - ox) * vx + (p[1] - oy) * vy
            return round(street + lt["low"] + (lt["high"] - lt["low"]) * min(1.0, max(0.0, (v - v0) / (max(vv for _, vv in local) - v0))), 2)

        local = [((x - ox) * ux + (y - oy) * uy, (x - ox) * vx + (y - oy) * vy) for x, y in pring]

        def free(p) -> bool:
            return Point(p).distance(house_edge) > 0.25

        def posts_on(a, c) -> list:
            n = max(1, math.ceil(math.dist(a, c) / 3.3))
            return [[round(a[0] + (c[0] - a[0]) * k / n, 2), round(a[1] + (c[1] - a[1]) * k / n, 2)] for k in range(n + 1)]

        posts = {
            tuple(q)
            for a, c in zip(pring, pring[1:] + pring[:1])
            if free([(a[0] + c[0]) / 2, (a[1] + c[1]) / 2])
            for q in posts_on(a, c)
            if free(q)
        }
        count = max(1, math.ceil((u1 - u0) / 0.6))
        rafters = [
            [[round(x, 2), round(y, 2)] for x, y in g.coords]
            for k in range(1, count)
            for g in parts_of_line(LineString([xy(u0 + (u1 - u0) * k / count, v0 - 1.0), xy(u0 + (u1 - u0) * k / count, v1 + 1.0)]).intersection(region))
        ]
        # Walls with nothing generic on them: the street wall and the walls round the outside space.
        near_region = region.buffer(0.3)
        plain = [
            [[round(a[0], 2), round(a[1], 2)], [round(c[0], 2), round(c[1], 2)]]
            for a, c in zip(fp, fp[1:] + fp[:1])
            if (a, c) == front or LineString([a, c]).intersection(near_region).length > 0.5
        ]
        veranda = f["veranda"]

        def door_offset(bl: dict) -> float:
            # a balcony's door `door` m along u from its middle, as an offset along the balcony's own
            # x (Blender's frame: x = (sin facing, -cos facing))
            if "door" not in bl:
                return 0.0
            wall = wall_of(bl)
            mid, door = project(wall, xy(*bl["at"])), project(wall, xy(bl["at"][0] + bl["door"], bl["at"][1]))
            fa = outward(wall)
            return round((door[0] - mid[0]) * math.sin(fa) - (door[1] - mid[1]) * math.cos(fa), 2)

        detail = {
            "roof": roof,
            "street": round(street, 2),
            "tiled": ring(inner.difference(bare_half)),
            "bare": ring(inner.intersection(bare_half)),
            "tiles": d["terrace"]["tiles"],
            "screed": d["terrace"]["bare"],
            "parapet": {"height": par["height"], "thickness": par["thickness"], "tiled": par["tiled_finish"], "bare": par["bare_finish"], "split": [xy(su, -far), xy(su, far)]},
            "rooms": [{"kind": r["kind"], "footprint": rm["footprint"], "top": rm["top"]} for r, rm in zip(d["rooftop"], rooms)],
            "openings": [
                {"kind": o["kind"], "pos": xy(*o["at"]), "z": roof, "facing": face(o["faces"]), "width": o["width"], "height": o["height"], **({"shutters": o["shutters"]} if "shutters" in o else {})}
                for o in d["openings"]
            ]
            + [
                # the entrance: a square opening `depth` deep, `steps` steps and a landing at the
                # hallway's floor in front of the door at its back
                {"kind": "Entrance", "pos": fxy(*entrance["at"]), "z": round(street, 2), "facing": out, "width": entrance["width"], "height": entrance["height"], "depth": entrance["depth"], "steps": entrance["steps"], "rise": entrance["rise"], "landing": entrance["landing"]},
                # the arched opening onto the ground-floor veranda: a low wall to `sill`, the veranda
                # `depth` deep behind it, reaching along the wall from inner[0] to inner[1] (u)
                {
                    "kind": "Veranda",
                    "pos": fxy(*veranda["at"]),
                    "z": round(street, 2),
                    "facing": out,
                    "width": veranda["width"],
                    "height": veranda["height"],
                    "sill": veranda["sill"],
                    "depth": veranda["depth"],
                    "floor": veranda["floor"],
                    "inner": [round(veranda["inner"][0] - veranda["at"][0], 2), round(veranda["inner"][1] - veranda["at"][0], 2)],
                    "laundry": veranda.get("laundry", False),
                },
            ]
            + [
                {"kind": "Window", **on_wall(w), "z": round(street + w["sill"], 2), "width": w["width"], "height": w["height"], **({"shutters": w["shutters"]} if "shutters" in w else {})}
                for w in f["windows"]
            ],
            "balconies": [
                {
                    **on_wall(bl),
                    "z": round(street + bl["floor"], 2),
                    "width": bl["width"],
                    "depth": bl["depth"],
                    "canopy": bl.get("canopy", False),
                    "awning": bl.get("awning"),
                    "blind": bl.get("blind"),
                    "door": door_offset(bl),
                    "open": bl.get("open", False),
                }
                for bl in f["balconies"]
            ],
            "lean_to": {
                "ring": [[x, y, lean_z((x, y))] for x, y in pring],
                "z": round(street, 2),
                "posts": [[x, y, lean_z((x, y))] for x, y in sorted(posts)],
                "rafters": [[[*a, lean_z(a)], [*c, lean_z(c)]] for a, c in rafters],
            },
            "plain": plain,
            "cuts": home_interior.facade_cuts(interior, fp, round(street, 2)),
            "downpipes": [on_wall({"at": q, "on": "Side"}) for q in f["downpipes"]],
            "items": [
                {"kind": it["kind"], "pos": xy(*it["at"]), "z": item_z(it), "turn": round(face("+u") + it.get("turn", 0.0), 4), **({"height": it["height"]} if "height" in it else {}), **({"size": it["size"]} if "size" in it else {})}
                for it in d["items"]
            ],
            "door": xy(*d["street_door"]),
        }
        top = roof
        print(f"details: building {b['id']} roof terrace at {roof} m ({d['roof_above_street']} m above the street), {len(parapet)} parapet walls, {len(rooms)} rooftop rooms")
        return {**b, "top": top, "parts": parapet + rooms + chimneys, "detail": detail}

    return [detailed(b) if b["id"] in details else b for b in buildings]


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

    surveys = load_surveys(SURVEYS)
    # OSM layer=-1 is not taken to mean "underground": in Parikia both such buildings are ordinary
    # one-storey houses (the Trata building and its neighbour on the start street; owner, 2026-12-12).
    building_ops = survey_buildings(surveys)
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
        if has_height(tags):
            b["_fixed"] = True
        buildings.append(b)
    # Imagery over the general rules: buildings a survey includes again or adds.
    buildings += survey_added(building_ops)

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
    extra_paths = survey_paths(surveys)
    print(f"survey: {len(extra_paths)} paths added")
    paths = survey_corrections(surveys, paths + extra_paths)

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

    # OSM tags the armour stone along the west seafront and out towards Livadia as breakwaters, like the
    # harbour moles; but they are banks of rock below the seafront road, down to the water (photos and
    # aerial imagery), not decks to walk out on. Tell them apart: a revetment hugs a road and has no
    # path along its top (a mole does, like the one sheltering the eastern marina).
    roads = [(a, b) for p in paths if p["kind"] in ("Road", "Street") for a, b in zip(p["points"], p["points"][1:])]

    def revetment(pr: dict) -> bool:
        poly = pr["shape"].get("polygon")
        if pr["kind"] != "Breakwater" or poly is None:
            return False
        walked = any(sum(point_in_polygon(q, poly) for q in densify_line(p["points"], 1.0)) >= 3 for p in paths)
        near = sum(1 for q in poly if any(point_segment_distance(q, a, b) < REVETMENT_REACH for a, b in roads))
        return not walked and near >= 0.7 * len(poly)

    # Every pier is an outline from here on: the rules and the boat placement test containment.
    piers = [
        pr if pr["shape"]["kind"] == "Area"
        else {**pr, "shape": {"kind": "Area", "polygon": ccw(dedupe([(round(x, 2), round(y, 2)) for x, y in
              LineString(pr["shape"]["points"]).buffer(pr["shape"]["width"] / 2, cap_style=2).exterior.coords[:-1]]))}}
        for pr in piers
    ]
    rocks = [pr["shape"]["polygon"] for pr in piers if revetment(pr)]
    harbours = json.loads(HARBOURS.read_text(encoding="utf-8"))
    surveyed_piers, replaced = survey_piers(harbours)
    piers = [pr for pr in piers if not revetment(pr) and pr["id"] not in replaced] + surveyed_piers
    print(f"harbours: {len(surveyed_piers)} piers and moles surveyed, replacing OSM {sorted(replaced)}")

    coast = next(pts for _, tags, pts in ways if tags.get("natural") == "coastline")
    land = land_mask([to_local(*p) for p in coast], rect, CELL)
    areas = [
        (cover, poly)
        for _, tags, pts in ways
        if len(pts) >= 4 and pts[0] == pts[-1] and (cover := cover_of(tags)) is not None
        for poly in [ccw(dedupe([to_local(*p) for p in pts]))]
        if len(poly) >= 3 and any(inside(p) for p in poly)
    ] + survey_areas(surveys)
    extra = ml_buildings(ML_BUILDINGS, buildings, paths, terrain_grid(rect, land, buildings, paths, piers, areas), rect, inside)
    print(f"{len(extra)} buildings added from the ML footprints")
    whole = buildings + extra
    buildings = [
        {k: v for k, v in u.items() if k != "_fixed"}
        | ({"height": round(building_height(str(u["id"]), {}, signed_area(u["footprint"])), 2)} if u["height"] == 0.0 else {})
        for b in whole
        for u in split_block(b)
    ]
    print(f"{len(buildings)} buildings after cutting {len(whole)} footprints into houses")
    buildings = survey_edited(building_ops, buildings)
    terrain = terrain_grid(rect, land, buildings, paths, piers, areas, rocks)
    paths = [seafront(p, terrain) for p in paths]
    terrain = pave_promenades(terrain, paths)
    quays = survey_quays(harbours)
    walls = quays + clip_osm_walls(seawalls([to_local(*p) for p in coast], paths, piers), quays, surveyed_piers, terrain)
    terrain = close_quays(terrain, walls)
    terrain = burn_shore(terrain, rect, walls, piers, survey_land(harbours), survey_land(harbours, "water"), buildings)
    yard_list = yards(paths, buildings, areas, terrain, rect, surveys)
    terrain = yards_under_houses(paint_yards(terrain, rect, yard_list), rect, buildings)
    elevation = elevation_grid(rect, dem_sampler(dem_dir), terrain, paths, buildings, walls)
    buildings = survey_details(surveys, [seat_building(b, elevation) for b in buildings], elevation)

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
    bays = [vehicle_rectangle(spot["x"], spot["y"], spot["heading"], VEHICLE_KINDS[spot["kind"]]) for _, spot in trusted(surveys, "parking")]
    trees += plant_seafront(terrain, paths, buildings, keep_clear, bays)
    surveyed = survey_trees(surveys, buildings)
    surveyed_ids = {id(t) for t in surveyed}
    trees += surveyed
    barriers = off_the_streets(survey_barriers(surveys, buildings) + yard_walls(yard_list, paths, buildings, bays, keep_clear), paths)
    trees += garden_trees(terrain, yard_list, buildings, [w for w in barriers if w["kind"] == "Wall"], keep_clear)
    trees = clear_round_landmarks(clear_of_barriers(trees, barriers), surveyed_ids)
    vehicles = survey_vehicles(surveys, buildings, terrain, trees, barriers)
    boats = moor_boats(harbours, terrain, rect, walls, piers, buildings, vehicles, trees, barriers)
    business_data = json.loads(BUSINESSES.read_text(encoding="utf-8"))
    shopfronts = seafront_shops(business_data, buildings, paths, terrain, rect, elevation)
    terraces = shop_terraces(business_data, buildings, paths, elevation)
    buildings = with_shop_spans(buildings, shopfronts)
    shopfronts = [{k: v for k, v in s.items() if k != "_building"} for s in shopfronts]

    return {
        "attribution": "Map data © OpenStreetMap contributors, ODbL 1.0 · Buildings: Microsoft, ODbL 1.0 · Elevation: produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by the European Union and ESA · Business names: OpenStreetMap (ODbL 1.0) and Overture Maps Foundation (CDLA Permissive 2.0)",
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "bounds": {"min": [rect[0], rect[1]], "max": [rect[2], rect[3]]},
        "terrain": terrain,
        "elevation": elevation,
        "buildings": buildings,
        "trees": trees,
        "vehicles": vehicles,
        "barriers": barriers,
        "boats": boats,
        "shopfronts": shopfronts,
        "terraces": terraces,
        "landmarks": landmarks_of(trees),
        "paths": paths,
        "piers": piers,
        "seawalls": walls,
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
                        SAND: (232, 214, 170), WOOD: (70, 105, 60), ROCK: (150, 140, 130), DIRT: (176, 140, 100),
                        COURTYARD: (236, 230, 216), GARDEN: (110, 140, 70)}[value]
                tint = min(1.0, h / 50)
                col = tuple(int(min(255, (v * (1 - tint * 0.25) + 60 * tint * (i == 1)) * light)) for i, v in enumerate(base))
                a, b = px((x, y + t["cell"])), px((x + t["cell"], y))
                d.rectangle((a, b), fill=col)
            c += n
    for j in range(0, len(elev["_heights"]) - 1):
        for i in range(0, len(elev["_heights"][0]) - 1):
            h0, h1, h2 = elev["_heights"][j][i], elev["_heights"][j][i + 1], elev["_heights"][j + 1][i]
            if any(math.floor(h0 / 5) != math.floor(hh / 5) for hh in (h1, h2)) and h0 > QUAY_LEVEL + 0.5:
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
        f"{len(world['piers'])} piers, {len(world['trees'])} trees, {len(world['vehicles'])} vehicles, {world['terrain']['cols']}x{world['terrain']['rows']} terrain, "
        f"{world['elevation']['cols']}x{world['elevation']['rows']} elevation "
        f"({min(map(min, world['elevation']['_heights'])):.1f}–{max(map(max, world['elevation']['_heights'])):.1f} m)"
    )
    if args.preview:
        preview(world, args.preview)
        print(f"preview: {args.preview}")


if __name__ == "__main__":
    main()
