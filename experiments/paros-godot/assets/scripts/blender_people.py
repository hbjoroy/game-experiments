"""Builds the people as rigged glTF characters: one <id>.glb per recipe, and looks.json.

    blender -b -t 2 -P assets/scripts/blender_people.py -- assets/source/people.json godot/models/people [id ...]

Each entry of people.json is a recipe: a body (MakeHuman's macro sliders), a skin, hair, eyebrows,
perhaps the colour of a beard, and the clothes. MPFB (MakeHuman for Blender) morphs the base mesh, fits every
piece to that body and weighs it to its `game_engine` skeleton. This script then

- crops, smooths and hems the pieces, and drops the skin that they hide;
- puts everybody on the one skeleton of people_rig.py, turned to face +x, at the recipe's height;
- hands skin weights to the helper bones (twist, half-way joints, skirt, eyes);
- measures how open to the sky each vertex is (ambient occlusion), by casting rays;
- adds four face shapes: `blink`, `jaw`, `smile`, `brows`.

The .glb holds geometry only. What each surface looks like (textures, colours) goes to looks.json,
which scripts/person.gd reads; make_people_textures.py writes the images. Vertex colours: red is
the openness, green how close the hair is (the scalp is shaded towards the hair's colour), blue a
short beard. Only the head has the face shapes, so it is a mesh of its own.

An asset is used only if its own file header says CC0 (people_rig.only_cc0).

Needs Blender with MPFB 2.0.18 and its CC0 asset packs: see docs/people.md.
"""

import importlib
import json
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import people_rig as rig  # noqa: E402

# Recipe key -> (MPFB asset type, asset sub-directory, surface it becomes part of).
PIECES = {
    "eyes": ("Eyes", "eyes", "Eyes"),
    "teeth": ("Teeth", "teeth", "Eyes"),
    "eyebrows": ("Eyebrows", "eyebrows", "Brows"),
    "eyelashes": ("Eyelashes", "eyelashes", "Brows"),
    "hair": ("Hair", "hair", "Hair"),
    "top": ("Clothes", "clothes", "Top"),
    "bottom": ("Clothes", "clothes", "Bottom"),
    "dress": ("Clothes", "clothes", "Dress"),
    "shoes": ("Clothes", "clothes", "Shoes"),
}
ALWAYS = {"eyes": "low-poly", "teeth": "teeth_base", "eyelashes": "eyelashes01"}
# Where a piece's texture sits on the surface's shared image: u offset, v offset, u scale, v scale.
SLOTS = {
    "eyes": (0.0, 0.0, 0.5, 1.0), "teeth": (0.5, 0.0, 0.5, 1.0),
    "eyebrows": (0.0, 0.0, 0.5, 1.0), "eyelashes": (0.5, 0.0, 0.5, 1.0),
}  # fmt: skip
TRIANGLES = {"hair": 9000, "top": 7000, "bottom": 7000, "dress": 9000, "shoes": 4000, "teeth": 900}
CLOTH = ("top", "bottom", "dress")
COARSE = 2500  # a garment with fewer triangles is smoothed
LOOSE = {"top": 0.006, "bottom": 0.002, "dress": 0.002}  # metres pushed out, so it lies over what is under it
CROP_OVERLAP = 0.03  # metres of skin kept above a cropped hem
FACE = ("Skin", "Brows", "Eyes")  # surfaces with the face shapes
SHAPES = {
    "blink": {"eyeBlinkLeft": 1.0, "eyeBlinkRight": 1.0},
    "jaw": {"jawOpen": 1.0},
    "smile": {"mouthSmileLeft": 0.8, "mouthSmileRight": 0.8, "cheekSquintLeft": 0.6, "cheekSquintRight": 0.6},
    "brows": {"browInnerUp": 0.7, "browOuterUpLeft": 0.7, "browOuterUpRight": 0.7},
}
RAYS = 40
RAY_LENGTH = 0.35


def mpfb(module: str):
    """MPFB installs under the repository it came from: try both."""
    for repo in ("user_default", "blender_org"):
        try:
            return importlib.import_module(f"bl_ext.{repo}.mpfb.{module}")
        except ModuleNotFoundError:
            continue
    raise SystemExit("MPFB is not installed: see docs/people.md")


def find_asset(data_dir: str, sub: str, name: str, ext: str) -> str:
    hits = [
        os.path.join(root, f)
        for root, _, files in os.walk(os.path.join(data_dir, sub))
        for f in files
        if f == name + ext or (os.path.basename(root) == name and f.endswith(ext))
    ]
    if not hits:
        raise SystemExit(f"no asset {sub}/{name}{ext}: is its asset pack installed? (docs/people.md)")
    path = sorted(hits, key=len)[0]
    rig.only_cc0(os.path.dirname(path))
    return path


def details(piece) -> dict:
    return {"asset": piece} if isinstance(piece, str) else dict(piece)


# --- shaping the pieces in Blender ---------------------------------------------------------------


def apply(obj: bpy.types.Object, kind: str, **settings) -> None:
    bpy.context.view_layer.objects.active = obj
    modifier = obj.modifiers.new("Step", kind)
    for key, value in settings.items():
        setattr(modifier, key, value)
    bpy.ops.object.modifier_move_to_index(modifier=modifier.name, index=0)
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def triangles(obj: bpy.types.Object) -> int:
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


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
        shaped = human.shape_key_add(name="crop", from_mix=True)
        low = [i for i, point in enumerate(shaped.data) if (human.matrix_world @ point.co).z < height + CROP_OVERLAP]
        human.shape_key_remove(shaped)
        hidden.remove(low)


def hem(garment: bpy.types.Object, depth: float = 0.010, thickness: float = 0.003) -> None:
    """Fold every open edge inwards: a hem you can see the thickness of, instead of a paper edge."""
    mesh = bmesh.new()
    mesh.from_mesh(garment.data)
    mesh.normal_update()
    edges = [e for e in mesh.edges if e.is_boundary]
    inner, inwards = {}, {}
    rim = {v for e in edges for v in e.verts}
    for vertex in rim:
        inside = [(e.other_vert(vertex).co - vertex.co).normalized() for e in vertex.link_edges if not e.is_boundary]
        inwards[vertex] = sum(inside, Vector())
    for vertex in rim:
        # Together with the neighbours along the edge, or a corner would fold into a spike.
        into = sum((inwards[e.other_vert(vertex)] for e in vertex.link_edges if e.is_boundary), inwards[vertex].copy())
        into = into - vertex.normal * into.dot(vertex.normal)
        into = into.normalized() if into.length > 1e-6 else -vertex.normal
        inner[vertex] = (vertex.co + into * depth - vertex.normal * thickness * 2, vertex.co - vertex.normal * thickness)
    for step in (1, 0):
        made = bmesh.ops.extrude_edge_only(mesh, edges=edges)["geom"]
        fresh = [g for g in made if isinstance(g, bmesh.types.BMVert)]
        target = {}
        for vertex in fresh:
            old = next(e.other_vert(vertex) for e in vertex.link_edges if e.other_vert(vertex) in inner)
            target[vertex] = inner[old]
            vertex.co = inner[old][step]
        inner = target
        edges = [g for g in made if isinstance(g, bmesh.types.BMEdge)]
    mesh.to_mesh(garment.data)
    mesh.free()


def shape_piece(obj: bpy.types.Object, human: bpy.types.Object, key: str, piece: dict) -> None:
    if "crop" in piece:
        crop(obj, human, piece["asset"], piece["crop"] * human.dimensions.z)
    if key in CLOTH and triangles(obj) < COARSE:
        apply(obj, "SUBSURF", levels=2 if triangles(obj) < 600 else 1, subdivision_type="CATMULL_CLARK")
    limit = TRIANGLES.get(key)
    if limit and triangles(obj) > limit:
        apply(obj, "DECIMATE", ratio=limit / triangles(obj))
    if key in LOOSE:
        apply(obj, "DISPLACE", strength=LOOSE[key], mid_level=0.0)
    if key in CLOTH:
        hem(obj)


# --- from Blender to arrays ----------------------------------------------------------------------


def to_model(points: np.ndarray) -> np.ndarray:
    """Blender's x left, y back, z up (as MPFB stands people) to x forward, y up, z right."""
    return np.stack([-points[..., 1], points[..., 2], -points[..., 0]], -1)


def kept(obj: bpy.types.Object) -> np.ndarray:
    """Which vertices the MASK modifiers leave (helper geometry and covered skin are masked)."""
    keep = np.ones(len(obj.data.vertices), dtype=bool)
    for modifier in [m for m in obj.modifiers if m.type == "MASK"]:
        group = obj.vertex_groups.get(modifier.vertex_group)
        if group is None:
            continue
        inside = np.array([any(g.group == group.index and g.weight > modifier.threshold for g in v.groups) for v in obj.data.vertices])
        keep &= ~inside if modifier.invert_vertex_group else inside
    return keep


def weights(obj: bpy.types.Object) -> np.ndarray:
    index = {g.index: rig.BONES.index(g.name) for g in obj.vertex_groups if g.name in rig.BONES}
    out = np.zeros((len(obj.data.vertices), len(rig.BONES)))
    for v in obj.data.vertices:
        for g in v.groups:
            if g.group in index:
                out[v.index, index[g.group]] += g.weight
    return out


def extract(obj: bpy.types.Object) -> dict:
    mesh = obj.data
    mesh.calc_loop_triangles()
    world = np.array(obj.matrix_world)
    points = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", points)
    points = points.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
    normals = np.array([v.vector for v in mesh.vertex_normals]) @ np.linalg.inv(world[:3, :3])
    corners = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("loops", corners)
    owner = np.empty(len(mesh.loops), dtype=np.int64)
    mesh.loops.foreach_get("vertex_index", owner)
    uv = np.empty(len(mesh.loops) * 2)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    tris = corners.reshape(-1, 3)
    keep = kept(obj)
    tris = tris[keep[owner[tris]].all(1)]
    return {"points": to_model(points), "normals": rig.unit(to_model(normals)), "tris": tris, "owner": owner, "uv": uv.reshape(-1, 2), "weights": weights(obj)}


def weld(part: dict, slot: tuple | None) -> dict:
    """One vertex per (mesh vertex, UV) pair, and only the vertices in use."""
    corners = part["tris"].reshape(-1)
    key = np.column_stack([part["owner"][corners], np.round(part["uv"][corners] * 16384).astype(np.int64)])
    unique, where = np.unique(key, axis=0, return_inverse=True)
    uv = unique[:, 1:] / 16384
    if slot:
        uv = np.clip(uv, 0.002, 0.998) * [slot[2], slot[3]] + [slot[0], slot[1]]
    source = unique[:, 0]
    picked = {k: v[source] for k, v in part.items() if k in ("points", "normals", "weights", "open", "hair", "beard", "shapes")}
    return picked | {"uv": np.column_stack([uv[:, 0], 1 - uv[:, 1]]), "tris": where.reshape(-1, 3)}


def metres_per_uv(part: dict) -> float:
    """How much cloth one unit of the texture covers, for tiling the weave at its real size."""
    a, b, c = (part["points"][part["owner"][part["tris"][:, k]]] for k in range(3))
    ua, ub, uc = (part["uv"][part["tris"][:, k]] for k in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1).sum()
    e, f = ub - ua, uc - ua
    return float(np.sqrt(area / max(np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]).sum(), 1e-9)))


def tree_of(part: dict) -> BVHTree:
    return BVHTree.FromPolygons(part["points"].tolist(), part["owner"][part["tris"]].tolist())


def layer(outer: dict, inner: dict, gap: float = 0.007, above: float = -1.0) -> None:
    """Lift the outer garment clear of the inner one (not with gap 0), and drop what it hides of it
    `above` a height."""
    under = tree_of(inner)
    for i in np.unique(outer["owner"][outer["tris"]]) if gap else ():
        spot, normal, _, distance = under.find_nearest(Vector(outer["points"][i]), 0.05)
        if spot is not None:
            clear = (outer["points"][i] - np.array(spot)) @ np.array(normal)
            if clear < gap and distance < 0.05:
                # What was further in stays further in, or a folded hem would turn inside out.
                outer["points"][i] += np.array(normal) * (gap * np.exp((clear - gap) / 0.012) - clear)
    over = tree_of(outer)
    hidden = np.zeros(len(inner["points"]), dtype=bool)
    for i in np.unique(inner["owner"][inner["tris"]]):
        start, normal = Vector(inner["points"][i]), Vector(inner["normals"][i])
        # Also from below, so that nothing is missing when one looks up under the hem.
        ways = (normal, (normal + Vector((0, -1.2, 0))).normalized(), (normal + Vector((0, -2.5, 0))).normalized())
        hidden[i] = all(over.ray_cast(start, way, 0.12)[0] is not None for way in ways)
    hidden &= inner["points"][:, 1] > above
    inner["tris"] = inner["tris"][~hidden[inner["owner"][inner["tris"]]].all(1)]


# --- weights for the helper bones ----------------------------------------------------------------


def ramp(x: np.ndarray, a: float, b: float) -> np.ndarray:
    return np.clip((x - a) / (b - a), 0.0, 1.0)


def move(w: np.ndarray, taken: list[str], given: str, share: np.ndarray) -> None:
    for name in taken:
        i = rig.BONES.index(name)
        w[:, rig.BONES.index(given)] += w[:, i] * share
        w[:, i] *= 1 - share


def halve(w: np.ndarray, above: list[str], below: list[str], helper: str) -> None:
    """Where the skin of two bones mixes, let most of it follow a bone that turns half as far."""
    up = w[:, [rig.BONES.index(n) for n in above]].sum(1)
    down = w[:, [rig.BONES.index(n) for n in below]].sum(1)
    shared = np.minimum(up, down) * 0.85
    move(w, above, helper, shared / np.maximum(up, 1e-9))
    move(w, below, helper, shared / np.maximum(down, 1e-9))


def help_joints(w: np.ndarray, points: np.ndarray, head: dict[str, np.ndarray]) -> None:
    for s in rig.SIDES:

        def along(a: str, b: str, s: str = s) -> np.ndarray:
            bone = head[f"{b}_{s}"] - head[f"{a}_{s}"]
            return (points - head[f"{a}_{s}"]) @ bone / (bone @ bone)

        arm = [f"upperarm_twist_0_{s}", f"upperarm_twist_1_{s}", f"upperarm_{s}"]
        fore = [f"lowerarm_{s}", f"lowerarm_twist_1_{s}", f"lowerarm_twist_2_{s}"]
        t = along("upperarm", "lowerarm")
        move(w, [arm[2]], arm[0], 1 - ramp(t, 0.05, 0.5))
        move(w, [arm[2]], arm[1], 1 - ramp(t, 0.5, 0.95))
        t = along("lowerarm", "hand")
        move(w, [fore[0]], fore[1], ramp(t, 0.1, 0.5))
        move(w, [fore[1]], fore[2], ramp(t, 0.5, 0.95))
        halve(w, [f"clavicle_{s}", "spine_03"], arm, f"upperarm_half_{s}")
        halve(w, arm, fore, f"lowerarm_half_{s}")
        halve(w, ["pelvis", "spine_01"], [f"thigh_{s}"], f"thigh_half_{s}")
        halve(w, [f"thigh_{s}"], [f"calf_{s}"], f"calf_half_{s}")


def hang_skirt(w: np.ndarray, points: np.ndarray, head: dict[str, np.ndarray]) -> None:
    """A skirt hangs from a ring of chains round the hips instead of sticking to the legs."""
    hips = (head["thigh_l"] + head["thigh_r"]) / 2
    knee = (head["calf_l"][1] + head["calf_r"][1]) / 2
    hanging = ramp(hips[1] + 0.03 - points[:, 1], 0.0, 0.14)
    hanging = hanging * hanging * (3 - 2 * hanging)
    low = ramp(knee + 0.08 - points[:, 1], 0.0, 0.16)
    turn = np.mod(np.arctan2((points[:, 2] - hips[2]) / 0.15, (points[:, 0] - hips[0]) / 0.11) / (2 * np.pi) * rig.SKIRT, rig.SKIRT)
    first = np.floor(turn).astype(int) % rig.SKIRT
    share = turn - np.floor(turn)
    w *= (1 - hanging)[:, None]
    rows = np.arange(len(w))
    a = np.array([rig.BONES.index(f"skirt_{k}_a") for k in range(rig.SKIRT)])
    b = np.array([rig.BONES.index(f"skirt_{k}_b") for k in range(rig.SKIRT)])
    for k, part in ((first, 1 - share), ((first + 1) % rig.SKIRT, share)):
        np.add.at(w, (rows, a[k]), hanging * part * (1 - low))
        np.add.at(w, (rows, b[k]), hanging * part * low)


def strongest(w: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    order = np.argsort(-w, axis=1)[:, :4]
    top = np.take_along_axis(w, order, 1)
    empty = top.sum(1) < 1e-6
    top[empty], order[empty] = [1, 0, 0, 0], [rig.BONES.index("head"), 0, 0, 0]
    top /= top.sum(1, keepdims=True)
    order[top <= 0] = 0
    return order.astype(np.uint8), top.astype(np.float32)


# --- openness, shapes ----------------------------------------------------------------------------


def openness(parts: dict[str, dict]) -> None:
    """Cast rays from every vertex: red of the vertex colour. Hair lets half of the light through."""
    solid = [p for k, p in parts.items() if k != "hair" and k not in ("eyebrows", "eyelashes", "eyes")]
    offsets = np.cumsum([0] + [len(p["points"]) for p in solid])
    points = np.concatenate([p["points"] for p in solid])
    faces = np.concatenate([p["owner"][p["tris"]] + o for p, o in zip(solid, offsets[:-1], strict=True)])
    body = BVHTree.FromPolygons(points.tolist(), faces.tolist())
    hair = parts.get("hair")
    locks = BVHTree.FromPolygons(hair["points"].tolist(), hair["owner"][hair["tris"]].tolist()) if hair else None
    golden = np.pi * (3 - np.sqrt(5))
    k = np.arange(RAYS)
    radius = np.sqrt((k + 0.5) / RAYS)  # cosine-weighted hemisphere
    disc = np.stack([radius * np.cos(golden * k), radius * np.sin(golden * k), np.sqrt(1 - radius**2)], -1)
    for key, p in parts.items():
        used = np.unique(p["owner"][p["tris"]])
        value = np.ones(len(p["points"]))
        near = np.zeros(len(p["points"]))
        for i in used:
            n = p["normals"][i]
            side = rig.unit(np.cross(n, [0.0, 1.0, 0.0] if abs(n[1]) < 0.9 else [1.0, 0.0, 0.0]))
            rays = disc @ np.stack([side, np.cross(n, side), n])
            # From above the thickness of cloth on skin, or a neckline would have a dark saw edge.
            start = Vector(p["points"][i] + n * (0.014 if key == "body" else 0.0025))
            hidden = 0.0
            for ray in rays:
                direction = Vector(ray)
                hit = body.ray_cast(start, direction, RAY_LENGTH)
                if hit[0] is not None:
                    hidden += 1.0 - 0.5 * hit[3] / RAY_LENGTH
                elif locks and key != "hair" and locks.ray_cast(start, direction, RAY_LENGTH)[0] is not None:
                    hidden += 0.55
            value[i] = 1 - hidden / RAYS
            # Folds of thin cloth, and skin at the edge of a garment, never go black.
            value[i] = 0.4 + 0.6 * value[i] if key in CLOTH else 0.25 + 0.75 * value[i] if key == "body" else value[i]
            if key == "body" and locks:
                hit = locks.find_nearest(Vector(p["points"][i]), 0.03)
                near[i] = 0.0 if hit[0] is None else 1 - hit[3] / 0.03
        p["open"], p["hair"], p["beard"] = value, near, np.zeros(len(value))


def grow_beard(body: dict, eyes: dict[str, np.ndarray]) -> None:
    """Where the skin shows a short beard: blue of the vertex colour. The face shapes tell where chin
    and corners of the mouth are; from there it follows jaw and upper lip up to the ears."""
    points, seen = body["points"], np.zeros(len(body["points"]), dtype=bool)
    seen[np.unique(body["owner"][body["tris"]])] = True
    names = list(SHAPES)
    size = {n: np.linalg.norm(body["shapes"][:, names.index(n)], axis=1) * seen for n in ("jaw", "smile")}
    eye = (eyes["l"] + eyes["r"]) / 2
    size["smile"] = size["smile"] * (points[:, 1] < eye[1] - 0.045)
    corners = [points[np.argmax(size["smile"] * side)] for side in (points[:, 2] < 0, points[:, 2] > 0)]
    mouth, half = (corners[0] + corners[1]) / 2, (corners[1] - corners[0])[2] / 2
    jaw = points[(size["jaw"] > 0.75 * size["jaw"].max()) & (points[:, 2] ** 2 < 0.015**2)]
    chin = jaw[np.argmax(jaw[:, 0] - 2 * jaw[:, 1])]  # the front of its lower edge
    print(f"people:   beard: mouth {mouth.round(3)} half {half:.3f}, chin {chin.round(3)}, eyes {eye.round(3)}")
    x, y, side = points[:, 0], points[:, 1], np.abs(points[:, 2])
    head = seen & (y > chin[1] - 0.04) & (y < eye[1] + 0.05)
    ears = head & (side > side[head].max() - 0.012)
    ear = x[ears].max()
    back = np.clip((mouth[0] - x) / (mouth[0] - ear), 0, 1.2)
    ease = lambda t, a, b: ramp(t, a, b) ** 2 * (3 - 2 * ramp(t, a, b))  # noqa: E731
    cheek = mouth[1] - 0.006 + (eye[1] - 0.015 - mouth[1]) * ease(back, 0.45, 1.0)
    top = np.maximum(cheek, mouth[1] + 0.019 - ramp(side, half - 0.004, half + 0.014) * 0.06)
    bottom = chin[1] - 0.014 + (mouth[1] - 0.030 - chin[1]) * ease(back, 0.2, 1.0)
    lips = np.hypot(side / (half + 0.001), (y - mouth[1]) / 0.0105)
    edge = ramp(top - y, 0.0, 0.007) * ramp(y - bottom, 0.0, 0.014) * ramp(x - ear, -0.002, 0.008) * ramp(lips, 0.95, 1.25)
    body["beard"] = edge * seen


def read_target(path: str, count: int) -> np.ndarray:
    """A MakeHuman target: `vertex dx dy dz` in decimetres, y up and z forward, x to the left."""
    out = np.zeros((count, 3))
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip() and not line.startswith(("#", '"')):
                i, x, y, z = line.split()
                out[int(i)] = np.array([float(z), float(y), -float(x)]) * 0.1
    return out


def face_shapes(data_dir: str, parts: dict[str, dict]) -> None:
    """The four face shapes of the body, and of the small pieces of the face that go with it."""
    body = parts["body"]
    count = len(body["points"])
    folder = os.path.join(data_dir, "targets", "faceunits")
    shapes = np.stack([sum(read_target(os.path.join(folder, f"{t}.target"), count) * k for t, k in mix.items()) for mix in SHAPES.values()], 1)
    body["shapes"] = shapes
    seen = np.unique(body["owner"][body["tris"]])
    skin = body["points"][seen]
    for key in ("eyebrows", "eyelashes", "teeth", "eyes"):
        if key not in parts:
            continue
        p = parts[key]
        moved = np.zeros((len(p["points"]), len(SHAPES), 3))
        if key == "teeth":
            chin = shapes[:, list(SHAPES).index("jaw")]
            drop = chin[np.argmax(np.linalg.norm(chin, axis=1))] * 0.8
            middle = (p["points"][:, 1].min() + p["points"][:, 1].max()) / 2
            moved[p["points"][:, 1] < middle, list(SHAPES).index("jaw")] = drop
        elif key != "eyes":
            for i, point in enumerate(p["points"]):
                gap = np.linalg.norm(skin - point, axis=1)
                nearest = np.argpartition(gap, 4)[:4]
                share = 1 / (gap[nearest] + 1e-4)
                moved[i] = np.einsum("k,kst->st", share / share.sum(), shapes[seen[nearest]])
        p["shapes"] = moved


# --- one person ----------------------------------------------------------------------------------


def joints(armature: bpy.types.Object) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    world = armature.matrix_world
    head = {b.name: to_model(np.array(world @ b.head_local)) for b in armature.data.bones}
    tip = {b.name: to_model(np.array(world @ b.tail_local)) for b in armature.data.bones}
    return head, tip


def eye_centres(eyes: dict) -> dict[str, np.ndarray]:
    left = eyes["points"][:, 2] < 0
    return {"l": (eyes["points"][left].min(0) + eyes["points"][left].max(0)) / 2, "r": (eyes["points"][~left].min(0) + eyes["points"][~left].max(0)) / 2}


def dress_up(recipe: dict, data_dir: str) -> tuple[dict[str, dict], bpy.types.Object, dict[str, dict]]:
    """Let MPFB make the body and fit the pieces; returns the parts as arrays, the skeleton and
    the settings of each piece."""
    HumanService = mpfb("services.humanservice").HumanService
    TargetService = mpfb("services.targetservice").TargetService
    bpy.ops.wm.read_factory_settings(use_empty=True)
    macro = TargetService.get_default_macro_info_dict()
    macro.update({k: v for k, v in recipe["body"].items() if k != "race"})
    macro["race"] = recipe["body"].get("race", {"asian": 0.0, "caucasian": 1.0, "african": 0.0})
    human = HumanService.create_human(scale=0.1, macro_detail_dict=macro)
    # The skeleton goes on before the clothes, so that each piece is bound to it as it is fitted.
    HumanService.add_builtin_rig(human, "game_engine", import_weights=True)
    pieces = {k: details(v) for k, v in ({**ALWAYS, **recipe}).items() if k in PIECES}
    objects = {}
    for key, piece in pieces.items():
        asset_type, sub, _ = PIECES[key]
        before = set(bpy.data.objects)
        HumanService.add_mhclo_asset(find_asset(data_dir, sub, piece["asset"], ".mhclo"), human, asset_type=asset_type, subdiv_levels=0, material_type="GAMEENGINE")
        objects[key] = next(iter(set(bpy.data.objects) - before))
        shape_piece(objects[key], human, key, piece)
    TargetService.bake_targets(human)
    armature = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    parts = {"body": extract(human)} | {k: extract(o) for k, o in objects.items()}
    return parts, armature, pieces


def scale_to(parts: dict[str, dict], head: dict, tip: dict, height: float) -> None:
    """Stand on the ground at the recipe's height."""
    skin = parts["body"]["points"][np.unique(parts["body"]["owner"][parts["body"]["tris"]])]
    floor = min(p["points"][np.unique(p["owner"][p["tris"]]), 1].min() for p in parts.values())
    size = height / (skin[:, 1].max() - floor)
    for p in parts.values():
        p["points"] = (p["points"] - [0, floor, 0]) * size
        if "shapes" in p:
            p["shapes"] = p["shapes"] * size
    for table in (head, tip):
        for name in table:
            table[name] = (table[name] - [0, floor, 0]) * size


def split_head(body: dict) -> tuple[dict, dict]:
    """The skin that the face shapes move, and the rest."""
    moved = np.abs(body["shapes"]).max((1, 2)) > 1e-5
    face = moved[body["owner"][body["tris"]]].any(1)
    rest = {k: v for k, v in body.items() if k != "shapes"}
    return body | {"tris": body["tris"][face]}, rest | {"tris": body["tris"][~face]}


def eighths(share: np.ndarray) -> np.ndarray:
    """Weights as bytes that still add up to one."""
    out = np.round(share * 255).astype(int)
    out[np.arange(len(out)), out.argmax(1)] += 255 - out.sum(1)
    return out.astype(np.uint8)


def surface(gltf: rig.Gltf, name: str, parts: list[dict], shaped: bool) -> dict:
    offsets = np.cumsum([0] + [len(p["points"]) for p in parts])
    joined = {k: np.concatenate([p[k] for p in parts]) for k in parts[0] if k != "tris"}
    tris = np.concatenate([p["tris"] + o for p, o in zip(parts, offsets[:-1], strict=True)])
    bones, share = strongest(joined["weights"])
    colour = np.column_stack([joined["open"], joined["hair"], joined["beard"], np.ones(len(share))])
    uv = joined["uv"]
    inside = uv.min() >= 0 and uv.max() <= 1
    attributes = {
        "POSITION": gltf.accessor(joined["points"].astype(np.float32), 34962, bounds=True),
        "NORMAL": gltf.accessor(joined["normals"].astype(np.float32), 34962),
        "TEXCOORD_0": gltf.accessor(np.round(uv * 65535).astype(np.uint16), 34962, normalized=True) if inside else gltf.accessor(uv.astype(np.float32), 34962),
        "COLOR_0": gltf.accessor(np.round(np.clip(colour, 0, 1) * 255).astype(np.uint8), 34962, normalized=True),
        "JOINTS_0": gltf.accessor(bones, 34962),
        "WEIGHTS_0": gltf.accessor(eighths(share), 34962, normalized=True),
    }
    small = len(share) < 65536
    primitive = {
        "attributes": attributes,
        "indices": gltf.accessor(tris.reshape(-1).astype(np.uint16 if small else np.uint32), 34963),
        "material": gltf.add("materials", {"name": name, "doubleSided": name not in ("Skin", "Eyes")}),
    }
    if shaped:
        primitive["targets"] = [{"POSITION": gltf.sparse(joined["shapes"][:, k])} for k in range(len(SHAPES))]
    print(f"people:   {name}: {len(tris)} triangles, {len(share)} vertices")
    return primitive


def build(recipe: dict, out_dir: str, data_dir: str) -> dict:
    parts, armature, pieces = dress_up(recipe, data_dir)
    head, tip = joints(armature)
    face_shapes(data_dir, parts)
    scale_to(parts, head, tip, recipe["height"])
    if "top" in parts and "bottom" in parts:
        tucked = "tucked" in pieces["top"]["asset"]
        layer(*((parts["bottom"], parts["top"]) if tucked else (parts["top"], parts["bottom"])))
        layer(parts["bottom"], parts["shoes"], 0.004)
    skirt = next((parts[k] for k in ("dress", "bottom") if k == "dress" and k in parts or pieces.get(k, {}).get("skirt")), None)
    if skirt:
        # Not the knees: a swinging skirt shows them.
        layer(skirt, parts["body"], 0.0, 0.4 * head["calf_l"][1] + 0.6 * head["thigh_l"][1])
    head = rig.place_helpers(head, eye_centres(parts["eyes"]))
    rest = rig.rest_frames(head, tip)
    for key, p in parts.items():
        if key == "eyes":
            p["weights"][:] = 0
            p["weights"][p["points"][:, 2] < 0, rig.BONES.index("eye_l")] = 1
            p["weights"][p["points"][:, 2] >= 0, rig.BONES.index("eye_r")] = 1
            continue
        if key in ("teeth", "eyebrows", "eyelashes"):
            p["weights"][:] = 0
            p["weights"][:, rig.BONES.index("head")] = 1
        help_joints(p["weights"], p["points"], head)
        if key == "dress" or pieces.get(key, {}).get("skirt"):
            hang_skirt(p["weights"], p["points"], head)
    openness(parts)
    if "beard" in recipe:
        grow_beard(parts["body"], eye_centres(parts["eyes"]))
    looks: dict = {}
    surfaces: dict[str, list[dict]] = {}
    for key, piece in pieces.items():
        name = PIECES[key][2]
        surfaces.setdefault(name, []).append(weld(parts[key], SLOTS.get(key)))
        if key not in SLOTS:
            looks[name] = {"texture": piece["asset"], "metres": round(metres_per_uv(parts[key]), 3)} | ({"colour": piece["colour"]} if "colour" in piece else {})
    gltf = rig.Gltf()
    rig.add_skeleton(gltf, head, rest)
    skin = rig.add_skin(gltf, head, rest)
    top = [0]
    face, body = split_head(parts["body"])
    meshes = {
        "Face": [("Skin", [weld(face, None)])] + [(n, s) for n, s in surfaces.items() if n in FACE],
        "Body": [("Skin", [weld(body, None)])],
        "Worn": [(n, s) for n, s in surfaces.items() if n not in FACE],
    }
    for node, content in meshes.items():
        mesh = {"name": node, "primitives": [surface(gltf, n, s, node == "Face") for n, s in content]}
        if node == "Face":
            mesh |= {"weights": [0.0] * len(SHAPES), "extras": {"targetNames": list(SHAPES)}}
        top.append(gltf.add("nodes", {"name": node, "mesh": gltf.add("meshes", mesh), "skin": skin}))
    gltf.add("scenes", {"name": recipe["id"], "nodes": top})
    path = os.path.join(out_dir, f"{recipe['id']}.glb")
    size = gltf.write(path)
    leg = float(np.linalg.norm(head["thigh_l"] - head["calf_l"]) + np.linalg.norm(head["calf_l"] - head["foot_l"]))
    print(f"people: {recipe['id']} -> {path} ({size // 1024} kB)")
    looks["Skin"] = {"texture": recipe["skin"], "colour": recipe.get("skin_tone", "#ffffff")} | ({"beard": recipe["beard"]} if "beard" in recipe else {})
    looks["Eyes"] = {"texture": "eyes_" + recipe.get("eye_colour", "brown")}
    looks["Brows"] = {"texture": recipe["id"] + "_brows"}
    return {"height": recipe["height"], "leg": round(leg, 4), "surfaces": looks}


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :]
    source, out_dir, only = args[0], args[1], set(args[2:])
    with open(source, encoding="utf-8") as f:
        recipes = json.load(f)["people"]
    os.makedirs(out_dir, exist_ok=True)
    data_dir = mpfb("services.locationservice").LocationService.get_user_data()
    path = os.path.join(out_dir, "looks.json")
    looks = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    for recipe in recipes:
        if not only or recipe["id"] in only:
            looks[recipe["id"]] = build(recipe, out_dir, data_dir)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(looks, f, indent=1, sort_keys=True)


main()
