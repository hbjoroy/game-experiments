#!/usr/bin/env python3
"""Turn the cached scans into the game's texture sets (needs Pillow and numpy).

    python3 assets/scripts/make_textures.py [name ...]

For every entry of `textures` in assets/source/cc0.json: `godot/textures/<name>_col.webp` (sRGB
colour), `_nor.webp` (OpenGL normal map) and `_orm.webp` (red occlusion, green roughness, blue
height; none of these surfaces is a metal).
"""

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / "godot" / "textures"


def load(folder: Path, role: str, size: int, mode: str) -> Image.Image | None:
    path = next(iter(folder.glob(f"{role}.*")), None)
    if path is None:
        return None
    im = Image.open(path)
    if mode == "L" and im.mode.startswith("I"):
        im = Image.fromarray((np.asarray(im).astype(np.float32) / 257).astype(np.uint8))
    return im.convert(mode).resize((size, size), Image.LANCZOS)


def stretch(im: Image.Image) -> Image.Image:
    a = np.asarray(im).astype(np.float32)
    lo, hi = np.percentile(a, (1, 99))
    return Image.fromarray(np.clip((a - lo) / max(hi - lo, 1) * 255, 0, 255).astype(np.uint8))


def main() -> None:
    wanted = set(sys.argv[1:])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, item in json.loads((ROOT / "source" / "cc0.json").read_text())["textures"].items():
        if wanted and name not in wanted:
            continue
        folder, size = ROOT / "cache" / "textures" / name, item["out"]
        load(folder, "col", size, "RGB").save(OUT / f"{name}_col.webp", quality=86, method=6)
        load(folder, "nor", size, "RGB").save(OUT / f"{name}_nor.webp", quality=90, method=6)
        white = Image.new("L", (size, size), 255)
        grey = Image.new("L", (size, size), 128)
        orm = Image.merge("RGB", (
            load(folder, "ao", size, "L") or white,
            load(folder, "rough", size, "L") or white,
            stretch(load(folder, "disp", size, "L") or grey),
        ))
        orm.save(OUT / f"{name}_orm.webp", quality=86, method=6)
        print(name, sum((OUT / f"{name}_{m}.webp").stat().st_size for m in ("col", "nor", "orm")) // 1024, "kB")


if __name__ == "__main__":
    main()
