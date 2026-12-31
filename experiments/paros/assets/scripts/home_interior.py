#!/usr/bin/env python3
"""The inside of the home, from assets/source/home-interior.json (docs/home.md).

  python3 assets/scripts/home_interior.py assets/export/world.json assets/export/home.json

Writes what the rules need: upright boxes to stand on, walk into and pass under (`solids`, world
coordinates and absolute heights), the rooms (so the game knows when you are indoors), the bed you
wake up in and the street door. blender_home.py imports `plan` to draw the same boxes, and
osm_to_world.py imports `facade_cuts` for the holes in the house's outer walls.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "source" / "home-interior.json"
EPS = 1e-6
# A flight is walked on as a ramp of thin slabs, each lower than the step the body follows downhill
# without leaving the ground (movement.rs).
SLABS_PER_FLIGHT = 32
RISERS = 8
RAIL_HEIGHT = 0.9
RAIL_PIECES = 7


def read_source() -> dict:
    return json.loads(SOURCE.read_text(encoding="utf-8"))


def box(rect, z, tag: str) -> dict:
    return {"rect": [round(v, 3) for v in rect], "z": [round(v, 3) for v in z], "tag": tag}


def cut(wall: dict, openings: list) -> list:
    """The wall (a box) less the openings through it: full-height pieces between them, and over and
    under each opening."""
    x0, y0, x1, y1 = wall["rect"]
    z0, z1 = wall["z"]
    along_x = x1 - x0 >= y1 - y0
    lo, hi = (x0, x1) if along_x else (y0, y1)

    def through(o) -> bool:
        a0, b0, a1, b1 = o["rect"]
        overlaps = min(x1, a1) - max(x0, a0) > 0.02 and min(y1, b1) - max(y0, b0) > 0.02
        return overlaps and o["z"][0] < z1 - EPS and o["z"][1] > z0 + EPS

    holes = sorted(((o["rect"][0], o["rect"][2], o["z"]) if along_x else (o["rect"][1], o["rect"][3], o["z"])) for o in openings if through(o))
    piece = lambda a, b, za, zb: box((a, y0, b, y1) if along_x else (x0, a, x1, b), (za, zb), wall["tag"])
    # Openings above one another share their span; otherwise spans do not overlap.
    cuts = sorted({lo, hi, *(max(lo, h[0]) for h in holes), *(min(hi, h[1]) for h in holes)})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        mid = (a + b) / 2
        spans = sorted(h[2] for h in holes if h[0] < mid < h[1])
        edges = [z0, *(v for s in spans for v in s), z1]
        out += [piece(a, b, za, zb) for za, zb in zip(edges[::2], edges[1::2]) if zb - za > 0.01]
    return out


def ramp(flight: dict) -> list:
    """The flight as thin slabs under a straight slope through the middle of its treads."""
    (ya, za), (yb, zb) = flight["from"], flight["to"]
    x0, x1 = flight["x"]
    tread = (yb - ya) / (RISERS - 1)
    # half a tread longer at each end, so that it meets the landings without a step
    start, run = ya - tread / 2, tread * RISERS
    slabs = []
    for k in range(SLABS_PER_FLIGHT):
        a, b = start + run * k / SLABS_PER_FLIGHT, start + run * (k + 1) / SLABS_PER_FLIGHT
        top = za + (zb - za) * (k + 1) / SLABS_PER_FLIGHT
        bottom = -9.0 if flight["below"] == "Solid" else top - 0.3
        slabs.append(box((x0, min(a, b), x1, max(a, b)), (bottom, top), "Stair"))
    return slabs


def rail_pieces(rail: dict, flights: list) -> list:
    if "z" in rail:
        return [box(rail["rect"], rail["z"], "Rail")]
    x0, y0, x1, y1 = rail["rect"]
    out = []
    for f in flights:
        (ya, za), (yb, zb) = f["from"], f["to"]
        for k in range(RAIL_PIECES):
            a, b = y0 + (y1 - y0) * k / RAIL_PIECES, y0 + (y1 - y0) * (k + 1) / RAIL_PIECES
            z = za + (zb - za) * ((a + b) / 2 - ya) / (yb - ya)
            out.append(box((x0, a, x1, b), (z - 0.3, z + RAIL_HEIGHT), "Rail"))
    return out


def balcony(b: dict) -> list:
    x0, y0, x1, y1 = b["rect"]
    top = b["z"][1]
    rail = (top, top + b["rail"])
    t = 0.06
    return [
        box(b["rect"], b["z"], "Balcony"),
        box((x0, y0, x1, y0 + t), rail, "BalconyRail"),
        box((x0, y0 + t, x0 + t, y1), rail, "BalconyRail"),
        box((x1 - t, y0 + t, x1, y1), rail, "BalconyRail"),
    ]


def walls_of(src: dict) -> list:
    roof, ceiling = src["heights"]["roof"], src["heights"]["ceiling"]
    return [
        {"rect": w["rect"], "z": w.get("z", [-9.0, roof] if w.get("outer") else [0.0, ceiling]), "tag": "OuterWall" if w.get("outer") else "Wall"}
        for w in src["walls"]
    ]


def structure(src: dict) -> list:
    """What daylight does not pass, as (x0, y0, z0, x1, y1, z1) boxes: walls with every opening cut
    out, windows too, and the floors and fills."""
    walls = [p for w in walls_of(src) for p in cut(w, src["openings"])]
    slabs = [{"rect": f["rect"], "z": f["z"]} for f in (*src["fills"], *src["floors"])]
    return [(b["rect"][0], b["rect"][1], b["z"][0], b["rect"][2], b["rect"][3], b["z"][1]) for b in (*walls, *slabs)]


def plan(src: dict) -> list:
    """Every solid of the home in the house's frame. Outer walls come first: a climber outside meets
    the wall, not the floors behind it."""
    # Glass is as solid as the wall round it: only what you can walk through is cut for the rules.
    ways = [o for o in src["openings"] if o["kind"] != "Window"]
    bed = src["bed"]
    return [
        *(p for w in walls_of(src) for p in cut(w, ways)),
        *(box(f["rect"], f["z"], "Fill") for f in src["fills"]),
        *(box(f["rect"], f["z"], "Floor") for f in src["floors"]),
        *(s for f in src["stairs"] for s in ramp(f)),
        *(p for r in src["rails"] for p in rail_pieces(r, src["stairs"])),
        *balcony(src["balcony"]),
        box(bed["rect"], (0.0, 0.62), "Furniture"),
        *(box(f["rect"], (0.0, max(f["height"], 0.6)), "Furniture") for f in src["furniture"]),
    ]


def frame_of(footprint: list) -> dict:
    """The house's frame in the world: its origin is the street wall's south-east corner. The
    footprint is counter-clockwise, its first edge the street wall from the north-west."""
    b, a = footprint[0], footprint[1]
    n = math.dist(a, b)
    ax, ay = (b[0] - a[0]) / n, (b[1] - a[1]) / n
    return {"origin": [a[0], a[1]], "x": [ax, ay], "y": [ay, -ax]}


def to_world(frame: dict, x: float, y: float) -> list:
    (ox, oy), (ax, ay), (bx, by) = frame["origin"], frame["x"], frame["y"]
    return [round(ox + ax * x + bx * y, 3), round(oy + ay * x + by * y, 3)]


def facade_cuts(src: dict, footprint: list, street: float) -> list:
    """The see-through openings in the house's outer walls, for its model (blender_town.py): the two
    ends on the wall and absolute heights."""
    frame, floor = frame_of(footprint), street + src["heights"]["floor"]

    def ends(o) -> tuple:
        x0, y0, x1, y1 = o["rect"]
        return ((x0, y0), (x1, y0)) if x1 - x0 > y1 - y0 else ((x0 if x0 < 1 else x1, y0), (x0 if x0 < 1 else x1, y1))

    return [
        {"id": o["id"], "ends": [[round(v, 2) for v in to_world(frame, *e)] for e in ends(o)], "z": [round(floor + z, 2) for z in o["z"]]}
        for o in src["openings"]
        if o.get("facade")
    ]


def export(src: dict, world: dict) -> dict:
    house = next(b for b in world["buildings"] if b["id"] == src["building"])
    frame = frame_of(house["footprint"])
    floor = house["detail"]["street"] + src["heights"]["floor"]
    at = lambda x, y: to_world(frame, x, y)
    # x runs against y's clockwise side here, so corners are listed to come out counter-clockwise.
    ring = lambda r: [at(r[0], r[1]), at(r[0], r[3]), at(r[2], r[3]), at(r[2], r[1])]
    z = lambda v: round(floor + v, 3)
    bed = src["bed"]
    toward = {"-x": (-1, 0), "+x": (1, 0), "-y": (0, -1), "+y": (0, 1)}

    def heading(dx: float, dy: float) -> float:
        (ax, ay), (bx, by) = frame["x"], frame["y"]
        return round(math.atan2(ay * dx + by * dy, ax * dx + bx * dy), 4)

    hx, hy = toward[bed["head"]]
    door = next(o for o in src["openings"] if o["id"] == "street-entrance")["rect"]
    return {
        "comment": "Generated by assets/scripts/home_interior.py from assets/source/home-interior.json.",
        "building": src["building"],
        "frame": frame,
        "floor": round(floor, 3),
        "solids": [{"footprint": ring(s["rect"]), "bottom": z(s["z"][0]), "top": z(s["z"][1])} for s in plan(src)],
        "rooms": [{"room": r["id"], "footprint": ring(r["rect"]), "bottom": z(r["z"][0] - 0.1), "top": z(r["z"][1])} for r in src["rooms"]],
        "bed": {
            "lie": [*at(*bed["lie"]), z(bed["mattress"])],
            "beside": [*at(*bed["beside"]), z(0.0)],
            # lying on your back, you face away from the headboard; getting up you turn to the window
            "heading": heading(-hx, -hy),
            "look": heading(*bed["look"]),
        },
        # where the drinking water stands in the kitchen (the errand of the first day)
        "water": [*at(*src["water"][:2]), z(src["water"][2])],
        "door": {"pos": at((door[0] + door[2]) / 2, -0.9), "facing": heading(0, -1)},
    }


def main() -> None:
    world_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    home = export(read_source(), json.loads(world_path.read_text(encoding="utf-8")))
    rows = lambda items: ",\n    ".join(json.dumps(i, separators=(",", ":")) for i in items)
    body = {k: v for k, v in home.items() if k not in ("solids", "rooms")}
    text = json.dumps(body, indent=2)[:-2] + f',\n  "rooms": [\n    {rows(home["rooms"])}\n  ],\n  "solids": [\n    {rows(home["solids"])}\n  ]\n}}\n'
    json.loads(text)
    out.write_text(text, encoding="utf-8")
    print(f"home: {len(home['solids'])} solids, {len(home['rooms'])} rooms -> {out}")


if __name__ == "__main__":
    main()
