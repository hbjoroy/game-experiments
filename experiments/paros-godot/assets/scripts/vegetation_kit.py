"""Helpers of blender_vegetation.py: scan reader, mesh buffer, twig atlas bake, branch growth, export.

Runs inside Blender's Python (numpy only). One part runs in the system Python, which has Pillow:

    python3 -I assets/scripts/vegetation_kit.py encode <in.npy> <out.webp> <quality>
"""

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

try:
    import bpy
except ModuleNotFoundError:  # the `encode` step in the system Python
    bpy = None

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "assets" / "cache"
WORK = CACHE / "veg"
TEXTURES = ROOT / "godot" / "textures"
MODELS = ROOT / "godot" / "models" / "vegetation"
THREADS = 2


# --- small vector helpers -----------------------------------------------------------------------


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def frame(axis, normal):
    """Rotation whose columns are x (side), y = `axis` and z as near to `normal` as it can be."""
    y = unit(axis)
    x = np.cross(y, normal)
    x = np.cross(y, [0.3, 0.5, 0.8]) if np.linalg.norm(x) < 1e-5 else x
    x = unit(x)
    return np.stack([x, y, np.cross(x, y)], axis=1)


def turn(v, axis, angle):
    """Rotate vector `v` about the unit vector `axis`."""
    v, axis = np.asarray(v, float), unit(axis)
    c, s = math.cos(angle), math.sin(angle)
    return v * c + np.cross(axis, v) * s + axis * np.dot(axis, v) * (1 - c)


def lin(r, g, b):
    """An sRGB colour (0..255) as linear light."""
    c = np.array([r, g, b], float) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def smooth(lo, hi, x):
    t = np.clip((np.asarray(x, float) - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


# --- mesh buffer --------------------------------------------------------------------------------


class Buf:
    """A growing triangle mesh with one material name, normal, uv and colour per vertex."""

    def __init__(self):
        self.parts, self.count, self.box = [], 0, None

    def each(self, cell):
        """Go through the atlas cells; what is drawn outside the current cell is dropped."""
        for name, (x, y, w, h) in cell.items():
            self.box = np.array([x + 0.005, y + 0.001, x + w - 0.005, y + h - 0.01])  # room for the mipmaps
            yield name, x, y, w, h
        self.box = None

    def add(self, v, f, uv, mat, n=None, c=(1, 1, 1, 1)):
        v, f = np.asarray(v, float), np.asarray(f, int)
        if self.box is not None:
            f = f[((v[:, :2] > self.box[:2]) & (v[:, :2] < self.box[2:])).all(1)[f].all(1)]
        n = np.zeros_like(v) if n is None else np.broadcast_to(n, v.shape)
        c = np.broadcast_to(np.asarray(c, float), (len(v), 4))
        self.parts.append((v, f + self.count, np.asarray(uv, float), n, c, [mat] * len(f)))
        self.count += len(v)

    def joined(self):
        v, f, uv, n, c = (np.concatenate([p[i] for p in self.parts]) for i in range(5))
        return v, f, uv, n, c, sum((p[5] for p in self.parts), [])

    def object(self, name, normals=True):
        """A Blender object; material slots carry only names."""
        v, f, uv, n, c, mats = self.joined()
        names = sorted(set(mats))
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(v))
        me.vertices.foreach_set("co", v.astype(np.float32).ravel())
        me.loops.add(f.size)
        me.loops.foreach_set("vertex_index", f.astype(np.int32).ravel())
        me.polygons.add(len(f))
        me.polygons.foreach_set("loop_start", np.arange(0, f.size, 3, dtype=np.int32))
        me.uv_layers.new(name="UVMap").uv.foreach_set("vector", uv[f.ravel()].astype(np.float32).ravel())
        me.color_attributes.new("COLOR_0", "FLOAT_COLOR", "POINT").data.foreach_set("color", c.astype(np.float32).ravel())
        for m in names:
            me.materials.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
        me.polygons.foreach_set("material_index", np.array([names.index(m) for m in mats], np.int32))
        me.update(calc_edges=True)
        me.validate()
        if normals:
            me.normals_split_custom_set_from_vertices(unit(n).astype(np.float32))
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def grid_faces(rows, cols):
    i = (np.arange(rows - 1)[:, None] * cols + np.arange(cols - 1)[None]).ravel()
    return np.concatenate([np.stack([i, i + 1, i + cols + 1], 1), np.stack([i, i + cols + 1, i + cols], 1)])


def tube(path, radii, sides, u_tiles=1.0, v_scale=1.0, v0=0.0):
    """A tapering tube along `path`: vertices, faces, uv (u around, v along in metres) and normals."""
    path, radii = np.asarray(path, float), np.broadcast_to(radii, len(path)).astype(float)
    t = unit(np.gradient(path, axis=0))
    side = [unit(np.cross(t[0], [0.31, 0.92, 0.12] if abs(t[0][2]) > 0.8 else [0, 0, 1]))]
    for d in t[1:]:
        side.append(unit(side[-1] - d * np.dot(side[-1], d)))
    side = np.array(side)
    other = np.cross(t, side)
    a = np.linspace(0, 2 * math.pi, sides + 1)
    n = side[:, None] * np.cos(a)[None, :, None] + other[:, None] * np.sin(a)[None, :, None]
    v = path[:, None] + n * radii[:, None, None]
    along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]) + v0
    uv = np.stack(np.broadcast_arrays(a[None] / (2 * math.pi) * u_tiles, along[:, None] * v_scale), -1)
    return v.reshape(-1, 3), grid_faces(len(path), sides + 1), uv.reshape(-1, 2), n.reshape(-1, 3)


def strip(length, width, rows, cols, curl=0.0, fold=0.0, twist=0.0, taper=None):
    """A bent rectangle growing along +y with its face to +z: vertices, faces, uv, normals.

    `curl` bends the tip back by that angle, `fold` lifts both long edges into a V (radians)."""
    t, s = np.linspace(0, 1, rows), np.linspace(-1, 1, cols)
    fine = np.linspace(0, 1, 40)
    a = curl * fine
    y = np.interp(t, fine, np.concatenate([[0], np.cumsum(np.cos(a[1:]))]) / 39) * length
    z = np.interp(t, fine, np.concatenate([[0], np.cumsum(-np.sin(a[1:]))]) / 39) * length
    w = width / 2 * (np.ones(rows) if taper is None else np.interp(t, np.linspace(0, 1, len(taper)), taper))
    up = np.stack([np.zeros(rows), np.sin(curl * t), np.cos(curl * t)], 1)
    side = np.stack([np.cos(twist * t), np.zeros(rows), np.zeros(rows)], 1) + up * np.sin(twist * t)[:, None]
    lift = np.cross(side, np.stack([np.zeros(rows), np.cos(curl * t), -np.sin(curl * t)], 1))
    v = np.stack([np.zeros(rows), y, z], 1)[:, None] + side[:, None] * (s[None, :, None] * w[:, None, None] * math.cos(fold))
    v = v + lift[:, None] * (np.abs(s)[None, :, None] * w[:, None, None] * math.sin(fold))
    n = unit(lift[:, None] * math.cos(fold) - side[:, None] * (np.sign(s)[None, :, None] * math.sin(fold)))
    uv = np.stack(np.broadcast_arrays((s[None] + 1) / 2, t[:, None]), -1)
    return v.reshape(-1, 3), grid_faces(rows, cols), uv.reshape(-1, 2), n.reshape(-1, 3)


# --- scans --------------------------------------------------------------------------------------


def scan_parts(name, material=""):
    """Yield (positions with z up, uv, triangles) of every part of a cached glTF whose material name
    contains `material` (or equals it, written `=name`)."""
    base = CACHE / "models" / name
    doc = json.loads((base / f"{name}.gltf").read_text())
    raw = (base / doc["buffers"][0]["uri"]).read_bytes()

    def read(i):
        a, k = doc["accessors"][i], {"SCALAR": 1, "VEC2": 2, "VEC3": 3}
        kind = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        start = doc["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(raw, kind, a["count"] * k[a["type"]], start).reshape(-1, k[a["type"]])

    for node in (n for n in doc["nodes"] if "mesh" in n):
        for p in doc["meshes"][node["mesh"]]["primitives"]:
            title = doc["materials"][p["material"]]["name"]
            if material in title or material == "=" + title:
                x, y, z = read(p["attributes"]["POSITION"]).astype(float).T
                uv = read(p["attributes"]["TEXCOORD_0"]).astype(float) * [1, -1] + [0, 1]
                yield np.stack([x, -z, y], 1), uv, read(p["indices"]).reshape(-1, 3).astype(int)


def load_pixels(path, size=None):
    """An image file as float rows from the bottom up, in its stored (not linearised) values."""
    im = bpy.data.images.load(str(path))
    im.colorspace_settings.name = "Non-Color"
    if size:
        im.scale(*size)
    w, h = im.size
    out = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(out)
    bpy.data.images.remove(im)
    return out.reshape(h, w, 4)


def scan_image(name, role, part=""):
    """The path of a scan's texture, for example role `diff` of part `leaves`."""
    folder = CACHE / "models" / name / "textures"
    found = [p for p in sorted(folder.glob(f"*{part}_{role}_*k.jpg"))]
    return min(found, key=lambda p: len(p.name))


def uv_mask(name, material, size):
    """Which texels the scan's leaf triangles use, so a leaf can be cut out of its texture."""
    mask = np.zeros((size, size), bool)
    for _, uv, tri in scan_parts(name, material):
        t = np.unique(np.round(uv[tri].reshape(-1, 6) * size, 1), axis=0).reshape(-1, 3, 2)
        for a, b, c in t:
            lo = np.floor(np.min([a, b, c], 0)).astype(int).clip(0, size - 1)
            hi = np.ceil(np.max([a, b, c], 0)).astype(int).clip(0, size - 1)
            x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1) + 0.5, np.arange(lo[1], hi[1] + 1) + 0.5)
            area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(area) < 1e-9:
                continue
            p = ((b[0] - x) * (c[1] - y) - (b[1] - y) * (c[0] - x)) / area
            q = ((c[0] - x) * (a[1] - y) - (c[1] - y) * (a[0] - x)) / area
            mask[lo[1]:hi[1] + 1, lo[0]:hi[0] + 1] |= (p >= -0.02) & (q >= -0.02) & (p + q <= 1.02)
    return mask


# --- textures -----------------------------------------------------------------------------------


def half(a):
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4


def fill_holes(colour, alpha):
    """Spread colour under the transparent area (push-pull), so mips get no dark or white fringe."""
    levels = [(colour * alpha[..., None], alpha)]
    while levels[-1][1].shape[0] > 1 and levels[-1][1].shape[1] > 1:
        levels.append((half(levels[-1][0]), half(levels[-1][1])))
    full = levels[-1][0] / np.maximum(levels[-1][1], 1e-6)[..., None]
    for c, a in reversed(levels[:-1]):
        up = full.repeat(2, 0).repeat(2, 1)
        k = np.clip(a * 4, 0, 1)[..., None]
        full = c / np.maximum(a, 1e-6)[..., None] * k + up * (1 - k)
    return full


def noise(size, seed, power=1.6):
    """Tiling cloud noise, 0..1."""
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(size), np.fft.fftfreq(size)))
    f[0, 0] = 1
    a = np.fft.ifft2(np.exp(2j * np.pi * np.random.default_rng(seed).random((size, size))) / f ** power * (f < 0.5)).real
    a -= a.mean()
    return np.clip(0.5 + a / a.std() / 5, 0, 1)


def save_webp(name, pixels, quality):
    """Write float pixels (rows from the bottom up) as godot/textures/<name>.webp."""
    WORK.mkdir(parents=True, exist_ok=True)
    TEXTURES.mkdir(parents=True, exist_ok=True)
    raw = WORK / f"{name}.npy"
    np.save(raw, (np.clip(pixels, 0, 1)[::-1] * 255 + 0.5).astype(np.uint8))
    out = TEXTURES / f"{name}.webp"
    subprocess.run(["python3", "-I", __file__, "encode", str(raw), str(out), str(quality)], check=True)
    raw.unlink()
    print(f"  {out.name} {pixels.shape[1]}x{pixels.shape[0]} {out.stat().st_size // 1024} kB")


def encode(raw, out, quality):
    from PIL import Image

    half_done = Path(raw).with_suffix(".webp")  # Godot may be importing: never show it half a file
    Image.fromarray(np.load(raw)).save(half_done, quality=int(quality), method=6, exact=True)
    half_done.replace(out)


# --- baking a twig atlas ------------------------------------------------------------------------


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def packed_image(name, pixels, colour):
    im = bpy.data.images.new(name, pixels.shape[1], pixels.shape[0], alpha=True, float_buffer=False)
    im.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    im.alpha_mode = "CHANNEL_PACKED"
    im.pixels.foreach_set(pixels.astype(np.float32).ravel())
    im.pack()
    return im


def bake_material(mat, spec, role):
    """Emission material that shows one map (`col`, `nor` or `orm`) of a twig part.

    `spec`: img, nor (images or None), back (linear colour of the underside or None), rough, glow."""
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    def link(sock, val):
        nt.links.new(val, sock) if isinstance(val, bpy.types.NodeSocket) else setattr(sock, "default_value", val)

    def node(kind, *inputs, op=None):
        n = nt.nodes.new(kind)
        if op:
            n.operation = op
        for sock, val in zip(n.inputs, inputs):
            link(sock, val)
        return n

    def mix(kind, a, b, fac=1.0):
        n = nt.nodes.new("ShaderNodeMix")
        n.data_type, n.blend_type = "RGBA", kind
        for i, val in ((0, fac), (6, a), (7, b)):
            link(n.inputs[i], val)
        return n.outputs[2]

    def picture(im):
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = im
        return n

    tint = nt.nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "COLOR_0"
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    tex = picture(spec["img"]) if spec.get("img") else None
    if role == "col":
        out = mix("MULTIPLY", tex.outputs[0], tint.outputs[0]) if tex else tint.outputs[0]
        if spec.get("back") is not None:
            under = mix("MULTIPLY", (*spec["back"], 1), tint.outputs[0])
            out = mix("MIX", out, under, node("ShaderNodeMath", geo.outputs["Backfacing"], 0.8, op="MULTIPLY").outputs[0])
    elif role == "nor":
        n = geo.outputs["Normal"]
        if spec.get("nor"):
            n = node("ShaderNodeNormalMap", 0.8, picture(spec["nor"]).outputs[0]).outputs[0]
        out = node("ShaderNodeVectorMath", n, (0.5,) * 3, (0.5,) * 3, op="MULTIPLY_ADD").outputs[0]
    else:
        ao = node("ShaderNodeAmbientOcclusion", (1, 1, 1, 1), spec.get("ao", 0.06))
        ao.samples = 3
        ao = ao.outputs["AO"]
        out = node("ShaderNodeCombineColor", ao, spec.get("rough", 0.6), spec.get("glow", 1.0)).outputs[0]
    shown = node("ShaderNodeEmission", out).outputs[0]
    if tex:
        cut = node("ShaderNodeMath", tex.outputs[1], 0.5, op="GREATER_THAN").outputs[0]
        shown = node("ShaderNodeMixShader", cut, nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], shown).outputs[0]
    nt.links.new(shown, nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])


def render_flat(width, height, metres, samples):
    """Render the scene from +z with an orthographic camera whose lower left corner is the origin."""
    sc = bpy.context.scene
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    sc.collection.objects.link(cam)
    cam.data.type, cam.data.clip_end = "ORTHO", 50
    cam.data.ortho_scale = metres
    cam.location = (metres * min(1, width / height) / 2, metres * min(1, height / width) / 2, 10)
    sc.camera = cam
    sc.render.engine = "CYCLES"
    sc.cycles.device, sc.cycles.samples, sc.cycles.use_denoising = "CPU", samples, False
    sc.cycles.max_bounces, sc.cycles.transparent_max_bounces, sc.cycles.pixel_filter_type = 0, 24, "BLACKMAN_HARRIS"
    sc.cycles.filter_width = 1.1
    sc.render.film_transparent, sc.render.threads_mode, sc.render.threads = True, "FIXED", THREADS
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = width, height, 100
    sc.view_settings.view_transform = "Raw"
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_mode, sc.render.image_settings.color_depth = "RGBA", "32"
    WORK.mkdir(parents=True, exist_ok=True)
    out = WORK / f"bake_{os.getpid()}.exr"
    sc.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    pixels = load_pixels(out)
    out.unlink()
    bpy.data.objects.remove(cam)
    return pixels


def bake_atlas(name, buf, specs, size, metres, samples=14, shade=0.45, grow=1.15, quality=(88, 84, 80)):
    """Render the twigs in `buf` (laid out in the plane z=0) into the three maps of an atlas.

    `size` is (width, height) in pixels, `metres` the longer side in metres, `specs` maps the material
    names in `buf` to bake_material specs, `shade` darkens colour by the twig's own occlusion."""
    ob = buf.object(name, normals=False)
    ob.data.polygons.foreach_set("use_smooth", np.ones(len(ob.data.polygons), bool))
    maps = {}
    for role in ("col", "nor", "orm"):
        for slot in ob.data.materials:
            bake_material(slot, specs[slot.name], role)
        px = render_flat(*size, metres, samples)
        maps[role] = (px[..., :3] / np.maximum(px[..., 3:], 1e-4), px[..., 3])
    alpha = maps["col"][1]
    solid = np.clip(alpha, 0, 1) * (alpha > 0.02)
    ao = maps["orm"][0][..., :1]
    col = to_srgb(fill_holes(maps["col"][0] * (1 - shade * (1 - np.clip(ao, 0, 1))), solid))
    save_webp(f"{name}_col", np.dstack([col, np.clip(alpha * grow, 0, 1)]), quality[0])
    save_webp(f"{name}_nor", half(fill_holes(maps["nor"][0], solid)), quality[1])
    save_webp(f"{name}_orm", half(fill_holes(maps["orm"][0], solid)), quality[2])
    bpy.data.objects.remove(ob)


# --- growing branches ---------------------------------------------------------------------------


class Tree:
    """Branch nodes: `pos`, `parent` (index, -1 at a root) and, after `thicken`, `radius`."""

    def __init__(self, pos, parent):
        self.pos, self.parent = np.asarray(pos, float), np.asarray(parent, int)
        self.radius = np.zeros(len(self.pos))

    @staticmethod
    def of_paths(paths):
        """Start a tree from polylines; each begins at a new root."""
        pos, parent = [], []
        for path in paths:
            parent += [-1] + list(range(len(pos), len(pos) + len(path) - 1))
            pos += list(path)
        return Tree(pos, parent)

    def grow(self, goals, step, reach, kill, pull=(0, 0, 0), wander=0.1, rng=None, most=5000, bare=-1.0):
        """Space colonisation: nodes near the goals grow toward them until every goal is
        reached. Nodes lower than `bare` metres never sprout."""
        pos, parent = list(self.pos), list(self.parent)
        goals = np.asarray(goals, float)
        d = np.linalg.norm(goals[:, None] - self.pos[None], axis=2)
        d[:, self.pos[:, 2] < bare] = np.inf
        near, dist = d.argmin(1), d.min(1)
        tried = {}
        while len(goals) and len(pos) < most:
            live = dist < reach
            if not live.any():
                break
            start = len(pos)
            for i in np.unique(near[live]):
                pulls = unit(goals[live & (near == i)] - pos[i])
                axis = unit(pulls.sum(0) + np.asarray(pull) + rng.normal(0, wander, 3))
                key = (i, *np.round(axis, 1))
                if key in tried:
                    axis = unit(pulls[0] + rng.normal(0, 0.3, 3))
                tried[key] = True
                pos.append(pos[i] + axis * step)
                parent.append(int(i))
            fresh = np.linalg.norm(goals[:, None] - np.array(pos[start:])[None], axis=2)
            better = fresh.min(1) < dist
            near = np.where(better, fresh.argmin(1) + start, near)
            dist = np.minimum(dist, fresh.min(1))
            keep = dist > kill
            goals, near, dist = goals[keep], near[keep], dist[keep]
        self.pos, self.parent = np.array(pos), np.array(parent)
        return self

    def children(self):
        out = [[] for _ in self.pos]
        for i, p in enumerate(self.parent):
            if p >= 0:
                out[p].append(i)
        return out

    def thicken(self, tip, power):
        """Pipe model: a branch carries the summed area of what grows from it."""
        area = np.zeros(len(self.pos))
        for i in range(len(self.pos) - 1, -1, -1):
            area[i] = area[i] or tip ** power
            if self.parent[i] >= 0:
                area[self.parent[i]] += area[i]
        self.radius = area ** (1 / power)
        return self

    def smooth(self, rounds=2):
        kids = self.children()
        for _ in range(rounds):
            p = self.pos.copy()
            for i, k in enumerate(kids):
                if self.parent[i] >= 0 and k:
                    big = max(k, key=lambda j: self.radius[j])
                    p[i] = self.pos[i] / 2 + (self.pos[self.parent[i]] + self.pos[big]) / 4
            self.pos = p
        return self

    def limbs(self):
        """Node index lists, one per continuous limb; side limbs begin at the node they leave."""
        kids, out = self.children(), []
        todo = [(i, [i]) for i in np.flatnonzero(self.parent < 0)]
        while todo:
            i, line = todo.pop()
            while kids[i]:
                order = sorted(kids[i], key=lambda j: -self.radius[j])
                todo += [(j, [i, j]) for j in order[1:]]
                i = order[0]
                line.append(i)
            out.append(line)
        return out

    def axis(self, i):
        return unit(self.pos[i] - self.pos[self.parent[i]]) if self.parent[i] >= 0 else np.array([0, 0, 1.0])


def thin_out(path, radii, slack):
    """Drop the points a tube does not need: keep those that bend it by more than `slack` radii."""
    keep, last = [0], 0
    for i in range(1, len(path) - 1):
        a, b = path[last], path[i + 1]
        off = np.linalg.norm(np.cross(unit(b - a), path[last + 1:i + 1] - a), axis=1)
        if off.max() > slack * min(radii[i], 0.03) or i - last > 5:
            keep.append(i)
            last = i
    return keep + [len(path) - 1]


def limb_mesh(buf, tree, mat, tile, shrink=0.75, least=0.0, sides=((0.13, 13), (0.08, 9), (0.045, 7), (0.02, 5), (0.009, 4), (0, 3)), slack=0.35, flare=0.0, uv_box=None, lumps=0.0):
    """Clothe the limbs of `tree` in tubes. `tile`: metres per texture repeat; `flare` widens the foot, `lumps` makes
    thick wood uneven."""
    for line in tree.limbs():
        r = tree.radius[line].copy()
        if tree.parent[line[0]] >= 0 or line[0] == line[-1]:
            r[0] = r[min(1, len(r) - 1)]
        if len(line) < 2 or r.max() < least:
            continue
        r[-1] *= shrink * 0.6
        path = tree.pos[line]
        keep = thin_out(path, r, slack)
        path, r = path[keep], r[keep]
        r = r * (1 + flare * np.exp(-np.maximum(path[:, 2], 0) / 0.22)) if flare else r
        n = next(s for least_r, s in sides if r[0] >= least_r)
        around = max(1, round(2 * math.pi * r[0] / tile))
        v, f, uv, nor = tube(path, r, n, around, 1 / tile, line[0] * 0.37 % 1)
        if lumps and r[0] > 0.05:  # old trunks are not round
            a, z = uv[:, 0] / around * 2 * math.pi, v[:, 2]
            v = v + nor * (lumps * np.repeat(r, n + 1) * (np.sin(2 * a + 1.1 * z) + 0.7 * np.sin(3 * a - 1.9 * z + 1) + 0.5 * np.sin(5 * a + 0.6 * z)))[:, None]
        if uv_box:  # a strip of an atlas that repeats only upward
            uv = np.stack([uv_box[0] + (uv[:, 0] % 1.0001) * uv_box[1], uv[:, 1]], 1)
        sway = np.repeat(limb_sway(r), n + 1)
        buf.add(v, f, uv, mat, nor, np.stack([sway, sway * 0, sway * 0 + 1, sway * 0 + 1], 1))


def limb_sway(radius):
    """Thick wood stands still, twigs move."""
    return 0.55 * np.clip(1 - np.sqrt(np.asarray(radius) / 0.07), 0, 1)


# --- cards --------------------------------------------------------------------------------------


class Sheet:
    """The cells of a baked atlas, with the outline of what is drawn in each."""

    def __init__(self, name, metres, cells):
        self.metres, self.cells = metres, cells
        alpha = load_pixels(TEXTURES / f"veg_{name}_col.webp")[..., 3] > 0.3
        self.scale = alpha.shape[1] / metres if alpha.shape[1] >= alpha.shape[0] else alpha.shape[0] / metres
        self.size = np.array([alpha.shape[1], alpha.shape[0]])
        self.alpha = alpha

    def outline(self, cell, rows, turned=False):
        """For `rows` levels: the height, left and right edge (metres, from the cell's middle foot)."""
        x, y, w, h = self.cells[cell]
        a, b = (np.array([x, y]) * self.scale).astype(int), (np.array([x + w, y + h]) * self.scale).astype(int)
        part = self.alpha[a[1]:b[1], a[0]:b[0]]
        used = np.flatnonzero(part.any(1))
        top = (used.max() + 2) / self.scale
        level = np.linspace(0, top, rows)
        band = np.clip((level * self.scale).astype(int), 0, len(part) - 1)
        left, right = [], []
        for i in range(rows):
            some = part[band[max(i - 1, 0)]:band[min(i + 1, rows - 1)] + 1].any(0)
            at = np.flatnonzero(some)
            left.append((at.min() - 2) / self.scale - w / 2 if len(at) else -0.01)
            right.append((at.max() + 2) / self.scale - w / 2 if len(at) else 0.01)
        return level, np.clip(left, -w / 2, 0), np.clip(right, 0, w / 2)


def card(sheet, cell, at, axis, face, scale=1.0, curl=0.3, cup=0.35, rows=4, flip=False, foot=0.0, flat=False):
    """A bent card (`flat`: without the middle fold) with one twig: vertices, faces, uv, normals and the fraction along the twig."""
    level, left, right = sheet.outline(cell, rows)
    x, y, w, _ = sheet.cells[cell]
    t = level / level[-1]
    s = np.stack([left, right] if flat else [left, (left + right) / 2, right], 1)
    uv = np.stack([x + w / 2 + s, np.broadcast_to(y + level[:, None], s.shape)], -1) * sheet.scale / sheet.size
    mid = (left + right)[:, None] / 2
    half_w = (right - left)[:, None] / 2
    fold = np.array([-1.0, 1.0] if flat else [-1.0, 0.0, 1.0])
    px = (mid + (s - mid) * math.cos(cup)) * (-1 if flip else 1)
    fine = np.linspace(0, 1, 30)
    yy = np.interp(t, fine, np.concatenate([[0], np.cumsum(np.cos(curl * fine[1:]))]) / 29) * level[-1]
    zz = np.interp(t, fine, np.concatenate([[0], np.cumsum(-np.sin(curl * fine[1:]))]) / 29) * level[-1]
    v = np.stack([px, yy[:, None] - foot + 0 * px, zz[:, None] - np.abs(fold) * half_w * math.sin(cup)], -1)
    n = unit(np.stack([fold * math.sin(cup) * (-1 if flip else 1) + 0 * px, np.sin(curl * t)[:, None] + 0 * px, np.cos(curl * t)[:, None] + 0 * px], -1))
    m = frame(axis, face)
    f = grid_faces(rows, len(fold))
    return (v.reshape(-1, 3) * scale) @ m.T + at, f[:, ::-1] if flip else f, uv.reshape(-1, 2), n.reshape(-1, 3) @ m.T, np.repeat(t, len(fold))


# --- light in the crown -------------------------------------------------------------------------


def blur(a, rounds):
    for _ in range(rounds):
        for ax in range(3):
            p = np.concatenate([a.take([0], ax), a, a.take([-1], ax)], ax)
            n = a.shape[ax]
            a = (p.take(range(n), ax) + 2 * p.take(range(1, n + 1), ax) + p.take(range(2, n + 2), ax)) / 4
    return a


class Canopy:
    """Leaf area per volume on a grid: gives smooth crown normals and how much sky reaches a point."""

    def __init__(self, v, f, cell, cover=0.4):
        a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
        area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2 * cover
        self.cell = cell
        self.low = v.min(0) - 4 * cell
        shape = np.ceil((v.max(0) + 4 * cell - self.low) / cell).astype(int) + 1
        grid = np.zeros(shape)
        for w in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (0.34, 0.33, 0.33)):
            i = ((a * w[0] + b * w[1] + c * w[2] - self.low) / cell).astype(int)
            np.add.at(grid, tuple(i.T), area / 4)
        self.density = blur(grid / cell ** 3, 1)

    def at(self, field, p):
        i = np.clip(((p - self.low) / self.cell).astype(int), 0, np.array(field.shape[:3]) - 1)
        return field[tuple(i.T)]

    def normals(self, v, centre, squash, lumps=3, local=0.55):
        """Outward direction at `v`: away from the crown's centre, bent by the clumps around."""
        g = np.stack(np.gradient(-blur(self.density, lumps)), -1)
        g = np.stack([blur(g[..., i], 1) for i in range(3)], -1)
        round_ = unit((v - centre) / np.asarray(squash))
        return unit(round_ * (1 - local) + unit(self.at(g, v)) * local)

    def sky(self, v, floor=0.12, rays=26, reach=None):
        """The share of sky light that gets through the leaves to each point."""
        k = np.arange(rays) + 0.5
        z = 1 - 1.25 * k / rays
        a = k * 2.39996
        dirs = np.stack([np.sqrt(1 - z ** 2) * np.cos(a), np.sqrt(1 - z ** 2) * np.sin(a), z], 1)
        weight = 0.4 + 0.6 * np.clip(z, 0, 1)
        reach = reach or np.linalg.norm(np.array(self.density.shape)) * self.cell / 2
        steps = np.arange(0.7, reach / self.cell, 1.0) * self.cell
        out = np.zeros(len(v))
        for d, w in zip(dirs, weight):
            depth = sum(self.at(self.density, v + d * s) for s in steps) * self.cell
            out += w * np.exp(-0.5 * depth)
        return floor + (1 - floor) * out / weight.sum()


def phase(v, size=1.7):
    """A smooth pseudo random wind phase, equal for a twig and the wood it sits on."""
    x, y, z = (np.asarray(v) / size).T
    return 0.5 + 0.25 * np.sin(2.1 * x + 1.3 * y + 0.7) + 0.25 * np.sin(1.7 * y - 1.1 * x + 1.9 * z)


def finish(buf, name, centre=None, squash=(1, 1, 1), cell=0.18, round_=0.7, local=0.55, lumps=3, floor=0.15, cover=0.4, wood_dark=1.0):
    """Give leaves crown normals, write sway, phase, open sky and card tone into the colours, and export."""
    v, f, uv, n, c, mats = buf.joined()
    tone = np.random.default_rng(1).random(len(buf.parts)).repeat([len(p[0]) for p in buf.parts])
    leaf_tri = np.array([m.startswith("Leaf") for m in mats])
    is_leaf = np.zeros(len(v), bool)
    is_leaf[f[leaf_tri].ravel()] = True
    crown = Canopy(v, f[leaf_tri], cell, cover)
    centre = v[is_leaf].mean(0) if centre is None else np.asarray(centre, float)
    out = crown.normals(v, centre, squash, lumps, local)
    keep = (c[:, 3] < 0.5) | ~is_leaf  # alpha 0 marks vertices that keep their own normal
    facing = np.sign((n * out).sum(1, keepdims=True)) + 0.0
    bent = unit(n * np.where(facing == 0, 1, facing) * (1 - round_) + out * round_)
    n = np.where(keep[:, None], n, bent)
    sky = crown.sky(v + out * np.where(is_leaf, 0.4 * cell, 0)[:, None], floor)
    sky = np.where(is_leaf, sky, sky ** wood_dark)
    c = np.stack([c[:, 0], phase(v), np.clip(sky * c[:, 2], 0, 1), tone], 1)
    done = Buf()
    done.parts, done.count = [(v, f, uv, n, c, mats)], len(v)
    return export(done, name)


def export(buf, name):
    MODELS.mkdir(parents=True, exist_ok=True)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    ob = buf.object(name)
    WORK.mkdir(parents=True, exist_ok=True)
    half_done, path = WORK / f"{name}.glb", MODELS / f"{name}.glb"
    bpy.ops.export_scene.gltf(filepath=str(half_done), export_format="GLB", export_yup=True, export_normals=True, export_tangents=False, export_materials="EXPORT",
                              export_vertex_color="NAME", export_vertex_color_name="COLOR_0", export_all_vertex_colors=False, export_image_format="NONE", export_animations=False)
    half_done.replace(path)
    v = buf.joined()[0]
    size = " x ".join(f"{x:.2f}" for x in v.max(0) - v.min(0))
    print(f"  {name}: {len(ob.data.polygons)} triangles, {len(ob.data.materials)} surfaces, {size} m, {path.stat().st_size // 1024} kB")
    return ob


def scan_trunk(name, material, triangles, scale):
    """A decimated scan part: vertices (scaled), triangles, uv and normals."""
    buf = Buf()
    for v, uv, f in scan_parts(name, material):
        if len(f) and material:
            buf.add(v, f, uv, "scan")
    ob = buf.object("scan", normals=False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    weld = ob.modifiers.new("weld", "WELD")
    weld.merge_threshold = 0.0005
    dec = ob.modifiers.new("dec", "DECIMATE")
    dec.ratio, dec.use_collapse_triangulate = triangles / len(ob.data.polygons), True
    for m in ("weld", "dec"):
        bpy.ops.object.modifier_apply(modifier=m)
    me = ob.data
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    me.calc_loop_triangles()
    corner = np.array([t.loops[:] for t in me.loop_triangles]).ravel()
    index = np.array([lp.vertex_index for lp in me.loops])[corner]
    co, no, st = np.empty(len(me.vertices) * 3), np.empty(len(me.vertices) * 3), np.empty(len(me.loops) * 2)
    me.vertices.foreach_get("co", co)
    me.vertices.foreach_get("normal", no)
    me.uv_layers[0].uv.foreach_get("vector", st)
    whole = np.hstack([co.reshape(-1, 3)[index] * scale, no.reshape(-1, 3)[index], st.reshape(-1, 2)[corner]])
    rows, back = np.unique(np.round(whole, 5), axis=0, return_inverse=True)
    bpy.data.objects.remove(ob)
    return rows[:, :3], back.reshape(-1, 3), rows[:, 6:], rows[:, 3:6]


if __name__ == "__main__" and sys.argv[1:2] == ["encode"]:
    encode(*sys.argv[2:5])
