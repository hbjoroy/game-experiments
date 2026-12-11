#!/usr/bin/env python3
"""Convert an OpenStreetMap extract of Parikia into the game's world.json.

    python3 assets/scripts/osm_to_world.py                     # uses the defaults below
    python3 assets/scripts/osm_to_world.py --preview out.png   # also draws a top-down map (needs Pillow)

Inputs
    assets/source/parikia.osm.gz   raw OSM XML, fetched with
        curl -o parikia.osm "https://api.openstreetmap.org/api/0.6/map?bbox=25.1395,37.0785,25.1570,37.0895"
        gzip -9 parikia.osm
    assets/source/story.json       hand-authored places and people (real-world coordinates)
    assets/source/dem/terrarium-15-<x>-<y>.png
                                   elevation tiles ("Terrain Tiles" on AWS Open Data, Terrarium encoding):
        curl -o terrarium-15-18672-12744.png https://s3.amazonaws.com/elevation-tiles-prod/terrarium/15/18672/12744.png
        curl -o terrarium-15-18673-12744.png https://s3.amazonaws.com/elevation-tiles-prod/terrarium/15/18673/12744.png
        (and the same for 18672/12745 and 18673/12745)
    assets/source/ms-buildings.geojsonl.gz
                                   Microsoft Global ML Building Footprints inside the bbox (one GeoJSON
                                   feature per line), from the Greece file for quadkey 122100233 listed in
                                   https://minedbuildings.z5.web.core.windows.net/global-buildings/dataset-links.csv

Output
    assets/export/world.json       local metric coordinates: x = east, y = north, metres from ORIGIN.

Map data (c) OpenStreetMap contributors, ODbL 1.0. Extra building footprints: Microsoft Global ML
Building Footprints, ODbL 1.0. Elevation: Terrain Tiles (Mapzen, AWS Open Data),
built from SRTM, EU-DEM (Copernicus), GMTED2010 and ETOPO1. Needs shapely (polygon cutting); see requirements.txt.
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

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import nearest_points, unary_union

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent

BBOX = (25.1395, 37.0785, 25.1570, 37.0895)  # min lon, min lat, max lon, max lat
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
    return storeys(way_id, area) * LEVEL_HEIGHT + PARAPET


def storeys(key: str, area: float) -> int:
    """Aerial photos of the town: two storeys is the rule, single-storey houses and sheds are mostly
    the small footprints, and a few larger buildings reach three."""
    u = stable_unit(key)
    one, three = (0.5, 0.0) if area < 45 else (0.28, 0.03) if area < 110 else (0.15, 0.1)
    return 1 if u < one else 3 if u > 1 - three else 2


def has_height(tags: dict[str, str]) -> bool:
    return "height" in tags or "building:levels" in tags


def below_ground(tags: dict[str, str]) -> bool:
    return tags.get("layer", "0").strip().startswith("-")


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
SEA, PAVED, PIER, SCRUB, GRASS, SAND, WOOD, ROCK, DIRT = 0, 1, 2, 3, 4, 5, 6, 7, 8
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


CLIFF_REACH = 20.0  # metres inland over which a cliff top is held up to the water's edge
CLIFF_ROAD_CLEAR = 25.0  # no cliffs where a seafront road (one with a promenade) runs along the shore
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


def hold_cliffs(heights, raw, rect, terrain: dict, paths: list) -> list:
    """The 30 m DEM smooths the rocky coast south of the town into a slope down to the sea, but it
    ends in a cliff (someone who knows the town; aerial imagery). Away from the seafront roads, beaches
    rock armour and piers, land within CLIFF_REACH of the sea is held at the highest ground just inland,
    so the drop happens at the water's edge, where the renderer and the rules already put a face."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    reach = int(CLIFF_REACH / cell)
    sea = distance_field(grid, [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] == SEA], reach + 1)
    road_cells = [
        (int((y - oy) / cell), int((x - ox) / cell))
        for p in paths
        if p.get("promenade", "None") != "None"
        for x, y in densify_line(p["points"], cell)
    ]
    road = distance_field(grid, road_cells, int(CLIFF_ROAD_CLEAR / cell) + 1)
    beach = distance_field(grid, [(r, c) for r in range(rows) for c in range(cols) if grid[r][c] in (SAND, ROCK, PIER)], 4)
    nodes = int(CLIFF_REACH / DEM_CELL)

    def cell_of(i: int, j: int) -> tuple[int, int]:
        x, y = rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL
        return min(rows - 1, max(0, int((y - oy) / cell))), min(cols - 1, max(0, int((x - ox) / cell)))

    def held(j: int, i: int) -> float:
        r, c = cell_of(i, j)
        if grid[r][c] == SEA or sea[r][c] > reach or road[r][c] <= int(CLIFF_ROAD_CLEAR / cell) or beach[r][c] < 4:
            return heights[j][i]
        inland = [
            raw[jj][ii]
            for jj in range(max(0, j - nodes), min(len(raw), j + nodes + 1))
            for ii in range(max(0, i - nodes), min(len(raw[0]), i + nodes + 1))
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


def elevation_grid(rect, dem, terrain: dict, paths: list) -> dict:
    """Heights at grid nodes every DEM_CELL metres, lightly smoothed and kept above LAND_MIN, with
    cliffs held up to the water (hold_cliffs) and roads levelled across (level_roads).

    The grid describes the land surface everywhere; whether a point is sea is the terrain raster's
    business. That keeps interpolated heights on the waterfront from dipping under the sea."""
    cols = int(math.ceil((rect[2] - rect[0]) / DEM_CELL))
    rows = int(math.ceil((rect[3] - rect[1]) / DEM_CELL))
    raw = [[dem(*to_latlon(rect[0] + i * DEM_CELL, rect[1] + j * DEM_CELL)) for i in range(cols + 1)] for j in range(rows + 1)]

    def box(j, i):
        vals = [raw[jj][ii] for jj in range(j - 1, j + 2) for ii in range(i - 1, i + 2) if 0 <= jj <= rows and 0 <= ii <= cols]
        return sum(vals) / len(vals)

    smooth = [[max(LAND_MIN, box(j, i)) for i in range(cols + 1)] for j in range(rows + 1)]
    heights = level_roads(slope_rocks(hold_cliffs(smooth, raw, rect, terrain, paths), rect, terrain), rect, paths)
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
SURVEYS = [ASSETS / "source" / "spawn-area.json"]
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


def survey_corrections(surveys: list, paths: list) -> list:
    """Apply the trusted path width corrections; say which corrections are not applied and why."""
    corrections = [c for _, c in trusted(surveys, "corrections")]
    widths = {c["id"]: c["value"] for c in corrections if c["target"] == "path" and c["field"] == "width"}
    for c in corrections:
        if not (c["target"] == "path" and c["field"] == "width"):
            print(f"survey: correction of {c['target']} {c['id']} ({c['field']}) not applied: no rule for it")
    found = {p["id"] for p in paths} & set(widths)
    for missing in sorted(set(widths) - found):
        print(f"survey: path {missing} to correct is not in the map")
    for pid in sorted(found):
        print(f"survey: path {pid} width -> {widths[pid]} m")
    return [{**p, "width": widths[p["id"]]} if p["id"] in widths else p for p in paths]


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
SURVEY_TREE_KINDS = {"Broadleaf": "Broadleaf"}


def survey_trees(surveys: list, buildings: list) -> list:
    """The trusted surveyed trees, sized to their measured canopy. A trunk that would stand inside
    a building is left out and reported."""
    houses = [(solid(b["footprint"]), b["id"]) for b in buildings]

    def tree(name: str, t: dict) -> dict:
        kind = SURVEY_TREE_KINDS[t["kind"]]
        size = t["canopy_radius"] / BROADLEAF_CANOPY
        key = f"{name}/{t['id']}"
        return {
            "kind": kind,
            "pos": [round(t["pos"][0], 2), round(t["pos"][1], 2)],
            "size": round(size, 3),
            "trunk": round(TRUNK_RADIUS[kind] * size, 3),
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


def vehicle_rectangle(x: float, y: float, heading: float, kind: str) -> Polygon:
    length, width = VEHICLE_SIZE[kind]
    ax, ay = math.cos(heading) * length / 2, math.sin(heading) * length / 2
    cx, cy = -math.sin(heading) * width / 2, math.cos(heading) * width / 2
    return Polygon([(x + ax - cx, y + ay - cy), (x + ax + cx, y + ay + cy), (x - ax + cx, y - ay + cy), (x - ax - cx, y - ay - cy)])


def survey_vehicles(surveys: list, buildings: list, terrain: dict, trees: list) -> list:
    """Parked vehicles at the trusted parking spots. Nothing is moved: a vehicle whose body would
    overlap a building, a tree trunk or another vehicle, or stand over the sea, is left out and
    reported, so a bad spot shows up instead of being quietly fixed."""
    grid, cell, (ox, oy) = terrain["_grid"], terrain["cell"], terrain["origin"]
    rows, cols = len(grid), len(grid[0])
    houses = [(solid(b["footprint"]), b["id"]) for b in buildings]
    trunks = [(Point(t["pos"]).buffer(t["trunk"]), t["kind"], t["pos"]) for t in trees]

    def at(x, y) -> int:
        c, r = int((x - ox) / cell), int((y - oy) / cell)
        return grid[r][c] if 0 <= r < rows and 0 <= c < cols else SEA

    def clashes(body, spot, placed) -> list:
        probes = list(body.exterior.coords)[:4] + [(spot["x"], spot["y"])]
        return (
            [f"building {bid}" for poly, bid in houses if poly.intersects(body)]
            + [f"{kind} trunk at {pos}" for trunk, kind, pos in trunks if trunk.intersects(body)]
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

    surveys = load_surveys(SURVEYS)
    # A building on a negative layer is below street level (a sunken court or a basement roof, seen
    # from above as a flat grey surface), not a house standing in the street. Its outline still
    # keeps the ML footprints away, so they cannot put a house back on the same spot.
    underground = [
        {"footprint": poly}
        for _, tags, pts in ways
        if "building" in tags and len(pts) >= 4 and below_ground(tags)
        for poly in [ccw(dedupe([to_local(*p) for p in pts]))]
        if len(poly) >= 3 and inside(centroid(poly))
    ]
    print(f"{len(underground)} buildings left out: below ground (layer < 0)")
    buildings = []
    for wid, tags, pts in ways:
        if "building" not in tags or len(pts) < 4 or below_ground(tags):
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

    rocks = [pr["shape"]["polygon"] for pr in piers if revetment(pr)]
    piers = [pr for pr in piers if not revetment(pr)]

    coast = next(pts for _, tags, pts in ways if tags.get("natural") == "coastline")
    land = land_mask([to_local(*p) for p in coast], rect, CELL)
    areas = [
        (cover, poly)
        for _, tags, pts in ways
        if len(pts) >= 4 and pts[0] == pts[-1] and (cover := cover_of(tags)) is not None
        for poly in [ccw(dedupe([to_local(*p) for p in pts]))]
        if len(poly) >= 3 and any(inside(p) for p in poly)
    ] + survey_areas(surveys)
    extra = ml_buildings(ML_BUILDINGS, buildings + underground, paths, terrain_grid(rect, land, buildings, paths, piers, areas), rect, inside)
    print(f"{len(extra)} buildings added from the ML footprints")
    whole = buildings + extra
    buildings = [
        {k: v for k, v in u.items() if k != "_fixed"}
        | ({"height": round(building_height(str(u["id"]), {}, signed_area(u["footprint"])), 2)} if u["height"] == 0.0 else {})
        for b in whole
        for u in split_block(b)
    ]
    print(f"{len(buildings)} buildings after cutting {len(whole)} footprints into houses")
    terrain = terrain_grid(rect, land, buildings, paths, piers, areas, rocks)
    paths = [seafront(p, terrain) for p in paths]
    terrain = pave_promenades(terrain, paths)
    walls = seawalls([to_local(*p) for p in coast], paths, piers)
    terrain = close_quays(terrain, walls)
    elevation = elevation_grid(rect, dem_sampler(dem_dir), terrain, paths)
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
    trees += survey_trees(surveys, buildings)
    vehicles = survey_vehicles(surveys, buildings, terrain, trees)

    return {
        "attribution": "Map data © OpenStreetMap contributors, ODbL 1.0 · Buildings: Microsoft, ODbL 1.0 · Elevation: Terrain Tiles (Mapzen, AWS), SRTM, EU-DEM © Copernicus",
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "bounds": {"min": [rect[0], rect[1]], "max": [rect[2], rect[3]]},
        "terrain": terrain,
        "elevation": elevation,
        "buildings": buildings,
        "trees": trees,
        "vehicles": vehicles,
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
                        SAND: (232, 214, 170), WOOD: (70, 105, 60), ROCK: (150, 140, 130), DIRT: (176, 140, 100)}[value]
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
        f"{len(world['piers'])} piers, {len(world['trees'])} trees, {len(world['vehicles'])} vehicles, {world['terrain']['cols']}x{world['terrain']['rows']} terrain, "
        f"{world['elevation']['cols']}x{world['elevation']['rows']} elevation "
        f"({min(map(min, world['elevation']['_heights'])):.1f}–{max(map(max, world['elevation']['_heights'])):.1f} m)"
    )
    if args.preview:
        preview(world, args.preview)
        print(f"preview: {args.preview}")


if __name__ == "__main__":
    main()
