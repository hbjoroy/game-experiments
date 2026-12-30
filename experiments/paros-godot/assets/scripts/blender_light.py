"""Bakes the sky's and the sun's indirect light of the town and of the home's rooms into light maps.

  blender -b -P assets/scripts/blender_light.py -- <day|evening> town 4096 32
  blender -b -P assets/scripts/blender_light.py -- <day|evening> home 1024 256

(rooms get their light through small windows: they need a smaller map and many more samples), or
`sky` for the picture of the sky alone, or `develop` to make the maps again from the last bakes.

Reads the meshes build_town.py left in assets/cache/town/ and the HDRI of that time of day. Writes
  godot/textures/sky_<time>.webp          the sky without its sun, north in the middle of its edges
  godot/textures/light_<time>_sky.webp    light of the sky, with every bounce
  godot/textures/light_<time>_sun.webp    light of the sun after its first bounce
  godot/textures/home_<time>_{sky,sun}.webp    the same for the rooms (blender_home.py)
  godot/data/light_<time>.json            the sun's direction and colour, and the scale of both maps
The maps hold sqrt(irradiance / pi / scale): what a white surface there would send back. Direct sun is
left to the game's own lamp, so its shadows can fall on people, cars and leaves.
"""

import ctypes
import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from town import colours  # noqa: E402
from town.mesh import load  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CACHE, GODOT = ROOT / "assets/cache", ROOT / "godot"
# HDRI, where its sun is (fraction of the width, degrees up), where ours shall be (compass degrees), and
# the haze of a summer sea, which the dry highland these skies were taken over lacks: overhead, and at the
# horizon (radiance).
TIMES = {
    "day": {"hdri": "qwantani_mid_morning_puresky", "sun_at": (0.600, 40.3), "azimuth": 96.0, "haze": ((0.03, 0.06, 0.115), (0.34, 0.46, 0.60))},
    "evening": {"hdri": "qwantani_late_afternoon_puresky", "sun_at": (0.600, 19.1), "azimuth": 279.0, "haze": ((0.02, 0.035, 0.065), (0.34, 0.33, 0.33))},
}
GROUND = np.array([colours.GROUND[k] for k in ("asphalt", "concrete", "quay", "crazy", "tiles", "dirt", "gravel", "dry_grass", "concrete_old")])


def pixels(path) -> np.ndarray:
    """An image file as height x width x 4, top row first, raw values."""
    im = bpy.data.images.load(str(path))
    im.colorspace_settings.name = "Non-Color" if path.suffix == ".png" else im.colorspace_settings.name
    a = np.empty(im.size[0] * im.size[1] * 4, np.float32)
    im.pixels.foreach_get(a)
    a = a.reshape(im.size[1], im.size[0], 4)[::-1].copy()
    bpy.data.images.remove(im)
    return a


def write(path, a, kind, **settings):
    """Save height x width x 3 linear values (top row first) as they are."""
    h, w, _ = a.shape
    im = bpy.data.images.new(path.stem, w, h, alpha=False, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    full = np.ones((h, w, 4), np.float32)
    full[..., :3] = a[::-1]
    im.pixels.foreach_set(full.ravel())
    s = bpy.context.scene
    f = s.render.image_settings
    s.view_settings.view_transform = "Raw"
    f.file_format, f.color_mode = kind, "RGB"
    for k, v in settings.items():
        setattr(f, k, v)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save_render(str(path), scene=s)
    bpy.data.images.remove(im)


def prepare_sky(name, t):
    """The sky turned so that its left edge looks north and east is a quarter in, without its sun;
    and the light the sun itself gives (irradiance on a surface facing it)."""
    a = pixels(CACHE / "hdris" / f"{t['hdri']}.hdr")[..., :3]
    h, w, _ = a.shape
    a = np.roll(a, round((t["azimuth"] / 360 - t["sun_at"][0]) * w), axis=1)
    theta = (np.arange(h) + 0.5) / h * math.pi
    phi = (np.arange(w) + 0.5) / w * 2 * math.pi
    solid = np.sin(theta)[:, None] * (math.pi / h) * (2 * math.pi / w)
    up = math.radians(t["sun_at"][1])
    az = math.radians(t["azimuth"])
    sun = np.array([math.sin(az) * math.cos(up), math.cos(az) * math.cos(up), math.sin(up)])
    d = np.stack([np.sin(theta)[:, None] * np.sin(phi), np.sin(theta)[:, None] * np.cos(phi), np.repeat(np.cos(theta)[:, None], w, 1)], 2)
    near = (d @ sun) > math.cos(math.radians(2.4))
    ring = ((d @ sun) > math.cos(math.radians(3.4))) & ~near
    calm = np.minimum(a, a[ring].max(0))
    beam = ((a - calm) * solid[..., None])[near].sum(0)
    overhead, low = (np.array(v) for v in t["haze"])
    calm = (calm + overhead + low * np.exp(-np.abs(math.pi / 2 - theta) * 5.5)[:, None, None]).astype(np.float32)
    # The picture of the sky: roots of light in 8 bits like the baked maps, with a grain of noise so
    # that a clear sky shows no steps. The sun itself is drawn by the sky's shader.
    top = float(np.percentile(calm.max(2), 99.0)) * 1.1  # nearer the sun the shader's glare takes over
    grain = np.random.default_rng(1).triangular(-1, 0, 1, (h, w, 1)) / 255
    write(GODOT / "textures" / f"sky_{name}.webp", np.clip(np.sqrt(np.clip(calm / top, 0, 1)) + grain, 0, 1), "WEBP", quality=95, color_depth="8")
    calm_path = CACHE / f"sky_{name}_calm.exr"
    write(calm_path, calm, "OPEN_EXR", color_depth="16", exr_codec="ZIP")
    sky = (calm * solid[..., None] * np.maximum(np.cos(theta), 0)[:, None, None]).sum((0, 1))
    print("sun irradiance", beam, "sky irradiance", sky)
    return sun, beam, sky, calm_path, top


def albedo(mat, d, maps):
    n = len(d["p"])
    c = d["c"]
    if mat == "TownPaint" or mat.startswith("Room"):
        return c[:, :3]
    if mat == "TownGlass":
        return np.full((n, 3), 0.05, np.float32)
    if mat == "TownGround":
        a, window = maps
        x = np.clip((d["p"][:, 0] - window[0]) / (window[2] - window[0]) * a.shape[1], 0, a.shape[1] - 1).astype(int)
        y = np.clip((window[3] + d["p"][:, 2]) / (window[3] - window[1]) * a.shape[0], 0, a.shape[0] - 1).astype(int)
        w = a[y, x]
        return w @ GROUND[:8] + (1 - np.clip(w.sum(1, keepdims=True), 0, 1)) * GROUND[8]
    if mat == "TownLand":
        return c[:, :3]
    if mat in colours.PLAIN:
        return np.tile(np.array(colours.PLAIN[mat], np.float32), (n, 1))
    table = np.array([colours.WALLS[k] for k in range(11)] + [colours.WHITE] * 6)
    return table[np.clip(np.round(c[:, 0] * 16).astype(int), 0, 16)]


def mesh_object(name, p, i, colour, light, material):
    """An object from arrays in the game's frame."""
    me = bpy.data.meshes.new(name)
    v = np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1).astype(np.float32)
    tri = i[:, ::-1].astype(np.int32)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(tri.size)
    me.loops.foreach_set("vertex_index", tri.ravel())
    me.polygons.add(len(tri))
    me.polygons.foreach_set("loop_start", np.arange(0, tri.size, 3, dtype=np.int32))
    me.update(calc_edges=True)
    at = me.color_attributes.new("albedo", "FLOAT_COLOR", "POINT")
    rgba = np.ones((len(v), 4), np.float32)
    rgba[:, :3] = colour
    at.data.foreach_set("color", rgba.ravel())
    if light is not None:
        uv = me.uv_layers.new(name="light")
        q = light[tri.ravel()].copy()
        q[:, 1] = 1 - q[:, 1]
        uv.data.foreach_set("uv", q.astype(np.float32).ravel())
    me.materials.append(material)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def material(name, target=None, see_through=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    n.clear()
    out, bsdf, col = n.new("ShaderNodeOutputMaterial"), n.new("ShaderNodeBsdfDiffuse"), n.new("ShaderNodeVertexColor")
    col.layer_name = "albedo"
    l.new(col.outputs["Color"], bsdf.inputs["Color"])
    if see_through:
        mix, clear = n.new("ShaderNodeMixShader"), n.new("ShaderNodeBsdfTransparent")
        mix.inputs[0].default_value = see_through
        l.new(bsdf.outputs[0], mix.inputs[1])
        l.new(clear.outputs[0], mix.inputs[2])
        l.new(mix.outputs[0], out.inputs[0])
    else:
        l.new(bsdf.outputs[0], out.inputs[0])
    if target:
        t = n.new("ShaderNodeTexImage")
        t.image = target
        n.active = t
    return m


def blockers(placed, solid, leafy):
    """Boxes and balls where cars and trees stand, so the ground is darker under them."""
    boxes = {"hatch_a": (4.0, 1.78, 1.45), "hatch_b": (3.6, 1.69, 1.45), "saloon": (4.2, 1.78, 1.42), "suv": (3.62, 1.72, 1.45), "pickup": (4.16, 1.75, 1.3), "van": (4.43, 1.85, 1.85)}
    crowns = {"olive": (3.6, 2.0, 1.7), "tamarisk": (4.0, 2.2, 1.9), "broadleaf": (4.6, 2.3, 2.1), "palm": (5.6, 2.2, 0.9), "pine": (7.0, 2.6, 2.4), "araucaria": (9.0, 2.6, 6.0)}
    ps, qs, cs, kinds = [], [], [], []
    ball = []
    for r in range(5):
        for s in range(8):
            q0, q1, a0, a1 = r * math.pi / 5, (r + 1) * math.pi / 5, s * math.pi / 4, (s + 1) * math.pi / 4
            e = lambda q, a: (math.sin(q) * math.cos(a), math.cos(q), math.sin(q) * math.sin(a))
            ball += [e(q0, a0), e(q1, a0), e(q1, a1), e(q0, a0), e(q1, a1), e(q0, a1)]
    ball = np.array(ball)
    cube = np.array([(x, y, z) for x, y, z in [(-1, 0, -1), (1, 0, -1), (1, 0, 1), (-1, 0, -1), (1, 0, 1), (-1, 0, 1), (-1, 1, -1), (1, 1, 1), (1, 1, -1), (-1, 1, -1), (-1, 1, 1), (1, 1, 1), (-1, 0, -1), (-1, 1, -1), (1, 1, -1), (-1, 0, -1), (1, 1, -1), (1, 0, -1), (-1, 0, 1), (1, 1, 1), (-1, 1, 1), (-1, 0, 1), (1, 0, 1), (1, 1, 1), (-1, 0, -1), (-1, 0, 1), (-1, 1, 1), (-1, 0, -1), (-1, 1, 1), (-1, 1, -1), (1, 0, -1), (1, 1, 1), (1, 0, 1), (1, 0, -1), (1, 1, -1), (1, 1, 1)]], float)
    hard, soft = [], []
    for model, items in placed["groups"].items():
        group, name = model.split("/")
        for x, y, z, turn, sx, sy, sz, *_ in items:
            if group == "vehicles" and name in boxes:
                long, wide, high = boxes[name]
                p = cube * (long / 2, high - 0.28, wide / 2) + (0, 0.28, 0)
                c, s = math.cos(turn), math.sin(turn)
                hard.append(np.stack([p[:, 0] * c + p[:, 2] * s, p[:, 1], -p[:, 0] * s + p[:, 2] * c], 1) + (x, z, -y))
            elif group == "vegetation" and name.split("_")[0] in crowns:
                up, r, half = crowns[name.split("_")[0]]
                soft.append(ball * (r * sx, half * sz, r * sx) + (x, z + up * sz, -y))
            elif name == "hedge":
                p = cube * (1.0 * sx, 1.7 * sz, 0.45 * sy)
                c, s = math.cos(turn), math.sin(turn)
                hard.append(np.stack([p[:, 0] * c + p[:, 2] * s, p[:, 1], -p[:, 0] * s + p[:, 2] * c], 1) + (x, z, -y))
    for name, parts, colour, mat in (("cars", hard, (0.3, 0.3, 0.3), solid), ("crowns", soft, (0.06, 0.09, 0.03), leafy)):
        if parts:
            p = np.concatenate(parts)
            mesh_object(name, p, np.arange(len(p)).reshape(-1, 3), np.tile(colour, (len(p), 1)), None, mat)


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :]
    name, part = argv[0], argv[1]
    if part == "develop":
        return develop(name)
    size, samples = (int(argv[2]), int(argv[3])) if len(argv) > 3 else (4096, 32)
    t = TIMES[name]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    sun, beam, sky, calm, top = prepare_sky(name, t)
    data = GODOT / "data" / f"light_{name}.json"
    if part == "sky":  # only the picture of the sky
        data.write_text(json.dumps(json.loads(data.read_text()) | {"sky_top": round(top, 4)}, indent=1))
        return

    placed = json.loads((GODOT / "data/placements.json").read_text())
    maps = (np.concatenate([pixels(GODOT / f"textures/ground_{k}.png") for k in "ab"], 2), placed["window"])
    other, leafy = material("other"), material("leafy", see_through=0.35)
    targets = {}
    for what, wide in (("light", size if part == "town" else 16), ("home", size if part == "home" else 16)):
        targets[what] = bpy.data.images.new(what, wide, wide, alpha=False, float_buffer=True)
        targets[what].colorspace_settings.name = "Non-Color"
    mine = {k: [] for k in ("p", "i", "a", "l")}
    rest = {k: [] for k in ("p", "i", "a", "l")}
    count = {id(mine): 0, id(rest): 0}
    for path in sorted((CACHE / "town").glob("*.mesh")):
        if path.stem.endswith("_mid"):
            continue  # the same things again, for far away
        if path.stem.startswith("home_"):
            rooms(path, targets["home"])
            continue
        for mat, d in load(path).items():
            colour, own = albedo(mat, d, maps), d["own"][:, 0].astype(bool)
            for box, tri in ((mine, d["i"][own]), (rest, d["i"][~own])):
                if len(tri):
                    used, at = np.unique(tri, return_inverse=True)
                    box["p"].append(d["p"][used])
                    box["a"].append(colour[used])
                    box["l"].append(d["l"][used])
                    box["i"].append(at.reshape(-1, 3) + count[id(box)])
                    count[id(box)] += len(used)
    joined = {k: np.concatenate(v) for k, v in mine.items()}
    surface = mesh_object("lit", joined["p"], joined["i"], joined["a"], joined["l"], material("lit", targets["light"]))
    joined = {k: np.concatenate(v) for k, v in rest.items()}
    mesh_object("rest", joined["p"], joined["i"], joined["a"], None, other)
    blockers(placed, other, leafy)
    sea = np.array([(-3000, -0.02, -3000), (3000, -0.02, -3000), (3000, -0.02, 3000), (-3000, -0.02, 3000)], float)
    mesh_object("sea", sea, np.array([[0, 1, 2], [0, 2, 3]]), np.tile((0.03, 0.06, 0.07), (4, 1)), None, other)

    world = bpy.data.worlds.new("sky")
    scene.world = world
    world.use_nodes = True
    n, l = world.node_tree.nodes, world.node_tree.links
    env, turn, where = n.new("ShaderNodeTexEnvironment"), n.new("ShaderNodeMapping"), n.new("ShaderNodeTexCoord")
    env.image = bpy.data.images.load(str(calm))
    turn.inputs["Rotation"].default_value = (0, 0, -math.pi / 2)
    l.new(where.outputs["Generated"], turn.inputs["Vector"])
    l.new(turn.outputs[0], env.inputs[0])
    background = next(q for q in n if q.type == "BACKGROUND")
    l.new(env.outputs[0], background.inputs[0])
    lamp = bpy.data.lights.new("sun", "SUN")
    lamp.angle = math.radians(0.6)
    lamp.color = tuple(beam / beam.max())
    lamp_object = bpy.data.objects.new("sun", lamp)
    from mathutils import Vector

    lamp_object.rotation_euler = Vector(sun).to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(lamp_object)

    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.device, c.samples, c.use_denoising = "CPU", samples, False
    c.max_bounces, c.diffuse_bounces, c.transparent_max_bounces = 6, 5, 8
    c.sample_clamp_indirect = 20
    bake = scene.render.bake
    bake.use_pass_color, bake.margin, bake.margin_type, bake.use_clear = False, 0, "EXTEND", True
    chosen = [o for o in scene.objects if o.name.startswith("home_")] if part == "home" else [surface]
    for o in scene.objects:
        o.select_set(o in chosen)
    bpy.context.view_layer.objects.active = chosen[0]
    c.max_bounces, c.diffuse_bounces = (10, 9) if part == "home" else (6, 5)
    for kind in ("sky", "sun"):
        start = time.time()
        background.inputs[1].default_value = 1.0 if kind == "sky" else 0.0
        lamp.energy = float(beam.max()) if kind == "sun" else 0.0
        bake.use_pass_direct, bake.use_pass_indirect = kind == "sky", True
        bpy.ops.object.bake(type="DIFFUSE")
        for what, target in ((k, v) for k, v in targets.items() if (k == "home") == (part == "home")):
            wide = target.size[0]
            a = np.empty(wide * wide * 4, np.float32)
            target.pixels.foreach_get(a)
            a = a.reshape(wide, wide, 4)[::-1, :, :3]
            np.save(CACHE / f"bake_{name}_{what}_{kind}.npy", a.astype(np.float16))
            print(f"{what} {kind}: baked, {time.time() - start:.0f} s", flush=True)
    rounded = lambda v, n: [round(float(q), n) for q in v]
    old = json.loads(data.read_text()) if data.exists() else {}
    data.write_text(json.dumps(old | {"sun": rounded((sun[0], sun[2], -sun[1]), 5), "beam": rounded(beam, 4), "sky": rounded(sky, 4), "sky_top": round(top, 4)}, indent=1))
    develop(name)


def develop(name):
    """From the baked light in the cache to the maps the game reads: noise out, square root, 8 bits."""
    scales, rooms_air = {}, np.zeros(3)
    for raw in sorted(CACHE.glob(f"bake_{name}_*_*.npy")):
        what, kind = raw.stem.split("_")[-2:]
        a = np.load(raw).astype(np.float32)
        weight = trust(a)
        a = filled(denoise(a, weight), weight)  # the gaps once more, from clean light
        scale = float(np.percentile(a.max(2), 99.9)) * 1.05
        scales[f"{what}_{kind}"] = round(scale, 4)
        write(GODOT / "textures" / f"{what}_{name}_{kind}.webp", np.sqrt(np.clip(a / scale, 0, 1)), "WEBP", quality=94, color_depth="8")
        if what == "home":  # for people in there: what an average wall gets
            rooms_air += a[weight[..., 0] > 0].mean(0)
        print(f"{what} {kind}: scale {scale:.3f}, mean {a[weight[..., 0] > 0].mean(0)}", flush=True)
    data = GODOT / "data" / f"light_{name}.json"
    data.write_text(json.dumps(json.loads(data.read_text()) | {"scales": scales, "home_air": [round(float(v), 4) for v in rooms_air]}, indent=1))


def rooms(path, target):
    """The home's inside, lit in a map of its own. The bed clothes over the sleeper take light but
    give no shade: they are gone once you are up."""
    for mat, d in load(path).items():
        if mat == "RoomGlass":
            continue
        o = mesh_object(f"{path.stem}_{mat}", d["p"], d["i"], albedo(mat, d, None), d["l"], material(f"{path.stem}_{mat}", target))
        if path.stem == "home_cover":
            o.visible_diffuse = o.visible_glossy = o.visible_transmission = o.visible_shadow = False


def filled(a, weight):
    """The texels with weight, and the gaps between the charts (and in the windows, where shutters and frames
    take the light of the wall they are in) filled in from their surroundings, coarser and coarser."""
    if a.shape[0] <= 4:
        return np.where(weight > 0, a, (a * weight).sum((0, 1)) / max(weight.sum(), 1e-6))
    h, w, _ = a.shape
    quarter = lambda x: x.reshape(h // 2, 2, w // 2, 2, -1).sum((1, 3))
    under = quarter(weight)
    rough = filled((quarter(a * weight) / np.maximum(under, 1e-6)).astype(np.float32), under / 4).repeat(2, 0).repeat(2, 1)
    for axis in (0, 1):  # softly: the filter would keep the squares as if they were drawn
        for by in (1, 2):
            rough = (np.roll(rough, by, axis) + 2 * rough + np.roll(rough, -by, axis)) / 4
    return np.where(weight > 0, a, rough)


def trust(a):
    """1 inside a chart, little at its edge, where a texel is half behind something, 0 where nothing was baked."""
    known = a.max(2) > 1e-6
    inside = known.copy()
    for axis in (0, 1):
        for by in (1, -1):
            inside &= np.roll(known, by, axis)
    return (known * 0.04 + inside * 0.96).astype(np.float32)[..., None]


def denoise(a, weight):
    """Intel's Open Image Denoise, the copy that comes with Blender (which lacks the
    filter for light maps; the one for pictures does well too)."""
    folder = Path(bpy.app.binary_path).resolve().parent / "lib"
    lib = ctypes.CDLL(str(next(f for f in (folder / "libOpenImageDenoise.so.2", folder / "libOpenImageDenoise.so", folder / "OpenImageDenoise.dll") if f.exists())))
    lib.oidnNewDevice.restype = lib.oidnNewFilter.restype = ctypes.c_void_p
    lib.oidnGetDeviceError.restype = ctypes.c_int
    device = ctypes.c_void_p(lib.oidnNewDevice(1))
    lib.oidnCommitDevice(device)
    source = np.ascontiguousarray(filled(a, weight), np.float32)
    result = np.empty_like(source)
    h, w, _ = source.shape
    f = ctypes.c_void_p(lib.oidnNewFilter(device, b"RT"))
    lib.oidnSetFilterBool(f, b"hdr", True)
    lib.oidnSetFilterInt(f, b"maxMemoryMB", 1500)
    for name, image in ((b"color", source), (b"output", result)):
        lib.oidnSetSharedFilterImage(f, name, image.ctypes.data_as(ctypes.c_void_p), 3, *(ctypes.c_size_t(v) for v in (w, h, 0, 0, 0)))
    lib.oidnCommitFilter(f)
    lib.oidnExecuteFilter(f)
    message = ctypes.c_char_p()
    if lib.oidnGetDeviceError(device, ctypes.byref(message)):
        raise RuntimeError(message.value)
    lib.oidnReleaseFilter(f)
    lib.oidnReleaseDevice(device)
    return np.maximum(result, 0)


main()
