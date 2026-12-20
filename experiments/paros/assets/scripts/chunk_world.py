"""Splits world.json into the streamed files of docs/streaming.md (assets/export/stream/).

  python3 assets/scripts/chunk_world.py split assets/export/world.json assets/export/stream
  python3 assets/scripts/chunk_world.py manifest assets/export/stream

`split` writes base.json (everything but buildings, trees, vehicles and barriers), one c_<i>_<j>.json per non-empty
128 m tile and the minimap's map.png. Blender (blender_town.py) then reads those tile files, so a
house's model always lands in the same chunk as its data. `manifest` runs last, after the chunk
models exist, and hashes whatever the stream directory holds.

Stdlib only, apart from Pillow for map.png.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sys
from itertools import groupby
from pathlib import Path

TILE = 128.0

# Everything this script or blender_town.py writes; `split` clears these first so a tile that
# became empty cannot leave a stale chunk behind (other files are left alone).
STREAM_FILE = re.compile(r"^(c_-?\d+_-?\d+\.(json|glb)|base\.json|far\.glb|map\.png|manifest\.json|backdrop\.(png|json))$")
CHUNK_DATA = re.compile(r"^c_(-?\d+)_(-?\d+)\.json$")

# Minimap colours, as the client drew them from world.json before streaming. Windmills, like
# any kind not listed, are drawn as houses.
MAP_FILL = {"Church": "#9fb7dc", "Castle": "#b49a78"}
MAP_HOUSE = "#fbfaf6"
MAP_OUTLINE = "#9c9688"


def tile_of(x: float, y: float) -> tuple[int, int]:
    return (math.floor(x / TILE), math.floor(y / TILE))


def anchor(building: dict) -> tuple[float, float]:
    """Mean of the footprint vertices (the contract's anchor, not the area centroid)."""
    fp = building["footprint"]
    return (sum(p[0] for p in fp) / len(fp), sum(p[1] for p in fp) / len(fp))


def barrier_anchor(barrier: dict) -> tuple[float, float]:
    """Mean of a surveyed wall's, hedge's or kerb's points: core cuts it into pieces of its own
    tile, none more than half its length away, so the 3x3 tiles round the anchor hold it."""
    pts = barrier["points"]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def compact(value) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


# What a tile file holds; everything else in world.json goes to base.json. Trees and parked
# vehicles belong to the tile of their position, buildings and barriers to that of their anchor.
# Moored boats and shopfronts belong to the tile of their position, covered terraces to that of the
# mean of their outline.
CHUNK_KEYS = ("buildings", "trees", "vehicles", "barriers", "boats", "shopfronts", "terraces")
# Keys a tile file leaves out when it has none (older readers know only buildings and trees).
OPTIONAL_KEYS = ("vehicles", "barriers", "boats", "shopfronts", "terraces")


def chunks(world: dict) -> dict[tuple[int, int], dict]:
    """Tile -> {"buildings", "trees", "vehicles", "barriers", "boats", "shopfronts", "terraces"}, each list in world.json's relative
    order (a stable sort by tile keeps it). An optional key whose list would be empty is left out
    (readers default it)."""
    tagged = (
        [(tile_of(*anchor(b)), "buildings", b) for b in world.get("buildings", [])]
        + [(tile_of(*t["pos"]), "trees", t) for t in world.get("trees", [])]
        + [(tile_of(*v["pos"]), "vehicles", v) for v in world.get("vehicles", [])]
        + [(tile_of(*barrier_anchor(w)), "barriers", w) for w in world.get("barriers", [])]
        + [(tile_of(*b["pos"]), "boats", b) for b in world.get("boats", [])]
        + [(tile_of(*s["pos"]), "shopfronts", s) for s in world.get("shopfronts", [])]
        + [(tile_of(*anchor({"footprint": t["polygon"]})), "terraces", t) for t in world.get("terraces", [])]
    )
    by_tile = sorted(tagged, key=lambda item: item[0])
    return {
        tile: {
            kind: objs
            for kind in CHUNK_KEYS
            for objs in [[obj for _, k, obj in items if k == kind]]
            if objs or kind not in OPTIONAL_KEYS
        }
        for tile, items in ((tile, list(group)) for tile, group in groupby(by_tile, key=lambda item: item[0]))
    }


def minimap(world: dict, path: Path) -> None:
    from PIL import Image, ImageDraw  # only `split` needs Pillow

    (x0, y0), (x1, y1) = world["bounds"]["min"], world["bounds"]["max"]
    size = (math.ceil(x1 - x0), math.ceil(y1 - y0))
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    # 1 px per metre, pixel (0, 0) at the north-west corner of `bounds`.
    for b in world["buildings"]:
        ring = [(x - x0, y1 - y) for x, y in b["footprint"]]
        draw.polygon(ring, fill=MAP_FILL.get(b["kind"], MAP_HOUSE), outline=MAP_OUTLINE, width=1)
    image.save(path, optimize=True)


def split(world_path: Path, stream: Path) -> None:
    world = json.loads(world_path.read_text(encoding="utf-8"))
    stream.mkdir(parents=True, exist_ok=True)
    for stale in (f for f in stream.iterdir() if f.is_file() and STREAM_FILE.match(f.name)):
        stale.unlink()

    base = {k: v for k, v in world.items() if k not in CHUNK_KEYS}
    (stream / "base.json").write_text(compact(base), encoding="utf-8")
    tiles = chunks(world)
    for (i, j), content in tiles.items():
        (stream / f"c_{i}_{j}.json").write_text(compact(content), encoding="utf-8")
    minimap(world, stream / "map.png")
    print(
        f"split {len(world['buildings'])} buildings, {len(world['trees'])} trees, "
        f"{len(world.get('vehicles', []))} vehicles, {len(world.get('barriers', []))} barriers into {len(tiles)} tiles"
    )


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:10]


def manifest(stream: Path) -> None:
    def tile_key(name: str) -> tuple[int, int]:
        m = CHUNK_DATA.match(name)
        return (int(m.group(1)), int(m.group(2)))

    data = sorted((tile_key(f.name), f) for f in stream.iterdir() if CHUNK_DATA.match(f.name))
    tiles = {
        f"{i}_{j}": {
            "data": file_hash(f),
            "model": file_hash(model) if (model := stream / f"c_{i}_{j}.glb").exists() else None,
        }
        for (i, j), f in data
    }
    content = {
        "tile": int(TILE),
        "base": file_hash(stream / "base.json"),
        "map": file_hash(stream / "map.png"),
        "far": file_hash(stream / "far.glb"),
        "tiles": tiles,
    }
    # The distant backdrop (crop_dem.py): its heights image and where it lies, when built.
    if (stream / "backdrop.png").exists():
        meta = json.loads((stream / "backdrop.json").read_text(encoding="utf-8"))
        content["backdrop"] = {"image": file_hash(stream / "backdrop.png")} | {k: meta[k] for k in ("origin", "cell", "cols", "rows", "landmarks")}
    (stream / "manifest.json").write_text(compact(content), encoding="utf-8")
    print(f"manifest: {len(tiles)} tiles, {sum(1 for t in tiles.values() if t['model'])} with models")


def main(args: list[str]) -> None:
    match args:
        case ["split", world_path, stream]:
            split(Path(world_path), Path(stream))
        case ["manifest", stream]:
            manifest(Path(stream))
        case _:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
