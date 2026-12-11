#!/usr/bin/env python3
"""Street textures for Parikia from CC0 photo scans (Poly Haven), tuned to photos of the real town.

Downloads the source scans into assets/source/polyhaven/ (a cache, not committed) and writes
1k JPEGs to assets/export/textures/:

  lane_*      Cycladic flagstones: grey slate/marble slabs with wide whitewashed (lime) joints, the
              paving of Parikia's old-town lanes. Made from `stone_tiles_02` by finding the joints
              in its height map, widening them and painting them with lime.
  asphalt_*   sun-bleached town asphalt (`asphalt_04`)
  concrete_*  brushed concrete of side streets, kerbs and stair treads (`brushed_concrete_03`,
              greyed and lifted to the pale cement grey of the town's poured lanes)
  rock_*      the grey-brown rock of the cliffs and the armour stone along the seafront
              (`rock_face_03`, its colour taken 40% towards grey)
  dirt_*      the bare earth and gravel of the unpaved lots used as car parks (`brown_mud_dry`,
              bleached a third of the way towards pale dust)

Each set has _diff (colour), _nor (OpenGL normal) and _rough. Needs Pillow.

  python3 assets/scripts/make_textures.py
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent
CACHE = ASSETS / "source" / "polyhaven"
OUT = ASSETS / "export" / "textures"
SIZE = 1024
QUALITY = 84

SOURCES = {
    "stone_tiles_02": ("diff", "nor_gl", "rough", "disp"),
    "asphalt_04": ("diff", "nor_gl", "rough"),
    "brushed_concrete_03": ("diff", "nor_gl", "rough"),
    "rock_face_03": ("diff", "nor_gl", "rough"),
    "brown_mud_dry": ("diff", "nor_gl", "rough"),
}

# Colours sampled from Commons photos of Parikia's lanes (see README): lime joints are a warm
# off-white, the flags a cool blue-grey that bleaches pale in the sun.
# Aerial imagery of the lots near the start: light brown earth and pale gravel, drier and paler
# than the scan's damp brown, so the scan is blended this far towards DUST.
DUST = (196, 172, 138)
DUST_SHARE = 0.35
LIME = (236, 234, 226)
FLAG_TINT = (168, 175, 180)
# The concrete scan is a dark, warm brown (mean about (107, 93, 77)). Passed through, and tinted by
# the renderer, it made concrete lanes read as brown earth; the poured lanes in photos of Parikia
# are a pale, slightly warm cement grey. Keep the scan's brush marks (its grain, at reduced
# contrast) and set the colour.
CEMENT = (198, 196, 190)
CEMENT_GRAIN = 0.35


def fetch(asset: str, kind: str) -> Image.Image:
    path = CACHE / f"{asset}_{kind}_1k.jpg"
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        url = f"https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{asset}/{asset}_{kind}_1k.jpg"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 texture-fetch/0.1"})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    return Image.open(path)


def save(img: Image.Image, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img.resize((SIZE, SIZE), Image.LANCZOS).save(OUT / f"{name}.jpg", quality=QUALITY, optimize=True)


def passthrough(asset: str, name: str) -> None:
    for kind, suffix in (("diff", "diff"), ("nor_gl", "nor"), ("rough", "rough")):
        save(fetch(asset, kind).convert("RGB"), f"{name}_{suffix}")


def tileable_filter(img: Image.Image, f: ImageFilter.Filter, pad: int = 16) -> Image.Image:
    """Apply a neighbourhood filter with wrap-around so the result still tiles."""
    w, h = img.size
    big = Image.new(img.mode, (w + 2 * pad, h + 2 * pad))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            big.paste(img, (pad + dx * w, pad + dy * h))
    return big.filter(f).crop((pad, pad, pad + w, pad + h))


def without_islands(mask: Image.Image, min_size: int) -> Image.Image:
    """Drop connected (wrap-around) regions of a mask smaller than `min_size` pixels."""
    w, h = mask.size
    px = mask.load()
    label = [0] * (w * h)
    sizes = {}
    # Flood fill is the clearest tool here; the state is local to this function.
    for start in range(w * h):
        if label[start] or px[start % w, start // w] == 0:
            continue
        n = len(sizes) + 1
        stack, count = [start], 0
        label[start] = n
        while stack:
            k = stack.pop()
            count += 1
            x, y = k % w, k // w
            for nk in ((x + 1) % w + y * w, (x - 1) % w + y * w, x + ((y + 1) % h) * w, x + ((y - 1) % h) * w):
                if not label[nk] and px[nk % w, nk // w]:
                    label[nk] = n
                    stack.append(nk)
        sizes[n] = count
    keep = {n for n, size in sizes.items() if size >= min_size}
    out = Image.new("L", mask.size, 0)
    out.putdata([255 if v in keep else 0 for v in label])
    return out


def cycladic_lane() -> None:
    diff = fetch("stone_tiles_02", "diff").convert("RGB")
    disp = fetch("stone_tiles_02", "disp").convert("L")
    nor = fetch("stone_tiles_02", "nor_gl").convert("RGB")
    rough = fetch("stone_tiles_02", "rough").convert("L")

    # Joints are valleys in the height map: lower than the slabs around them. A high-pass (height
    # minus its blur) finds them whatever the slab's own tilt; small compact islands are pits in
    # a slab, not joints, and are dropped. Then widen them (photos show 5–10 cm of lime between
    # slabs) and soften the edge so the lime looks brushed on, not cut out.
    local = tileable_filter(disp, ImageFilter.GaussianBlur(14), pad=48)
    valley = ImageChops.subtract(local, disp)  # > 0 where lower than the surroundings
    joints = without_islands(valley.point(lambda v: 255 if v > 9 else 0), min_size=1500)
    joints = tileable_filter(joints, ImageFilter.MaxFilter(5))
    joints = tileable_filter(joints, ImageFilter.GaussianBlur(1.6))

    # Flags: desaturate the scan and pull it towards Parikia's blue-grey, keeping its grain.
    grain = ImageOps.autocontrast(ImageOps.grayscale(diff), cutoff=1)
    flags = ImageChops.multiply(Image.merge("RGB", (grain, grain, grain)), Image.new("RGB", diff.size, FLAG_TINT))
    flags = Image.blend(flags, Image.new("RGB", diff.size, (190, 195, 198)), 0.42)
    # Lime: off-white with a little of the stone's grime showing through.
    lime = Image.blend(Image.new("RGB", diff.size, LIME), Image.merge("RGB", (grain, grain, grain)), 0.12)
    save(Image.composite(lime, flags, joints), "lane_diff")

    flat = Image.new("RGB", nor.size, (128, 128, 255))
    save(Image.composite(Image.blend(nor, flat, 0.7), nor, joints), "lane_nor")
    save(Image.composite(Image.new("L", rough.size, 235), rough, joints).convert("RGB"), "lane_rough")


def pale_concrete() -> None:
    diff = fetch("brushed_concrete_03", "diff").convert("RGB")
    grain = ImageOps.autocontrast(ImageOps.grayscale(diff), cutoff=1)
    # Centre the grain on mid-grey, so blending it in shifts the colour neither up nor down on average.
    mean = sum(i * n for i, n in enumerate(grain.histogram())) / (grain.width * grain.height)
    centred = grain.point(lambda v: max(0, min(255, round(128 + v - mean))))
    shade = Image.blend(Image.new("L", diff.size, 128), centred, CEMENT_GRAIN)
    # Overlay-style: base colour scaled by shade/128, so mid-grey grain leaves CEMENT as it is.
    tint = [shade.point(lambda v, c=c: max(0, min(255, round(c * v / 128)))) for c in CEMENT]
    save(Image.merge("RGB", tint), "concrete_diff")
    save(fetch("brushed_concrete_03", "nor_gl").convert("RGB"), "concrete_nor")
    save(fetch("brushed_concrete_03", "rough").convert("RGB"), "concrete_rough")


def paros_rock() -> None:
    diff = fetch("rock_face_03", "diff").convert("RGB")
    save(Image.blend(diff, ImageOps.grayscale(diff).convert("RGB"), 0.4), "rock_diff")
    save(fetch("rock_face_03", "nor_gl").convert("RGB"), "rock_nor")
    save(fetch("rock_face_03", "rough").convert("RGB"), "rock_rough")


def lot_dirt() -> None:
    diff = fetch("brown_mud_dry", "diff").convert("RGB")
    save(Image.blend(diff, Image.new("RGB", diff.size, DUST), DUST_SHARE), "dirt_diff")
    save(fetch("brown_mud_dry", "nor_gl").convert("RGB"), "dirt_nor")
    save(fetch("brown_mud_dry", "rough").convert("RGB"), "dirt_rough")


def main() -> None:
    for asset, kinds in SOURCES.items():
        for kind in kinds:
            fetch(asset, kind)
    cycladic_lane()
    passthrough("asphalt_04", "asphalt")
    pale_concrete()
    paros_rock()
    lot_dirt()
    print(f"wrote {len(list(OUT.glob('*.jpg')))} textures to {OUT}")


if __name__ == "__main__":
    main()
