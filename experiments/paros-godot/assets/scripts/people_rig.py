"""The people's one skeleton, and a small glTF writer. Imported by blender_people.py (bodies) and
blender_motion.py (motion); nothing to run here.

Model space, as in docs/assets.md: metres, x forward (the way the person faces), y up, z to the
person's right, origin on the ground between the feet.

MakeHuman's `game_engine` rig rests with its bones turned differently on every body (up to 70
degrees for the toes), so one animation cannot fit two people. Here every bone gets a frame made
from the anatomy instead:

- trunk, collar bones, feet, toes and eyes: the axes of model space;
- upper arm, forearm, thigh, shin: `y` along the bone to the next joint, `z` the hinge of the elbow
  or knee (pointing to the person's right when the limb hangs down);
- hand: `y` towards the middle knuckle, `x` out of the palm; fingers: `y` along the bone, `z` the
  axis they curl about (a positive turn closes the hand).

The same local rotations then put the limbs of every body in the same directions, whatever its
proportions, and that is what an animation clip stores.

Helper bones follow the real ones (scripts/person.gd turns them each frame) and take over part of
their skin weights, because plain skinning collapses a joint that bends or twists far:

- `<bone>_half`: turns half as far as the bone, for shoulders, elbows, hips and knees;
- `upperarm_twist_0`, `_1`: the upper arm without its twist, and with half of it;
- `lowerarm_twist_1`, `_2`: the forearm with half the wrist's twist, and with all of it;
- `skirt_<k>_a`, `_b`: a ring of eight hanging chains for skirts and dresses.
"""

import json
import os
import struct

import numpy as np

SIDES = ("l", "r")
FINGERS = ("index", "middle", "ring", "pinky", "thumb")
TRUNK = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head")
SKIRT = 8

# The bones an animation clip drives, parents first.
DRIVEN = list(TRUNK) + [
    f"{bone}_{side}"
    for side in SIDES
    for bone in ("clavicle", "upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "ball")
]


def _parents() -> dict[str, str | None]:
    tree: dict[str, str | None] = {"Root": None, "pelvis": "Root", "spine_01": "pelvis", "spine_02": "spine_01"}
    tree |= {"spine_03": "spine_02", "neck_01": "spine_03", "head": "neck_01"}
    for s in SIDES:
        tree |= {f"eye_{s}": "head", f"clavicle_{s}": "spine_03", f"upperarm_{s}": f"clavicle_{s}"}
        tree |= {f"lowerarm_{s}": f"upperarm_{s}", f"hand_{s}": f"lowerarm_{s}"}
        for finger in FINGERS:
            tree[f"{finger}_01_{s}"] = f"hand_{s}"
            tree[f"{finger}_02_{s}"] = f"{finger}_01_{s}"
            tree[f"{finger}_03_{s}"] = f"{finger}_02_{s}"
        tree |= {f"thigh_{s}": "pelvis", f"calf_{s}": f"thigh_{s}", f"foot_{s}": f"calf_{s}", f"ball_{s}": f"foot_{s}"}
        tree |= {f"upperarm_half_{s}": f"clavicle_{s}", f"upperarm_twist_0_{s}": f"clavicle_{s}"}
        tree |= {f"upperarm_twist_1_{s}": f"clavicle_{s}", f"lowerarm_half_{s}": f"upperarm_{s}"}
        tree |= {f"lowerarm_twist_1_{s}": f"lowerarm_{s}", f"lowerarm_twist_2_{s}": f"lowerarm_{s}"}
        tree |= {f"thigh_half_{s}": "pelvis", f"calf_half_{s}": f"thigh_{s}"}
    for k in range(SKIRT):
        tree |= {f"skirt_{k}_a": "pelvis", f"skirt_{k}_b": f"skirt_{k}_a"}
    return tree


PARENT = _parents()
BONES = list(PARENT)


# --- small linear algebra ----------------------------------------------------------------------


def unit(v: np.ndarray) -> np.ndarray:
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def frame(y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Rotation matrices (..., 3, 3) with their y axis along `y` and their z axis as near `z` as can be."""
    y = unit(y)
    z = unit(z - y * np.sum(z * y, axis=-1, keepdims=True))
    return np.stack([np.cross(y, z), y, z], axis=-1)


def quaternions(m: np.ndarray) -> np.ndarray:
    """(..., 3, 3) rotation matrices to (..., 4) quaternions x y z w."""
    d = np.stack([m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]], -1)
    sign = np.array([[1, -1, -1], [-1, 1, -1], [-1, -1, 1]])
    xyz = np.sqrt(np.maximum(1.0 + d @ sign.T, 0.0)) / 2
    w = np.sqrt(np.maximum(1.0 + d.sum(-1), 0.0)) / 2
    q = np.concatenate([xyz, w[..., None]], -1)
    best = np.argmax(q, axis=-1)
    a, b, c = m[..., 2, 1], m[..., 0, 2], m[..., 1, 0]
    x, y, z = m[..., 1, 2], m[..., 2, 0], m[..., 0, 1]
    by = [
        np.stack([4 * q[..., 0] ** 2, c + z, y + b, a - x], -1),
        np.stack([c + z, 4 * q[..., 1] ** 2, a + x, b - y], -1),
        np.stack([y + b, a + x, 4 * q[..., 2] ** 2, c - z], -1),
        np.stack([a - x, b - y, c - z, 4 * q[..., 3] ** 2], -1),
    ]
    return unit(np.choose(best[..., None], by))


def matrices(q: np.ndarray) -> np.ndarray:
    x, y, z, w = np.moveaxis(q, -1, 0)
    rows = [
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ]
    return np.stack([np.stack(r, -1) for r in rows], -2)


# --- the rest pose -----------------------------------------------------------------------------


def palm_frame(side: str, wrist: np.ndarray, middle: np.ndarray, index: np.ndarray, pinky: np.ndarray) -> np.ndarray:
    along = unit(middle - wrist)
    across = np.cross(along, pinky - index)
    palm = unit(-across if side == "l" else across)
    return frame(along, np.cross(palm, along))


def rest_frames(head: dict[str, np.ndarray], tip: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Global rest rotation of every bone, from joint positions (`head`) and the ends of the last
    finger bones (`tip`)."""
    rest = {name: np.eye(3) for name in BONES}
    for s in SIDES:
        shoulder, elbow, wrist = head[f"upperarm_{s}"], head[f"lowerarm_{s}"], head[f"hand_{s}"]
        hinge = np.cross(elbow - shoulder, wrist - elbow)
        rest[f"upperarm_{s}"] = frame(elbow - shoulder, hinge)
        rest[f"lowerarm_{s}"] = frame(wrist - elbow, hinge)
        rest[f"hand_{s}"] = palm_frame(s, wrist, head[f"middle_01_{s}"], head[f"index_01_{s}"], head[f"pinky_01_{s}"])
        palm = rest[f"hand_{s}"][:, 0]
        for finger in FINGERS:
            joints = [head[f"{finger}_0{k}_{s}"] for k in (1, 2, 3)] + [tip[f"{finger}_03_{s}"]]
            for k in range(3):
                along = joints[k + 1] - joints[k]
                rest[f"{finger}_0{k + 1}_{s}"] = frame(along, np.cross(unit(along), palm))
        hip, knee, ankle = head[f"thigh_{s}"], head[f"calf_{s}"], head[f"foot_{s}"]
        right = np.array([0.0, 0.0, 1.0])
        rest[f"thigh_{s}"] = frame(knee - hip, right)
        rest[f"calf_{s}"] = frame(ankle - knee, right)
        for name, like in (
            ("upperarm_half", "upperarm"), ("upperarm_twist_0", "upperarm"), ("upperarm_twist_1", "upperarm"),
            ("lowerarm_half", "lowerarm"), ("lowerarm_twist_1", "lowerarm"), ("lowerarm_twist_2", "lowerarm"),
            ("thigh_half", "thigh"), ("calf_half", "calf"),
        ):  # fmt: skip
            rest[f"{name}_{s}"] = rest[f"{like}_{s}"]
    return rest


def place_helpers(head: dict[str, np.ndarray], eyes: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Joint positions with those of the added bones."""
    out = dict(head)
    out["Root"] = np.zeros(3)
    hips = (head["thigh_l"] + head["thigh_r"]) / 2
    knees = (head["calf_l"] + head["calf_r"]) / 2
    for s in SIDES:
        out[f"eye_{s}"] = eyes[s]
        for name, like in (("upperarm_half", "upperarm"), ("upperarm_twist_0", "upperarm"), ("upperarm_twist_1", "upperarm"),
                           ("lowerarm_half", "lowerarm"), ("lowerarm_twist_1", "lowerarm"), ("lowerarm_twist_2", "lowerarm"),
                           ("thigh_half", "thigh"), ("calf_half", "calf")):  # fmt: skip
            out[f"{name}_{s}"] = head[f"{like}_{s}"]
    for k in range(SKIRT):
        angle = 2 * np.pi * k / SKIRT
        ring = np.array([0.11 * np.cos(angle), 0.0, 0.15 * np.sin(angle)])
        out[f"skirt_{k}_a"] = hips + ring
        out[f"skirt_{k}_b"] = knees * [1, 1, 0] + ring * 1.15
    return out


# --- glTF --------------------------------------------------------------------------------------

_TYPE = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}
_CODE = {np.dtype(np.uint8): 5121, np.dtype(np.uint16): 5123, np.dtype(np.uint32): 5125, np.dtype(np.float32): 5126}


def only_cc0(folder: str) -> str:
    """Stop unless the files of an asset say in their own header that it is CC0. Read it there and
    not on the page of the pack: some CC0 packs hold pieces that say AGPL or CC BY themselves."""
    said = []
    for name in sorted(os.listdir(folder)):
        if name.endswith((".mhclo", ".mhmat")):
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                head = [line.strip() for _, line in zip(range(40), f, strict=False)]
            said += [line for line in head if any(word in line.upper().replace("_", " ") for word in ("LICENSE", "CC0", "GPL", "CC BY", "CC-BY"))]
    text = " ".join(said).upper().replace("_", " ")
    if "CC0" not in text or any(word in text for word in ("GPL", "CC BY", "CC-BY")):
        raise SystemExit(f"{folder} does not say that it is CC0, so it is not used: {said[:2]}")
    return folder


class Gltf:
    """Collects a document and its binary chunk."""

    def __init__(self) -> None:
        self.doc: dict = {"asset": {"version": "2.0", "generator": "paros-godot people_rig.py"}, "scene": 0}
        self.chunks: list[bytes] = []
        self.size = 0

    def add(self, key: str, value: dict) -> int:
        self.doc.setdefault(key, []).append(value)
        return len(self.doc[key]) - 1

    def accessor(self, data: np.ndarray, target: int | None = None, bounds: bool = False, normalized: bool = False) -> int:
        data = np.ascontiguousarray(data)
        raw = data.tobytes()
        view = {"buffer": 0, "byteOffset": self.size, "byteLength": len(raw)} | ({"target": target} if target else {})
        self.chunks.append(raw + b"\0" * (-len(raw) % 4))
        self.size += len(self.chunks[-1])
        width = data.shape[1] if data.ndim > 1 else 1
        entry = {"bufferView": self.add("bufferViews", view), "componentType": _CODE[data.dtype], "count": len(data), "type": _TYPE[width]}
        if normalized:
            entry["normalized"] = True
        if bounds:
            flat = data.reshape(len(data), -1)
            entry |= {"min": flat.min(0).tolist(), "max": flat.max(0).tolist()}
        return self.add("accessors", entry)

    def sparse(self, data: np.ndarray) -> int:
        """Rows of which most are zero: only the others are stored."""
        rows = np.where(np.abs(data).max(1) > 1e-5)[0]
        rows = rows if len(rows) else np.array([0])
        index = self.accessor(rows.astype(np.uint16 if len(data) < 65536 else np.uint32))
        value = self.accessor(data[rows].astype(np.float32))
        parts = [self.doc["accessors"].pop() for _ in range(2)][::-1]
        entry = {"componentType": _CODE[np.dtype(np.float32)], "count": len(data), "type": _TYPE[data.shape[1]]}
        entry |= {"min": np.minimum(data[rows].min(0), 0).tolist(), "max": np.maximum(data[rows].max(0), 0).tolist()}
        entry["sparse"] = {
            "count": len(rows),
            "indices": {"bufferView": parts[0]["bufferView"], "componentType": parts[0]["componentType"]},
            "values": {"bufferView": parts[1]["bufferView"]},
        }
        assert index + 1 == value
        return self.add("accessors", entry)

    def write(self, path: str) -> int:
        self.doc["buffers"] = [{"byteLength": self.size}]
        text = json.dumps(self.doc, separators=(",", ":")).encode()
        text += b" " * (-len(text) % 4)
        body = b"".join(self.chunks)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(body)))
            f.write(struct.pack("<I", len(text)) + b"JSON" + text + struct.pack("<I", len(body)) + b"BIN\0" + body)
        return 28 + len(text) + len(body)


def add_skeleton(gltf: Gltf, head: dict[str, np.ndarray], rest: dict[str, np.ndarray]) -> dict[str, int]:
    """The bones as nodes; returns their node numbers. Bone nodes come first and in BONES order."""
    children: dict[str, list[int]] = {name: [] for name in BONES}
    for i, name in enumerate(BONES):
        if PARENT[name]:
            children[PARENT[name]].append(i)
    for name in BONES:
        parent = PARENT[name]
        turn, origin = (rest[parent], head[parent]) if parent else (np.eye(3), np.zeros(3))
        node = {
            "name": name,
            "translation": (turn.T @ (head[name] - origin)).round(6).tolist(),
            "rotation": quaternions(turn.T @ rest[name]).round(7).tolist(),
        }
        gltf.add("nodes", node | ({"children": children[name]} if children[name] else {}))
    return {name: i for i, name in enumerate(BONES)}


def add_skin(gltf: Gltf, head: dict[str, np.ndarray], rest: dict[str, np.ndarray]) -> int:
    inverse = np.zeros((len(BONES), 4, 4), dtype=np.float32)
    for i, name in enumerate(BONES):
        inverse[i, :3, :3] = rest[name].T
        inverse[i, :3, 3] = -rest[name].T @ head[name]
        inverse[i, 3, 3] = 1
    columns = inverse.transpose(0, 2, 1).reshape(len(BONES), 16)
    return gltf.add("skins", {"name": "Person", "joints": list(range(len(BONES))), "skeleton": 0, "inverseBindMatrices": gltf.accessor(columns)})


def read_skeleton(path: str) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Joint positions and global rest rotations of a person written by blender_people.py."""
    with open(path, "rb") as f:
        data = f.read()
    nodes = json.loads(data[20 : 20 + struct.unpack("<I", data[12:16])[0]])["nodes"]
    table = {n["name"]: n for n in nodes if n["name"] in PARENT}
    head: dict[str, np.ndarray] = {}
    rest: dict[str, np.ndarray] = {}
    for name in BONES:
        parent = PARENT[name]
        turn, origin = (rest[parent], head[parent]) if parent else (np.eye(3), np.zeros(3))
        head[name] = origin + turn @ np.array(table[name]["translation"])
        rest[name] = turn @ matrices(np.array(table[name]["rotation"]))
    return head, rest
