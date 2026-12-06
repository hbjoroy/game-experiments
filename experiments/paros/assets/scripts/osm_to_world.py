#!/usr/bin/env python3
"""Convert an OpenStreetMap extract of Parikia into the game's world.json.

    python3 assets/scripts/osm_to_world.py                     # uses the defaults below
    python3 assets/scripts/osm_to_world.py --preview out.png   # also draws a top-down map (needs Pillow)

Inputs
    assets/source/parikia.osm.gz   raw OSM XML, fetched with
        curl -o parikia.osm "https://api.openstreetmap.org/api/0.6/map?bbox=25.1440,37.0815,25.1570,37.0895"
        gzip -9 parikia.osm
    assets/source/story.json       hand-authored places and people (real-world coordinates)

Output
    assets/export/world.json       local metric coordinates: x = east, y = north, metres from ORIGIN.

Map data (c) OpenStreetMap contributors, ODbL 1.0. Only the standard library is required.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent

BBOX = (25.1440, 37.0815, 25.1570, 37.0895)  # min lon, min lat, max lon, max lat
ORIGIN = (37.0855, 25.1505)  # lat, lon — roughly between the windmill and Ekatontapiliani
LEVEL_HEIGHT = 3.1
PARAPET = 0.45
M_PER_DEG_LAT = 110_574.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(ORIGIN[0]))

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
SEA, LAND, PIER = 0, 1, 2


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


def terrain_grid(rect, land, buildings, paths, piers) -> dict:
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
    for pier in piers:
        s = pier["shape"]
        if s["kind"] == "Area":
            fill_polygon(grid, s["polygon"], rect, PIER, cols, rows)
        else:
            stamp_line(grid, s["points"], s["width"] / 2, rect, PIER, cols, rows, only_over=SEA)

    def rle(row):
        runs, value, count = [], row[0], 0
        for v in row:
            if v == value:
                count += 1
            else:
                runs += [value, count]
                value, count = v, 1
        return runs + [value, count]

    return {
        "cell": CELL,
        "origin": [rect[0], rect[1]],
        "cols": cols,
        "rows": rows,
        "runs": [rle(row) for row in grid],
    }


# --- main ---------------------------------------------------------------------------------


def convert(osm_path: Path, story_path: Path) -> dict:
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
        p = {"id": int(wid), "kind": kind, "width": width, "points": line}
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
    terrain = terrain_grid(rect, land, buildings, paths, piers)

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

    return {
        "attribution": "Map data © OpenStreetMap contributors, ODbL 1.0",
        "origin": {"lat": ORIGIN[0], "lon": ORIGIN[1]},
        "bounds": {"min": [rect[0], rect[1]], "max": [rect[2], rect[3]]},
        "terrain": terrain,
        "buildings": buildings,
        "paths": paths,
        "piers": piers,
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
    for r, runs in enumerate(t["runs"]):
        c = 0
        for value, n in zip(runs[::2], runs[1::2]):
            if value:
                x = t["origin"][0] + c * t["cell"]
                y = t["origin"][1] + r * t["cell"]
                a, b = px((x, y + t["cell"])), px((x + n * t["cell"], y))
                d.rectangle((a, b), fill=(214, 200, 170) if value == 1 else (120, 120, 120))
            c += n
    for p in world["paths"]:
        d.line([px(q) for q in p["points"]], fill=(160, 150, 130), width=max(1, int(p["width"] * scale)))
    for pier in world["piers"]:
        s = pier["shape"]
        if s["kind"] == "Area":
            d.polygon([px(q) for q in s["polygon"]], fill=(150, 150, 150))
        else:
            d.line([px(q) for q in s["points"]], fill=(150, 150, 150), width=int(s["width"] * scale))
    for b in world["buildings"]:
        shade = int(255 - b["height"] * 6)
        fill = {"Church": (120, 160, 230), "Windmill": (230, 120, 80), "Castle": (180, 140, 100)}.get(
            b["kind"], (shade, shade, shade)
        )
        d.polygon([px(q) for q in b["footprint"]], fill=fill, outline=(90, 90, 90))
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
    ap.add_argument("--out", type=Path, default=ASSETS / "export" / "world.json")
    ap.add_argument("--preview", type=Path, help="write a top-down PNG of the result")
    args = ap.parse_args()

    world = convert(args.osm, args.story)
    args.out.write_text(json.dumps(world, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"{args.out}: {len(world['buildings'])} buildings, {len(world['paths'])} paths, "
        f"{len(world['piers'])} piers, {world['terrain']['cols']}x{world['terrain']['rows']} terrain"
    )
    if args.preview:
        preview(world, args.preview)
        print(f"preview: {args.preview}")


if __name__ == "__main__":
    main()
