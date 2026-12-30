"""Writes the people's textures (godot/models/people/textures/*.webp) and their import settings.

    python3 assets/scripts/make_people_textures.py <MPFB data directory> assets/source/people.json godot/models/people

Skins, hair and garments come from MakeHuman's CC0 asset packs; each is written once however many
people wear it. A garment that a recipe gives a `colour` is reduced to its light and shade, and the
colour is multiplied in by the material (looks.json, written by blender_people.py, says which). The
tiling detail maps (pores, weave, folds) are made here from noise: they are our own.

Needs Pillow and numpy.
"""

import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from people_rig import only_cc0  # noqa: E402

QUALITY = 88
FINE = ("toigo_halter_dress_midi", "toigo_camisole_top", "toigo_shift_dress")  # a pattern to see up close
PRINTED = ("toigo_long_full_skirt",)  # a loud print: hardly any of it is kept
PLAIN = ("namuhekam_male_polo_shirt",)  # its maps hold little but noise at the seams
IMPORT = """[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=2
compress/high_quality={fine}
compress/normal_map={normal}
mipmaps/generate=true
process/fix_alpha_border={alpha}
detect_3d/compress_to=0
"""


def save(image: Image.Image, out: str, name: str, normal: bool = False, fine: bool = False) -> None:
    path = os.path.join(out, f"{name}.webp")
    image.save(path, quality=QUALITY, method=6, exact=True)
    settings = path + ".import"
    if not os.path.exists(settings):
        with open(settings, "w", encoding="utf-8") as f:
            f.write(IMPORT.format(normal=1 if normal else 2, fine="true" if fine else "false", alpha="true" if image.mode == "RGBA" else "false"))
    print(f"textures: {name}.webp {image.size[0]}x{image.size[1]}, {os.path.getsize(path) // 1024} kB")


def folder(data: str, name: str) -> str:
    for sub in ("skins", "hair", "clothes", "eyebrows", "eyelashes", "teeth"):
        path = os.path.join(data, sub, name)
        if os.path.isdir(path):
            return only_cc0(path)
    raise SystemExit(f"no asset {name} under {data}: is its pack installed? (docs/people.md)")


def maps_of(path: str) -> tuple[str, str | None]:
    """The colour image of an asset and, if it has one, its normal map."""
    colour = None
    for file in sorted(os.listdir(path)):
        if file.endswith(".mhmat"):
            with open(os.path.join(path, file), encoding="utf-8", errors="replace") as f:
                lines = [line.split(None, 1) for line in f if line.startswith("diffuseTexture")]
            colour = os.path.join(path, lines[0][1].strip()) if lines else colour
    if colour is None:
        raise SystemExit(f"no colour image in {path}")
    if os.path.basename(path) in PLAIN:
        return colour, None
    normals = [f for f in sorted(os.listdir(path)) if "norm" in f.lower() and "objnorm" not in f.lower() and f.endswith(".png")]
    return colour, os.path.join(path, normals[0]) if normals else None


def to_shade(image: Image.Image, depth: float = 0.6) -> Image.Image:
    """Keep only the light and shade, lifted so that the brightest cloth or hair is near white."""
    px = np.asarray(image.convert("RGBA"), dtype=np.float32) / 255
    luma = px[..., :3] @ [0.2126, 0.7152, 0.0722]
    solid = px[..., 3] > 0.5
    top = float(np.percentile(luma[solid], 80)) if solid.any() else 1.0
    shade = 1 - depth + depth * np.clip(luma / max(top, 1e-3), 0, 1)
    return Image.fromarray((np.dstack([shade, shade, shade, px[..., 3]]) * 255).round().astype(np.uint8), "RGBA")


def tinted(image: Image.Image, colour: str) -> Image.Image:
    px = np.asarray(to_shade(image), dtype=np.float32)
    rgb = np.array([int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)])
    px = px.copy()
    px[..., :3] *= rgb
    return Image.fromarray(px.round().astype(np.uint8), "RGBA")


def opaque(image: Image.Image) -> bool:
    return image.mode != "RGBA" or np.asarray(image.getchannel("A")).min() > 250


def write_worn(data: str, looks: dict, out: str) -> None:
    wanted = {}
    for person in looks.values():
        for role, look in person["surfaces"].items():
            if role not in ("Skin", "Eyes", "Brows"):
                wanted[look["texture"]] = (role, "colour" in look)
    for name, (role, dyed) in sorted(wanted.items()):
        colour, normal = maps_of(folder(data, name))
        size = 1024 if role == "Hair" or name in FINE else 512
        image = Image.open(colour).convert("RGBA").resize((size, size), Image.LANCZOS)
        image = to_shade(image, 0.2 if name in PRINTED else 0.12 if name in PLAIN else 0.6) if dyed else image
        save(image if role == "Hair" or not opaque(image) else image.convert("RGB"), out, f"{name}_col", fine=role == "Hair")
        if normal:
            save(Image.open(normal).convert("RGB").resize((size, size), Image.LANCZOS), out, f"{name}_nor", normal=True)


def write_skins(data: str, looks: dict, out: str) -> None:
    for name in sorted({p["surfaces"]["Skin"]["texture"] for p in looks.values()}):
        save(Image.open(maps_of(folder(data, name))[0]).convert("RGB").resize((1024, 1024), Image.LANCZOS), out, f"{name}_col", fine=True)


def write_faces(data: str, recipes: list[dict], looks: dict, out: str) -> None:
    """Per person, one image for eyebrows and lashes (SLOTS in blender_people.py)."""
    for recipe in recipes:
        if recipe["id"] not in looks:
            continue
        sheet = Image.new("RGBA", (1024, 512), (40, 30, 25, 0))
        hair = recipe["hair"]["colour"]
        parts = [(recipe["eyebrows"], recipe.get("brow_colour", hair), (0, 0)), ("eyelashes01", "#1a1210", (512, 0))]
        for name, colour, corner in parts:
            image = Image.open(maps_of(folder(data, name))[0]).convert("RGBA").resize((512, 512), Image.LANCZOS)
            sheet.paste(tinted(image, colour), corner)
        save(sheet.resize((512, 256), Image.LANCZOS), out, f"{recipe['id']}_brows_col")
    for name in sorted({p["surfaces"]["Eyes"]["texture"] for p in looks.values()}):
        sheet = Image.new("RGB", (1024, 512))
        iris = Image.open(os.path.join(data, "eyes", "materials", f"{name.removeprefix('eyes_')}_eye.png")).convert("RGB")
        teeth = Image.open(maps_of(folder(data, "teeth_base"))[0]).convert("RGB")
        sheet.paste(iris.resize((512, 512), Image.LANCZOS), (0, 0))
        sheet.paste(teeth.resize((512, 512), Image.LANCZOS), (512, 0))
        save(sheet, out, f"{name}_col")


# --- detail maps ---------------------------------------------------------------------------------


def noise(size: int, low: float, high: float, seed: int, stretch: tuple[float, float] = (1.0, 1.0)) -> np.ndarray:
    """Tiling noise with features between `low` and `high` waves across the tile."""
    rng = np.random.default_rng(seed)
    fx = np.fft.fftfreq(size)[None, :] * size * stretch[0]
    fy = np.fft.fftfreq(size)[:, None] * size * stretch[1]
    f = np.hypot(fx, fy)
    band = np.exp(-((f / high) ** 2)) * (1 - np.exp(-((f / low) ** 2))) / np.maximum(f, 1.0) ** 0.5
    field = np.fft.ifft2(np.fft.fft2(rng.standard_normal((size, size))) * band).real
    return field / field.std()


def normals(height: np.ndarray, strength: float) -> Image.Image:
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * strength
    n = np.dstack([-dx, dy, np.ones_like(dx)])  # OpenGL: green points up the image
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return Image.fromarray(((n * 0.5 + 0.5) * 255).round().astype(np.uint8), "RGB")


def write_details(out: str) -> None:
    # Skin: a net of fine creases between pores.
    cells = np.minimum(np.abs(noise(512, 30, 70, 1)), np.abs(noise(512, 30, 70, 2)))
    save(normals(np.minimum(cells, 0.6) + 0.06 * noise(512, 60, 160, 3), 0.55), out, "skin_detail_nor", normal=True)
    # Cloth: a plain weave, 32 threads across the tile, a little uneven.
    size = 512
    y, x = np.mgrid[0:size, 0:size] / size * 32
    x, y = x + 0.06 * noise(size, 2, 9, 4), y + 0.06 * noise(size, 2, 9, 5)
    over = (np.floor(x) + np.floor(y)) % 2
    thread = np.where(over > 0, np.sin(np.pi * (x % 1)) * (0.6 + 0.4 * np.sin(np.pi * (y % 1))), np.sin(np.pi * (y % 1)) * (0.6 + 0.4 * np.sin(np.pi * (x % 1))))
    save(normals(thread + 0.08 * noise(size, 40, 160, 6), 0.9), out, "cloth_weave_nor", normal=True)
    # Cloth: soft creases, longer along the cloth than across it.
    creases = noise(512, 2, 7, 7, (1.0, 0.55)) - 0.8 * np.abs(noise(512, 2, 6, 8, (1.0, 0.5)))
    save(normals(creases, 3.2), out, "cloth_folds_nor", normal=True)


def main() -> None:
    data, source, people = sys.argv[1:4]
    with open(source, encoding="utf-8") as f:
        recipes = json.load(f)["people"]
    with open(os.path.join(people, "looks.json"), encoding="utf-8") as f:
        looks = json.load(f)
    out = os.path.join(people, "textures")
    os.makedirs(out, exist_ok=True)
    write_skins(data, looks, out)
    write_worn(data, looks, out)
    write_faces(data, recipes, looks, out)
    write_details(out)


main()
