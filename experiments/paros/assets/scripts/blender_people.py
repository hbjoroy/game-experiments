"""Builds the people (the locals and the player's choices) as rigged glTF characters.

    blender -b -P assets/scripts/blender_people.py -- assets/source/people.json <out dir> [id ...]

Each entry of people.json is a recipe: a body (MakeHuman's macro sliders: gender, age, weight,
muscle), a skin, hair, eyebrows, perhaps a beard, glasses or a hat, and the clothes. The MPFB
add-on (MakeHuman for Blender) morphs the base mesh, fits every piece to that body and binds it
all to its `game_engine` skeleton, so every character shares one set of bone names and the client
animates them all with the same code (web/src/render/people.ts). One <id>.glb per recipe.

Needs Blender 4.2 LTS with the MPFB extension and its asset packs installed: see
docs/characters.md. Everything used is CC0 (the base mesh, targets, skins, and the asset packs
named there).

A recipe piece is either an asset name or {"asset": name, "colour": "#rrggbb", "crop": 0.3}. With
a colour, the piece's texture is reduced to its light and shade and the colour is multiplied in,
so one shirt comes in any colour. With a crop, the piece is cut off below that fraction of the
body's height (0.3 is just above the knee), which turns trousers into shorts. Materials are named after their role (Skin, Hair, Top, ...) so the
client can find them.
"""

import importlib
import json
import os
import struct
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def mpfb(module: str):
    """MPFB installs under the repository it came from: try both."""
    for repo in ("user_default", "blender_org"):
        try:
            return importlib.import_module(f"bl_ext.{repo}.mpfb.{module}")
        except ModuleNotFoundError:
            continue
    raise SystemExit("MPFB is not installed: see docs/characters.md")


TEXTURE_SIZE = {"Skin": 1024, "Eyes": 128, "Brows": 128, "Lashes": 128}
DEFAULT_TEXTURE_SIZE = 512
# Triangle budgets per piece (the body itself is about 24,000).
TRIANGLES = {"Hair": 5000, "Top": 6000, "Bottom": 6000, "Dress": 7000, "Shoes": 2500, "Beard": 1500}
DEFAULT_TRIANGLES = 1500
# Metres a piece is pushed out from the body, so that it is worn over the pieces under it.
LOOSE = {"Top": 0.006}

# Recipe key -> (MPFB asset type, asset sub-directory, material name).
PIECES = {
    "eyebrows": ("Eyebrows", "eyebrows", "Brows"),
    "eyelashes": ("Eyelashes", "eyelashes", "Lashes"),
    "hair": ("Hair", "hair", "Hair"),
    "beard": ("Clothes", "clothes", "Beard"),
    "top": ("Clothes", "clothes", "Top"),
    "bottom": ("Clothes", "clothes", "Bottom"),
    "dress": ("Clothes", "clothes", "Dress"),
    "shoes": ("Clothes", "clothes", "Shoes"),
    "hat": ("Clothes", "clothes", "Hat"),
    "glasses": ("Clothes", "clothes", "Glasses"),
}


def find_asset(data_dir: str, sub: str, name: str, ext: str) -> str:
    hits = [
        os.path.join(root, f)
        for root, _, files in os.walk(os.path.join(data_dir, sub))
        for f in files
        if f == name + ext or (os.path.basename(root) == name and f.endswith(ext))
    ]
    if not hits:
        raise SystemExit(f"no asset {sub}/{name}{ext}: is its asset pack installed? (docs/characters.md)")
    return sorted(hits, key=len)[0]


def srgb_to_linear(hex_colour: str) -> tuple[float, float, float, float]:
    channels = [int(hex_colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    return (*[c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels], 1.0)


def base_colour_image(material: bpy.types.Material):
    """The image feeding the material's base colour, with its node."""
    tree = material.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    links = bsdf.inputs["Base Color"].links
    node = links[0].from_node if links else None
    return (node.image, node, bsdf) if node is not None and node.type == "TEX_IMAGE" and node.image else (None, None, bsdf)


def to_shade(image: bpy.types.Image) -> None:
    """Keep only the texture's light and shade, lifted so the brightest cloth is near white."""
    w, h = image.size
    px = np.empty(w * h * 4, dtype=np.float32)
    image.pixels.foreach_get(px)
    px = px.reshape(-1, 4)
    luma = px[:, 0] * 0.2126 + px[:, 1] * 0.7152 + px[:, 2] * 0.0722
    solid = px[:, 3] > 0.5
    top = float(np.percentile(luma[solid], 90)) if solid.any() else 1.0
    shade = np.clip(luma / max(top, 1e-3), 0.0, 1.0)
    # Soften: a full-contrast shade map makes dyed cloth look dirty.
    shade = 0.45 + 0.55 * shade
    px[:, 0] = px[:, 1] = px[:, 2] = shade
    image.pixels.foreach_set(px.reshape(-1))
    image.update()


def tint(material: bpy.types.Material, colour: str) -> None:
    """Multiply a flat colour into the base colour; the glTF exporter writes it as the factor."""
    image, node, bsdf = base_colour_image(material)
    if image is None:
        bsdf.inputs["Base Color"].default_value = srgb_to_linear(colour)
        return
    to_shade(image)
    tree = material.node_tree
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    mix.inputs[7].default_value = srgb_to_linear(colour)  # B
    tree.links.new(node.outputs["Color"], mix.inputs[6])  # A
    tree.links.new(mix.outputs[2], bsdf.inputs["Base Color"])


def simplify(material: bpy.types.Material, name: str) -> None:
    """Rename, shrink the textures, and drop the maps the client does not need."""
    material.name = name
    tree = material.node_tree
    bsdf = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    for socket in ("Normal", "Specular IOR Level", "Roughness", "Metallic"):
        for link in list(bsdf.inputs[socket].links):
            tree.links.remove(link)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.55 if name == "Skin" else 0.4 if name in ("Eyes", "Glasses") else 0.85
    size = TEXTURE_SIZE.get(name, DEFAULT_TEXTURE_SIZE)
    for node in tree.nodes:
        if node.type == "TEX_IMAGE" and node.image and max(node.image.size) > size:
            # Touch the pixels first: scaling an image Blender has not read yet scrambles it.
            _ = node.image.pixels[0]
            node.image.scale(size, size)
            node.image.pack()


def thin(obj: bpy.types.Object, triangles: int) -> None:
    """Some pieces are modelled far finer than a game needs (a pair of flats with 57,000
    triangles): collapse them to a budget. Weights and UVs survive."""
    count = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    if count <= triangles:
        return
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new("Thin", "DECIMATE")
    modifier.ratio = triangles / count
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def loosen(obj: bpy.types.Object, by: float) -> None:
    """Push a piece outwards along its normals, so that what is worn over something else (a shirt
    over a waistband) stays outside it."""
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new("Loosen", "DISPLACE")
    modifier.strength = by
    modifier.mid_level = 0.0
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def apply_masks(obj: bpy.types.Object) -> None:
    """The body carries helper geometry and the skin hidden under clothes behind MASK modifiers:
    remove those vertices for good."""
    bpy.context.view_layer.objects.active = obj
    for modifier in [m for m in obj.modifiers if m.type == "MASK"]:
        bpy.ops.object.modifier_apply(modifier=modifier.name)


OPAQUE = {"Skin", "Eyes"}


def set_alpha_modes(path: str) -> None:
    """Blender exports every material with an alpha texture as blended, which draws a body in
    the wrong order. Skin and eyes are opaque; everything else (hair cards, lace, lashes) is cut
    out at a threshold, which sorts correctly and still casts shadows."""
    with open(path, "rb") as f:
        data = f.read()
    json_length = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20 : 20 + json_length])
    rest = data[20 + json_length :]
    for material in doc["materials"]:
        if material["name"] in OPAQUE:
            material.pop("alphaMode", None)
        elif material.get("alphaMode") == "BLEND":
            material["alphaMode"] = "MASK"
            material["alphaCutoff"] = 0.35
        material["doubleSided"] = material["name"] not in OPAQUE
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(data[:8] + struct.pack("<I", 12 + 8 + len(text) + len(rest)) + struct.pack("<I", len(text)) + b"JSON" + text + rest)


def piece_of(value) -> tuple[str, str | None, float | None]:
    return (value, None, None) if isinstance(value, str) else (value["asset"], value.get("colour"), value.get("crop"))


CROP_OVERLAP = 0.03  # metres of skin kept under a cropped hem


def crop(garment: bpy.types.Object, human: bpy.types.Object, asset: str, height: float) -> None:
    """Cut a garment off below a height (trousers into shorts), and give the body back the skin
    that the full garment had hidden there."""
    mesh = bmesh.new()
    mesh.from_mesh(garment.data)
    plane = garment.matrix_world.inverted() @ Vector((0.0, 0.0, height))
    bmesh.ops.bisect_plane(mesh, geom=mesh.verts[:] + mesh.edges[:] + mesh.faces[:], plane_co=plane, plane_no=(0.0, 0.0, 1.0), clear_inner=True)
    mesh.to_mesh(garment.data)
    mesh.free()
    hidden = human.vertex_groups.get("Delete." + asset)
    if hidden:
        # Where the body's vertices are now, with its shape keys (the macro sliders) mixed in.
        shaped = human.shape_key_add(name="crop", from_mix=True)
        low = [i for i, point in enumerate(shaped.data) if (human.matrix_world @ point.co).z < height + CROP_OVERLAP]
        human.shape_key_remove(shaped)
        hidden.remove(low)


def build(recipe: dict, out_dir: str) -> None:
    HumanService = mpfb("services.humanservice").HumanService
    TargetService = mpfb("services.targetservice").TargetService
    LocationService = mpfb("services.locationservice").LocationService

    bpy.ops.wm.read_factory_settings(use_empty=True)
    data_dir = LocationService.get_user_data()
    body = recipe["body"]
    macro = TargetService.get_default_macro_info_dict()
    macro.update({k: body[k] for k in ("gender", "age", "weight", "muscle", "proportions", "height", "cupsize", "firmness") if k in body})
    macro["race"] = body.get("race", {"asian": 0.0, "caucasian": 1.0, "african": 0.0})
    human = HumanService.create_human(scale=0.1, macro_detail_dict=macro)

    # The skeleton goes on before the clothes, so that each piece is bound to it as it is fitted.
    HumanService.add_builtin_rig(human, "game_engine", import_weights=True)
    HumanService.set_character_skin(find_asset(data_dir, "skins", recipe["skin"], ".mhmat"), human, skin_type="GAMEENGINE")
    simplify(human.data.materials[0], "Skin")
    if "skin_tone" in recipe:
        # A tan (or pallor) over the skin texture, which keeps its own colour.
        image, node, bsdf = base_colour_image(human.data.materials[0])
        tree = human.data.materials[0].node_tree
        mix = tree.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = srgb_to_linear(recipe["skin_tone"])
        tree.links.new(node.outputs["Color"], mix.inputs[6])
        tree.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    def add(asset_type: str, sub: str, name: str, material_name: str, colour: str | None, crop_at: float | None = None) -> None:
        before = set(bpy.data.objects)
        HumanService.add_mhclo_asset(find_asset(data_dir, sub, name, ".mhclo"), human, asset_type=asset_type, subdiv_levels=0, material_type="GAMEENGINE")
        for obj in set(bpy.data.objects) - before:
            obj.name = material_name
            if crop_at is not None:
                crop(obj, human, name, crop_at * human.dimensions.z)
            thin(obj, TRIANGLES.get(material_name, DEFAULT_TRIANGLES))
            if material_name in LOOSE:
                loosen(obj, LOOSE[material_name])
            for material in obj.data.materials:
                simplify(material, material_name)
                if colour:
                    tint(material, colour)

    add("Eyes", "eyes", "low-poly", "Eyes", None)
    for key, (asset_type, sub, material_name) in PIECES.items():
        if recipe.get(key):
            name, colour, crop_at = piece_of(recipe[key])
            add(asset_type, sub, name, material_name, colour, crop_at)

    TargetService.bake_targets(human)
    apply_masks(human)

    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    rig.name = "Rig"
    human.name = "Body"
    path = os.path.join(out_dir, f"{recipe['id']}.glb")
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_skins=True,
        export_animations=False,
        export_morph=False,
        export_image_format="WEBP",
        export_image_quality=80,
        export_tangents=False,
    )
    set_alpha_modes(path)
    print(f"people: {recipe['id']} -> {path} ({os.path.getsize(path) // 1024} kB, {human.dimensions.z:.2f} m)")


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :]
    source, out_dir, only = args[0], args[1], set(args[2:])
    with open(source, encoding="utf-8") as f:
        recipes = json.load(f)["people"]
    os.makedirs(out_dir, exist_ok=True)
    for recipe in recipes:
        if not only or recipe["id"] in only:
            build(recipe, out_dir)


main()
