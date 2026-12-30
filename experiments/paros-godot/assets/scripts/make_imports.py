#!/usr/bin/env python3
"""Tells Godot how to import every texture (its default for a new file is an uncompressed picture for a
menu): block-compressed, with mipmaps, normal maps as such. Run after adding a texture, before
`godot --headless --path godot --import`.

    python3 assets/scripts/make_imports.py
"""

import re
from pathlib import Path

TEXTURES = Path(__file__).resolve().parents[2] / "godot/textures"


# Never seen from near enough to show 2048 pixels.
SMALLER = ("veg_pot_", "veg_shrub_", "veg_oleander_", "veg_bark_", "veg_pine_")


def settings(name: str) -> dict:
    lossless = name.startswith(("noise", "waves"))
    fine = name.startswith(("light_", "home_", "ground_", "signs", "sky_")) or name.endswith("_col.webp")
    return {
        "compress/mode": 0 if lossless else 2,
        "compress/high_quality": "true" if fine else "false",
        "compress/normal_map": 1 if "_nor." in name else 2,
        "mipmaps/generate": "false" if name.startswith(("light_", "home_", "sky_")) else "true",
        "mipmaps/limit": -1,
        "process/size_limit": 1024 if name.startswith(SMALLER) else 0,
        "roughness/mode": 1,
        "process/fix_alpha_border": "false",
        "detect_3d/compress_to": 0,
    }


def main():
    for f in sorted(TEXTURES.iterdir()):
        if f.suffix not in (".webp", ".png", ".exr"):
            continue
        want = settings(f.name)
        path = f.with_name(f.name + ".import")
        text = path.read_text() if path.exists() else '[remap]\n\nimporter="texture"\ntype="CompressedTexture2D"\n\n[deps]\n\nsource_file="res://textures/%s"\n\n[params]\n\n' % f.name
        new = text
        for k, v in want.items():
            line = f"{k}={v}"
            new = re.sub(rf"^{re.escape(k)}=.*$", line, new, flags=re.M) if re.search(rf"^{re.escape(k)}=", new, re.M) else new.rstrip("\n") + f"\n{line}\n"
        if new != text or not path.exists():
            path.write_text(new)
            print("set", path.name)


main()
