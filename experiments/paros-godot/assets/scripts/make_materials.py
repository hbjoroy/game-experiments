#!/usr/bin/env python3
"""Writes godot/materials/Town*.tres: which shader, scans and numbers each surface of the town gets.

    python3 assets/scripts/make_materials.py
"""

import functools
from pathlib import Path

import numpy as np
from PIL import Image

from town import colours

GODOT = Path(__file__).resolve().parents[2] / "godot"
# sRGB colours of the walls by palette index (town/houses.py WALLS).
PALETTE = ["f1efe8", "ece5d6", "dcdad2", "e8dab9", "dcc39c", "cd9b62", "d8a892", "aaa59c", "a9abab", "4f7aa6", "b5a78f"]
# Repeats per metre of the ground's scans, in the order of ground.gdshader.
GROUND = [("asphalt", 0.5), ("concrete", 0.4), ("quay", 0.36), ("crazy", 0.5), ("tiles", 0.7), ("dirt", 0.4), ("gravel", 0.5), ("dry_grass", 0.4), ("concrete_old", 0.35)]


def colour(hexa: str):
    return tuple(round(int(hexa[i : i + 2], 16) / 255, 4) for i in (0, 2, 4))


def value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):  # a texture
        return v
    if isinstance(v, tuple):
        return f"{'Vector4' if len(v) == 4 else 'Color'}({', '.join(map(str, v + ((1,) if len(v) == 3 else ())))})"
    if isinstance(v, list) and len(v[0]) == 4:
        return f"PackedVector4Array({', '.join(str(x) for q in v for x in q)})"
    if isinstance(v, list):
        return f"PackedVector3Array({', '.join(str(x) for q in v for x in q)})"
    return str(v)


def material(name: str, shader: str, **uniforms):
    files = [v for v in uniforms.values() if isinstance(v, str)]
    ids = {f: f"t{k}" for k, f in enumerate(dict.fromkeys(files))}
    lines = [f'[gd_resource type="ShaderMaterial" load_steps={len(ids) + 2} format=3]', "", f'[ext_resource type="Shader" path="res://shaders/{shader}.gdshader" id="s"]']
    lines += [f'[ext_resource type="Texture2D" path="res://textures/{f}" id="{i}"]' for f, i in ids.items()]
    lines += ["", "[resource]", "render_priority = 0", 'shader = ExtResource("s")']
    lines += [f"shader_parameter/{k} = " + (f'ExtResource("{ids[v]}")' if isinstance(v, str) else value(v)) for k, v in uniforms.items()]
    (GODOT / "materials" / f"{name}.tres").write_text("\n".join(lines) + "\n")


@functools.cache
def mean(name: str):
    """The average colour of a scan, linear."""
    a = np.asarray(Image.open(GODOT / f"textures/{name}_col.webp").convert("RGB").resize((256, 256), Image.BOX)) / 255
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4).mean((0, 1))


def towards(name: str, target):
    """The factor that gives a scan the wanted average colour (linear)."""
    return tuple(round(float(v), 3) for v in np.array(target) / mean(name))


def srgb(linear):
    return tuple(round(1.055 * v ** (1 / 2.4) - 0.055, 3) for v in linear)


def scan(name, prefix=""):
    return {f"{prefix}{k}": f"{name}_{k}.webp" for k in ("col", "nor", "orm")}


def main():
    walls = [colour(c) for c in PALETTE]
    # Linear, with a fourth number: an exported game reads lists of Vector4 but not of Vector3 or Color.
    walls = [(*(round(float(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4), 4) for c in wall), 1.0) for wall in walls]
    worn = {"worn_col": "plaster_old_col.webp", "worn_nor": "plaster_old_nor.webp"}
    material("TownStucco", "stucco", palette=walls, tile=0.5, relief=0.9, worn_at=1.0, **scan("stucco", "plain_"), **worn)
    material("TownRender", "stucco", palette=walls, tile=0.45, relief=1.3, worn_at=0.7, **scan("render", "plain_"), **worn)
    material("TownRoof", "stucco", palette=walls, tile=0.4, relief=0.7, worn_at=1.5, base_rough=0.05, **scan("plaster", "plain_"), **worn)
    material("TownConcrete", "stucco", palette=walls, tile=0.4, relief=0.8, worn_at=0.6, **scan("concrete", "plain_"), **worn)
    material("TownGround", "ground", map_a="ground_a.png", map_b="ground_b.png", map_wear="ground_wear.webp", window=350.0, tint=[(*towards(n, colours.GROUND[n]), r) for n, r in GROUND], **{f"{k}{i}": f"{n}_{k}.webp" for i, (n, _) in enumerate(GROUND) for k in ("col", "nor", "orm")})
    material("TownPaint", "paint", nor="paint_nor.webp")
    material("TownGlass", "glass")
    material("TownFar", "far", palette=walls)
    material("TownLand", "land", col="dry_grass_col.webp", nor="dry_grass_nor.webp")
    material("TownMarble", "surface", tile=0.8, relief=0.5, rough=0.8, dirt=0.35, tint=srgb(towards("marble", colours.PLAIN["TownMarble"])), **scan("marble"))
    material("TownTiles", "surface", tile=0.7, relief=0.9, dirt=0.3, tint=srgb(towards("tiles", colours.PLAIN["TownTiles"])), **scan("tiles"))
    material("TownWood", "surface", tile=0.7, dirt=0.35, turned=True, **scan("wood"))
    material("TownFabric", "surface", tile=2.5, relief=0.4, dirt=0.15, grey=1.0, glow_through=0.35, **scan("plaster"))
    material("TownReed", "surface", tile=0.7, dirt=0.25, glow_through=0.2, tint=srgb(towards("reed", colours.PLAIN["TownReed"])), **scan("reed"))
    material("TownKerb", "surface", tile=0.5, relief=0.8, dirt=0.35, tint=srgb(towards("concrete", colours.PLAIN["TownKerb"])), **scan("concrete"))
    material("TownLine", "line", col="concrete_col.webp", orm="asphalt_orm.webp")
    material("TownQuayWall", "surface", tile=0.35, relief=1.2, dirt=0.4, waterline=0.05, tint=srgb(towards("concrete_old", colours.PLAIN["TownQuayWall"])), **scan("concrete_old"))
    material("TownStone", "surface", painted=0.0, tile=0.5, relief=1.3, dirt=0.2, tint=srgb(towards("stone_wall", colours.PLAIN["TownStone"])), **scan("stone_wall"))
    material("TownSoil", "surface", tile=0.6, tint=srgb(towards("dirt", colours.PLAIN["TownSoil"])), **scan("dirt"))
    material("TownRock", "rock", tile=0.42, relief=1.1, tint=srgb(towards("rock", colours.PLAIN["TownRock"])), **scan("rock"))
    material("TownSign", "sign", sheet="signs.png")
    material("Sea", "sea", waves="waves.png")
    # The rooms of the home: painted by vertex colour, `kind` as in room.gdshader.
    room = lambda name, scanned, **more: material("Room" + name, "room", **scan(scanned), grain="oak_col.webp", **more)
    room("Wall", "stucco", tile=0.8, relief=0.35, rough=1.0, own=0.6)
    room("Matte", "plaster", tile=1.2, relief=0.3, rough=0.9, own=0.3)
    room("Satin", "paint", tile=1.0, relief=0.10, rough=0.45, own=0.0, wooden=1.0)
    room("Door", "paint", tile=0.8, relief=0.35, rough=0.5, own=0.15, wooden=1.0)
    room("Terrazzo", "terrazzo", tile=0.5, relief=0.6, rough=0.35, own=1.0)
    room("FloorTile", "tiles", tile=1.0, relief=0.8, rough=0.6, own=0.8)
    room("Cloth", "linen", tile=3.7, relief=0.8, rough=1.0, own=0.8)
    room("Metal", "paint", tile=1.0, relief=0.0, rough=0.3, own=0.0, metal=1.0)
    material("RoomGlass", "pane")


main()
