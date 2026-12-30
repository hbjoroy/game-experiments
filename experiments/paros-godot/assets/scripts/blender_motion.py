"""Makes the people's animation clips: motion.glb (one skeleton, all clips) and motion.json.

    blender -b -P assets/scripts/blender_motion.py -- assets/source/motion.json assets/cache/cmu \
        godot/models/people/player-a.glb godot/models/people

Only numpy is used, so `python3 assets/scripts/blender_motion.py <the same four>` does the same.
Fetch the takes first with fetch_cmu.py; build player-a first with blender_people.py (its skeleton is
the body that the clips are fitted to; the others' proportions are made up for when they play).

Most clips are motion capture from the CMU database, put onto the skeleton of people_rig.py:

1. Every bone gets the direction, and every hinge the axis, that it had on the actor.
2. A loop is cut at the best matching frames, and what is left of the difference is spread over it.
3. A gait is played on the spot, as on a treadmill. While a foot is down it must move back at exactly
   the ground's speed, rolling over heel and ball without slipping: that is found on the actor's
   feet and enforced with leg IK. (The sprint is the jog with wider swings and a shorter contact:
   nobody in the database runs faster than 4.7 m/s, the halls are too small.)

Climbing a wall, pulling up over a ledge and treading water are not in the database in a usable
form. Those are posed here: hands and feet hold fixed points on the wall, IK bends the limbs.

A clip stores local rotations of the driven bones, and the pelvis position in metres for the
skeleton it was made on. motion.json gives each clip's length, whether it loops, and a gait's stride.
"""

import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import people_rig as rig  # noqa: E402

FPS = 60
UP = np.array([0.0, 1.0, 0.0])
RIGHT = np.array([0.0, 0.0, 1.0])
FORWARD = np.array([1.0, 0.0, 0.0])
WALL = 0.32  # metres from the feet's position to the wall being climbed (RADIUS in the rules)
SURFACE = 1.25  # metres from the feet's position up to the water when swimming (SWIM_Z)
MATTRESS = 0.52  # the bed's top above the floor


# --- small helpers -------------------------------------------------------------------------------


def smooth(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def step(x, a: float, b: float):
    return smooth((np.asarray(x, dtype=float) - a) / (b - a))


def turn(axis: np.ndarray, angle) -> np.ndarray:
    """Rotation matrices about an axis by an angle or an array of angles (radians)."""
    half = np.asarray(angle, dtype=float) / 2
    axis = rig.unit(np.asarray(axis, dtype=float))
    return rig.matrices(np.concatenate([np.sin(half)[..., None] * axis, np.cos(half)[..., None]], -1))


def follow(q: np.ndarray) -> np.ndarray:
    """Quaternions over time without jumps between q and -q."""
    signs = np.cumprod(np.concatenate([[1.0], np.where(np.sum(q[1:] * q[:-1], -1) < 0, -1.0, 1.0)]))
    return q * signs[:, None]


def slerp(a: np.ndarray, b: np.ndarray, k, over_time: bool = False) -> np.ndarray:
    """Between two arrays of rotation matrices: each the short way round, or, for two motions that are
    mixed over time, all by the way that is mostly the shorter (choosing anew each frame would jump)."""
    qa, qb = rig.quaternions(a), rig.quaternions(b)
    if over_time:
        qa, qb = follow(qa), follow(qb)
        k = np.broadcast_to(np.asarray(k, dtype=float), qa.shape[:-1])
        between = (k > 0.02) & (k < 0.98)
        same = np.sum(qa * qb, -1)
        qb = qb if (same[between].mean() if between.any() else 1.0) >= 0 else -qb
    else:
        qb = np.where(np.sum(qa * qb, -1, keepdims=True) < 0, -qb, qb)
    k = np.broadcast_to(np.asarray(k, dtype=float), qa.shape[:-1])[..., None]
    angle = np.arccos(np.clip(np.sum(qa * qb, -1, keepdims=True), -1, 1))
    wide = np.sin(angle) > 1e-3
    safe = np.where(wide, np.sin(angle), 1.0)
    out = np.where(wide, qa * np.sin((1 - k) * angle) / safe + qb * np.sin(k * angle) / safe, qa * (1 - k) + qb * k)
    return rig.matrices(rig.unit(out))


def average(m: np.ndarray) -> np.ndarray:
    """The middle of a set of rotations."""
    q = rig.quaternions(m).reshape(-1, 4)
    q = np.where(q @ q[0][:, None] < 0, -q, q)
    return rig.matrices(rig.unit(q.mean(0)))


def yaw_of(m: np.ndarray) -> np.ndarray:
    """Heading of a bone's forward axis, positive to the left."""
    return np.arctan2(-m[..., 2, 0], m[..., 0, 0])


def low_pass(x: np.ndarray, keep: int) -> np.ndarray:
    """A periodic signal without its fast wobble."""
    spectrum = np.fft.rfft(x, axis=0)
    spectrum[keep + 1 :] = 0
    return np.fft.irfft(spectrum, n=len(x), axis=0)


def blur(x: np.ndarray, frames: int) -> np.ndarray:
    if frames < 1 or len(x) < 3:
        return x
    k = np.hanning(2 * frames + 3)[1:-1]
    padded = np.concatenate([np.repeat(x[:1], frames, 0), x, np.repeat(x[-1:], frames, 0)])
    return np.apply_along_axis(lambda c: np.convolve(c, k / k.sum(), "valid"), 0, padded)


# --- the body the clips are fitted to --------------------------------------------------------------


class Body:
    def __init__(self, path: str) -> None:
        self.head, self.rest = rig.read_skeleton(path)
        h = self.head
        self.offset = {b: self.rest[rig.PARENT[b]].T @ (h[b] - h[rig.PARENT[b]]) for b in rig.DRIVEN}
        self.thigh = float(np.linalg.norm(h["calf_l"] - h["thigh_l"]))
        self.shin = float(np.linalg.norm(h["foot_l"] - h["calf_l"]))
        self.upper = float(np.linalg.norm(h["lowerarm_l"] - h["upperarm_l"]))
        self.fore = float(np.linalg.norm(h["hand_l"] - h["lowerarm_l"]))
        self.hips = (h["thigh_l"] + h["thigh_r"]) / 2 - h["pelvis"]
        self.sole = {}
        for s in rig.SIDES:
            ankle, ball = h[f"foot_{s}"], h[f"ball_{s}"]
            side = ball[2] - ankle[2]
            self.sole[s] = {
                "heel": np.array([-0.052, -ankle[1], -side * 0.25]),
                "ball": np.array([ball[0] - ankle[0] + 0.005, -ankle[1], side]),
            }

    @property
    def leg(self) -> float:
        return self.thigh + self.shin


class Motion:
    """Global rotations of the driven bones and the point between the hip joints, frame by frame."""

    def __init__(self, turns: dict[str, np.ndarray], hips: np.ndarray, feet: dict[str, np.ndarray] | None = None) -> None:
        self.turns, self.hips, self.feet = turns, hips, feet or {}

    def __len__(self) -> int:
        return len(self.hips)

    def pick(self, frames: np.ndarray) -> "Motion":
        """Frames by (possibly fractional) number."""
        a = np.clip(np.floor(frames).astype(int), 0, len(self) - 1)
        b = np.minimum(a + 1, len(self) - 1)
        k = frames - a
        turns = {n: slerp(m[a], m[b], k) for n, m in self.turns.items()}
        mix = lambda x: x[a] * (1 - k[:, None]) + x[b] * k[:, None]  # noqa: E731
        return Motion(turns, mix(self.hips), {n: mix(x) for n, x in self.feet.items()})


def pelvis_of(body: Body, motion: Motion) -> np.ndarray:
    return motion.hips - motion.turns["pelvis"] @ body.hips


def joints(body: Body, motion: Motion) -> dict[str, np.ndarray]:
    """Where every joint is."""
    at = {"pelvis": pelvis_of(body, motion)}
    for bone in rig.DRIVEN[1:]:
        parent = rig.PARENT[bone]
        at[bone] = at[parent] + motion.turns[parent] @ body.offset[bone]
    return at


def bend(root: np.ndarray, goal: np.ndarray, a: float, b: float, hinge: np.ndarray, knee: bool) -> tuple[np.ndarray, np.ndarray]:
    """Two-bone IK: global frames of the two bones that take `root` to `goal`, bending about `hinge`."""
    reach = goal - root
    distance = np.linalg.norm(reach, axis=-1, keepdims=True)
    d = np.clip(distance, abs(a - b) + 0.02, (a + b) * 0.9985)
    along = reach / np.maximum(distance, 1e-6)
    hinge = rig.unit(hinge - along * np.sum(hinge * along, -1, keepdims=True))
    out = np.cross(hinge, along) if knee else np.cross(along, hinge)
    cosine = np.clip((a * a + d * d - b * b) / (2 * a * d), -1, 1)
    middle = root + along * a * cosine + out * a * np.sqrt(1 - cosine**2)
    end = root + along * d
    return rig.frame(middle - root, hinge), rig.frame(end - middle, hinge)


# --- from the actor to the body --------------------------------------------------------------------


def read_take(path: str) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Global positions and rotations of the actor's joints, in model axes (z forward -> x forward)."""
    with open(path, "rb") as f:
        data = f.read()
    size = struct.unpack("<I", data[12:16])[0]
    doc, chunk = json.loads(data[20 : 20 + size]), data[28 + size :]

    def values(i: int) -> np.ndarray:
        a = doc["accessors"][i]
        width = {"SCALAR": 1, "VEC3": 3, "VEC4": 4}[a["type"]]
        start = doc["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(chunk, np.float32, a["count"] * width, start).reshape(-1, width).astype(float)

    nodes, take = doc["nodes"], doc["animations"][0]
    track = {(c["target"]["node"], c["target"]["path"]): values(take["samplers"][c["sampler"]]["output"]) for c in take["channels"]}
    frames = max(len(v) for v in track.values())
    axes = np.array([[0.0, 0, 1], [0, 1, 0], [-1, 0, 0]])  # model x is the actor's z, model z the actor's -x
    at: dict[str, np.ndarray] = {}
    turns: dict[str, np.ndarray] = {}

    def visit(i: int, parent: str | None) -> None:
        node = nodes[i]
        local = track.get((i, "rotation"), np.tile([0.0, 0, 0, 1], (frames, 1)))
        spin = axes @ rig.matrices(local) @ axes.T
        offset = track.get((i, "translation"), np.tile(node.get("translation", [0.0, 0, 0]), (frames, 1))) @ axes.T
        name = node["name"]
        turns[name] = spin if parent is None else turns[parent] @ spin
        at[name] = offset if parent is None else at[parent] + np.einsum("tij,tj->ti", turns[parent], offset)
        for child in node.get("children", []):
            visit(child, name)

    visit(doc["scenes"][0]["nodes"][0] if "scenes" in doc else 0, None)
    return at, turns


def hinge_axis(upper: np.ndarray, first: np.ndarray, second: np.ndarray, sign: float) -> np.ndarray:
    """The elbow's or knee's axis, fixed in the upper bone: seen best where the joint is bent."""
    cross = np.cross(first, second)
    bent = np.linalg.norm(cross, axis=-1)
    use = bent > min(0.3, np.percentile(bent, 70))
    local = np.einsum("tji,tj->ti", upper[use], cross[use]) * sign
    axis = rig.unit(np.median(local / np.linalg.norm(local, axis=-1, keepdims=True), axis=0))
    return upper @ axis


def retarget(path: str, body: Body) -> Motion:
    at, turns = read_take(path)
    out = {"pelvis": turns["root"], "spine_01": turns["lowerback"], "spine_02": turns["upperback"], "spine_03": turns["thorax"]}
    out |= {"neck_01": slerp(turns["lowerneck"], turns["upperneck"], 0.5), "head": turns["head"]}
    for s in rig.SIDES:
        out[f"clavicle_{s}"] = turns[f"{s}clavicle"]
        upper, fore = rig.unit(at[f"{s}radius"] - at[f"{s}humerus"]), rig.unit(at[f"{s}wrist"] - at[f"{s}radius"])
        elbow = hinge_axis(turns[f"{s}humerus"], upper, fore, 1.0)
        out[f"upperarm_{s}"], out[f"lowerarm_{s}"] = rig.frame(upper, elbow), rig.frame(fore, elbow)
        hand = rig.unit(at[f"{s}fingers"] - at[f"{s}hand"])
        palm = turns[f"{s}hand"] @ np.array([0.0, -1.0, 0.0])
        out[f"hand_{s}"] = rig.frame(hand, np.cross(palm, hand))
        thigh, shin = rig.unit(at[f"{s}tibia"] - at[f"{s}femur"]), rig.unit(at[f"{s}foot"] - at[f"{s}tibia"])
        knee = hinge_axis(turns[f"{s}femur"], thigh, shin, -1.0)
        out[f"thigh_{s}"], out[f"calf_{s}"] = rig.frame(thigh, knee), rig.frame(shin, knee)
        out[f"foot_{s}"], out[f"ball_{s}"] = turns[f"{s}foot"], turns[f"{s}toes"]
    size = body.leg / np.median(np.linalg.norm(at["ltibia"] - at["lfemur"], axis=-1) + np.linalg.norm(at["lfoot"] - at["ltibia"], axis=-1))
    feet = {f"{part}_{s}": at[f"{s}{joint}"] * size for s in rig.SIDES for part, joint in (("ankle", "foot"), ("toe", "toes_end"))}
    floor = np.percentile(np.minimum(feet["toe_l"][:, 1], feet["toe_r"][:, 1]), 5)
    hips = (at["lfemur"] + at["rfemur"]) / 2 * size
    drop = np.array([0.0, floor, 0.0])
    return Motion(out, hips - drop, {n: x - drop for n, x in feet.items()})


def face_forward(motion: Motion, heading: float, origin: np.ndarray) -> Motion:
    """Turn the whole take so that `heading` becomes forward and `origin` the middle."""
    back = turn(UP, -heading)
    move = lambda x: (x - origin * [1, 0, 1]) @ back.T  # noqa: E731
    return Motion({n: back @ m for n, m in motion.turns.items()}, move(motion.hips), {n: move(x) for n, x in motion.feet.items()})


# --- feet ----------------------------------------------------------------------------------------


def on_ground(motion: Motion, side: str, limit: float, period: bool) -> np.ndarray:
    """Frames in which the actor's foot stands: low, and its slowest part nearly still."""
    speeds = []
    for part in ("ankle", "toe"):
        x = motion.feet[f"{part}_{side}"]
        v = np.gradient(x, axis=0) * FPS
        speeds.append(np.linalg.norm(v, axis=1))
    low = motion.feet[f"toe_{side}"][:, 1] < 0.07
    down = (np.minimum(*speeds) < limit) & low
    return close_gaps(down, 5, period)


def close_gaps(flags: np.ndarray, size: int, period: bool) -> np.ndarray:
    """Forget interruptions, and then contacts, shorter than `size` frames."""
    out = flags.copy()
    for value in (False, True):
        for a, b in runs(out == value, period):
            if b - a < size and b - a < len(out):
                out[np.arange(a, b) % len(out)] = not value
    return out


def runs(flags: np.ndarray, period: bool) -> list[tuple[int, int]]:
    """Intervals [a, b) in which the flags hold; in a loop, b may pass the end."""
    n = len(flags)
    if flags.all():
        return [(0, n)]
    shift = int(np.argmin(flags)) if period else 0
    f = np.concatenate([[False], np.roll(flags, -shift), [False]]).astype(int)
    edges = np.diff(f)
    return [(int(a) + shift, int(b) + shift) for a, b in zip(np.where(edges == 1)[0], np.where(edges == -1)[0], strict=True)]


def flat(m: np.ndarray) -> np.ndarray:
    """A foot's rotation with small tilts taken out, so that it stands on its sole."""
    yaw = yaw_of(m)
    level = turn(UP, yaw)
    tilt = np.swapaxes(level, -1, -2) @ m
    pitch = np.arctan2(tilt[..., 1, 0], tilt[..., 0, 0])
    eased = np.sign(pitch) * np.maximum(np.abs(pitch) - 0.09, 0.0)
    return level @ turn(RIGHT, eased)


def rolling(body: Body, side: str, foot: np.ndarray, spot: np.ndarray) -> np.ndarray:
    """Where the ankle is when the foot, turned so, rolls over heel and ball at `spot` on the ground."""
    sole = body.sole[side]
    level = turn(UP, yaw_of(foot))
    heel = spot + np.einsum("tij,j->ti", level, (sole["heel"] - sole["ball"]) * [1, 0, 1])
    from_ball = spot - foot @ sole["ball"]
    from_heel = heel - foot @ sole["heel"]
    toes_up = foot[:, 1, 0:1] > 0
    return np.where(toes_up, from_heel, from_ball)


def stand_feet(body: Body, motion: Motion, down: dict[str, np.ndarray], speed: float, period: bool, land: float | None = None) -> Motion:
    """Pin the feet while they are down (moving back at `speed`), and bend the legs to reach. A foot
    comes down where the actor's did, or `land` metres in front of the hip."""
    n = len(motion)
    at = joints(body, motion)
    turns = dict(motion.turns)
    goals = {}
    for s in rig.SIDES:
        foot, ankle, toes = turns[f"foot_{s}"].copy(), at[f"foot_{s}"].copy(), turns[f"ball_{s}"].copy()
        fix = np.full((n, 3), np.nan)
        for a, b in runs(down[s], period):
            i = np.arange(a, b)
            w = i % n
            fade = np.minimum(step(i, a - 1, a + 4), 1 - step(i, b - 5, b)) if (b - a < n or not period) else np.ones(len(i))
            planted = flat(foot[w])
            level = np.median(np.unwrap(yaw_of(planted)))
            planted = turn(UP, level - yaw_of(planted)) @ planted
            foot[w] = slerp(foot[w], planted, 0.35 + 0.65 * fade)
            back = np.outer(i / FPS, [-speed, 0, 0])
            rolled = rolling(body, s, foot[w], back)
            spot = np.median(ankle[w] - rolled, axis=0) * [1, 0, 1]
            if land is not None:
                spot[0] = at[f"thigh_{s}"][w[0], 0] + land - rolled[0, 0]
            # In a loop, frames past the end belong to the next round: the same place on the treadmill.
            fix[w] = rolled + spot - ankle[w]
            toes[w] = slerp(toes[w], turn(UP, yaw_of(foot[w])), fade)
        offset = fill(fix, period)
        ankle = ankle + offset
        lowest = np.minimum((foot @ body.sole[s]["heel"])[:, 1], (foot @ body.sole[s]["ball"])[:, 1]) + ankle[:, 1]
        away = off_ground(down[s], period)
        ankle[:, 1] += np.maximum(0.022 * away - lowest, 0.0) * (~down[s])
        turns[f"foot_{s}"], turns[f"ball_{s}"] = foot, toes
        goals[s] = ankle
    hips = lower_hips(body, Motion(turns, motion.hips), goals, period)
    return bend_legs(body, Motion(turns, hips, motion.feet), goals)


def off_ground(down: np.ndarray, period: bool) -> np.ndarray:
    """0 while a foot is down and just before and after, 1 in the middle of its step."""
    n = len(down)
    out = np.zeros(n)
    for a, b in runs(~down, period):
        i = np.arange(a, b)
        out[i % n] = np.minimum(step(i, a, a + 5), 1 - step(i, b - 6, b - 1))
    return out


def fill(fix: np.ndarray, period: bool) -> np.ndarray:
    """Carry the corrections of the contacts smoothly over the steps between them."""
    n = len(fix)
    known = np.where(~np.isnan(fix[:, 0]))[0]
    if len(known) == 0:
        return np.zeros_like(fix)
    out = fix.copy()
    order = np.concatenate([known, [known[0] + n]]) if period else known
    for a, b in zip(order[:-1], order[1:], strict=True):
        if b - a > 1:
            i = np.arange(a + 1, b)
            k = smooth((i - a) / (b - a))[:, None]
            out[i % n] = fix[a % n] * (1 - k) + fix[b % n] * k
    if not period:
        out[: known[0]], out[known[-1] :] = fix[known[0]], fix[known[-1]]
    return out


def lower_hips(body: Body, motion: Motion, goals: dict[str, np.ndarray], period: bool) -> np.ndarray:
    """Sink the hips just enough for both feet to be reached without locking the knees."""
    hips = motion.hips.copy()
    longest = body.leg * 0.992
    for _ in range(3):
        need = np.zeros(len(hips))
        for s in rig.SIDES:
            hip = joints(body, Motion(motion.turns, hips))[f"thigh_{s}"]
            gap = goals[s] - hip
            flat_gap = np.linalg.norm(gap[:, [0, 2]], axis=1)
            reach = np.sqrt(np.maximum(longest**2 - flat_gap**2, 0.05))
            need = np.maximum(need, -gap[:, 1] - reach)
        if need.max() < 1e-4:
            break
        wide = np.maximum.reduce([np.roll(need, k) if period else np.pad(need, 3, "edge")[3 + k : 3 + k + len(need)] for k in range(-3, 4)])
        hips[:, 1] -= low_pass(wide, 6) if period else blur(wide, 3)
    return hips


def bend_legs(body: Body, motion: Motion, goals: dict[str, np.ndarray]) -> Motion:
    turns = dict(motion.turns)
    at = joints(body, motion)
    for s, goal in goals.items():
        turns[f"thigh_{s}"], turns[f"calf_{s}"] = bend(at[f"thigh_{s}"], goal, body.thigh, body.shin, turns[f"thigh_{s}"][..., 2], True)
    return Motion(turns, motion.hips, motion.feet)


# --- loops ---------------------------------------------------------------------------------------


def locals_of(motion: Motion) -> dict[str, np.ndarray]:
    return {b: (np.swapaxes(motion.turns[rig.PARENT[b]], -1, -2) if rig.PARENT[b] != "Root" else np.eye(3)) @ motion.turns[b] for b in rig.DRIVEN}


def globals_of(local: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    out: dict[str, np.ndarray] = {}
    for bone in rig.DRIVEN:
        parent = rig.PARENT[bone]
        out[bone] = local[bone] if parent == "Root" else out[parent] @ local[bone]
    return out


def close_loop(x: np.ndarray, keep: int) -> np.ndarray:
    """n+1 samples whose last should equal the first: spread the difference, and drop the noise."""
    n = len(x) - 1
    drift = (x[-1] - x[0]) * (np.arange(n + 1) / n - 0.5).reshape(-1, *[1] * (x.ndim - 1))
    return low_pass((x - drift)[:n], keep)


def periodic(motion: Motion, keep: int) -> Motion:
    """A loop from n+1 frames."""
    local = {}
    for bone, m in locals_of(motion).items():
        local[bone] = rig.matrices(rig.unit(close_loop(follow(rig.quaternions(m)), keep)))
    feet = {n: close_loop(x, keep) for n, x in motion.feet.items()}
    return Motion(globals_of(local), close_loop(motion.hips, keep), feet)


def crossfade(motion: Motion, a: int, b: int, over: int) -> Motion:
    """Frames a..b as a loop: its end melts into the frames before a."""
    keep = np.arange(a, b)
    into = np.arange(a - over, a)
    k = np.zeros(b - a)
    k[-over:] = smooth(np.arange(1, over + 1) / (over + 1))
    before = np.concatenate([keep[:-over], into])
    main, other = motion.pick(keep.astype(float)), motion.pick(before.astype(float))
    la, lb = locals_of(main), locals_of(other)
    turns = globals_of({n: slerp(la[n], lb[n], k, True) for n in la})
    mix = lambda x, y: x * (1 - k[:, None]) + y * k[:, None]  # noqa: E731
    return Motion(turns, mix(main.hips, other.hips), {n: mix(x, other.feet[n]) for n, x in main.feet.items()})


# --- the clips -----------------------------------------------------------------------------------


def calm_head(motion: Motion, life: float) -> Motion:
    """Look ahead: the head keeps only a share of the actor's own turning about its middle (the actor
    may look away or at the floor; where a person looks is decided when the clip plays)."""
    turns = dict(motion.turns)
    own = average(turns["head"]).T @ turns["head"]
    still = np.broadcast_to(np.eye(3), own.shape)
    turns["head"] = slerp(still, own, life)
    turns["neck_01"] = slerp(turns["spine_03"], turns["head"], 0.5)
    return Motion(turns, motion.hips, motion.feet)


def steady(motion: Motion, frames: int) -> Motion:
    """Take out the shiver of the markers, and wrists that flip for a moment."""
    local = {}
    for bone, m in locals_of(motion).items():
        q = follow(rig.quaternions(m))
        padded = np.concatenate([np.repeat(q[:1], 5, 0), q, np.repeat(q[-1:], 5, 0)])
        calm = np.median(np.stack([padded[k : k + len(q)] for k in range(11)]), axis=0) if bone.startswith("hand") else q
        local[bone] = rig.matrices(rig.unit(blur(calm, frames)))
    return Motion(globals_of(local), blur(motion.hips, frames), motion.feet)


def ease_arms(motion: Motion, hang: float) -> Motion:
    """Let the shoulders sink (the bodies are modelled with the arms held out), and with `hang` let the
    arms of someone who only stands hang back and straighten."""
    turns = dict(motion.turns)
    for s, side in (("l", -1.0), ("r", 1.0)):
        turns[f"clavicle_{s}"] = turns[f"clavicle_{s}"] @ turn(FORWARD, side * np.radians(7))
        if hang > 0:
            upper, fore, hand = (turns[f"{b}_{s}"] for b in ("upperarm", "lowerarm", "hand"))
            local, wrist = np.swapaxes(upper, -1, -2) @ fore, np.swapaxes(fore, -1, -2) @ hand
            upper = turn(RIGHT, -np.radians(9) * hang) @ upper
            fore = upper @ slerp(local, np.broadcast_to(np.eye(3), local.shape), 0.45 * hang)
            turns[f"upperarm_{s}"], turns[f"lowerarm_{s}"], turns[f"hand_{s}"] = upper, fore, fore @ wrist
    return Motion(turns, motion.hips, motion.feet)


def ease_hands(motion: Motion, most: float = 180.0) -> Motion:
    """The wrist markers were not level either: roll each hand so that on average its palm faces the
    thigh and a little back, as hanging hands do."""
    turns = dict(motion.turns)
    for s, side in (("l", -1.0), ("r", 1.0)):
        fore = turns[f"lowerarm_{s}"]
        q = follow(rig.quaternions(np.swapaxes(fore, -1, -2) @ turns[f"hand_{s}"]))
        roll = np.angle(np.exp(2j * np.arctan2(q[:, 1], q[:, 3])).mean())
        fix = np.angle(np.exp(1j * (np.radians(74) * side - roll)))
        turns[f"hand_{s}"] = fore @ turn(UP, np.clip(fix, -np.radians(most), np.radians(most))) @ np.swapaxes(fore, -1, -2) @ turns[f"hand_{s}"]
    return Motion(turns, motion.hips, motion.feet)


def square_feet(motion: Motion, down: dict[str, np.ndarray]) -> Motion:
    """The actor's shoes were not measured level: turn each foot so that it is flat when it stands."""
    turns = dict(motion.turns)
    for s in rig.SIDES:
        foot = turns[f"foot_{s}"]
        i = np.where(down[s])[0]
        if len(i) == 0:
            continue
        i = i[np.argsort(np.abs(np.arcsin(foot[i][:, 1, 0]) - np.median(np.arcsin(foot[i][:, 1, 0]))))][: max(3, len(i) // 3)]
        stand = average(foot[i])
        fix = stand.T @ turn(UP, yaw_of(stand))
        turns[f"foot_{s}"], turns[f"ball_{s}"] = foot @ fix, turns[f"ball_{s}"] @ fix
    return Motion(turns, motion.hips, motion.feet)


def make_gait(take: Motion, body: Body, recipe: dict) -> tuple[Motion, dict]:
    path = take.hips[-1] - take.hips[0]
    motion = face_forward(take, float(np.arctan2(-path[2], path[0])), take.hips[0])
    speed = float((motion.hips[-1, 0] - motion.hips[0, 0]) / (len(motion) - 1) * FPS)
    down = {s: on_ground(motion, s, 0.25 + 0.14 * speed, False) for s in rig.SIDES}
    a, b = best_cycle(motion, down["l"], speed)
    cut = motion.pick(np.arange(a, b + 1.0))
    ahead = np.outer(np.arange(len(cut)) / FPS, [(cut.hips[-1, 0] - cut.hips[0, 0]) / (len(cut) - 1) * FPS, 0, 0])
    middle = cut.hips.mean(0) * [0, 0, 1] + cut.hips[0] * [1, 0, 0]
    cut = Motion(cut.turns, cut.hips - ahead - middle, {n: x - ahead - middle for n, x in cut.feet.items()})
    loop = calm_head(periodic(cut, 11), 0.8)
    n = len(loop)
    contact = {s: np.resize(down[s][a : a + n], n) for s in rig.SIDES}
    loop = ease_hands(ease_arms(square_feet(loop, contact), 0.0))
    if "stride" in recipe:
        loop = lengthen(loop, recipe)
    contact = {s: step_of(loop, s, contact[s], recipe.get("contact")) for s in rig.SIDES}
    pace = recipe["speed"]
    seconds = recipe.get("cycle", n / FPS * speed / pace)
    # The clip keeps its number of frames; the treadmill runs at the speed that fits its real length.
    treadmill = pace * seconds / (n / FPS)
    out = stand_feet(body, loop, contact, treadmill, True, recipe.get("land"))
    share = {s: round(float(c.mean()), 2) for s, c in contact.items()}
    print(f"motion:   actor {speed:.2f} m/s, cycle {n / FPS:.2f} -> {seconds:.2f} s, on the ground {share}, stride {pace * seconds:.2f} m")
    return out, {"seconds": round(seconds, 4), "stride": round(pace * seconds, 4)}


def best_cycle(motion: Motion, down: np.ndarray, speed: float) -> tuple[int, int]:
    """From one landing of the left foot to a later one, where the poses match best."""
    starts = [a for a, _ in runs(down, False) if a > 0]
    local = locals_of(motion)
    pose = np.concatenate([rig.quaternions(local[b]) for b in ("thigh_l", "thigh_r", "calf_l", "calf_r", "upperarm_l", "upperarm_r", "spine_02")], -1)
    shortest, longest = (0.75, 1.35) if speed < 2.2 else (0.5, 0.85)
    best = (1e9, 0, 0)
    for a in starts or [0]:
        for b in range(a + int(shortest * FPS), min(a + int(longest * FPS), len(motion) - 1)):
            gap = np.abs(np.abs(np.sum(pose[a].reshape(-1, 4) * pose[b].reshape(-1, 4), -1)) - 1).sum()
            best = min(best, (gap, a, b))
    if best[2] == 0:  # the landing came too late in the take for a whole cycle: start at any frame
        for a in range(len(motion) - int(shortest * FPS) - 1):
            for b in range(a + int(shortest * FPS), min(a + int(longest * FPS), len(motion))):
                gap = np.abs(np.abs(np.sum(pose[a].reshape(-1, 4) * pose[b].reshape(-1, 4), -1)) - 1).sum()
                best = min(best, (gap, a, b))
    return best[1], best[2]


def step_of(motion: Motion, side: str, down: np.ndarray, share: float | None) -> np.ndarray:
    """The one contact of a foot in a cycle: from its landing until the heel is high and the toes let
    go. A faster runner lands later: `share` is how much of the cycle the foot is down."""
    n = len(down)
    a, b = max(runs(down, True), key=lambda r: r[1] - r[0])
    pitch = np.arcsin(motion.turns[f"foot_{side}"][:, 1, 0])
    end = next((i for i in range((a + b) // 2, a + n) if pitch[i % n] < np.radians(-46)), b)
    start = a if share is None else end - round(share * n)
    out = np.zeros(n, dtype=bool)
    out[np.arange(start, end) % n] = True
    return out


def lengthen(motion: Motion, recipe: dict) -> Motion:
    """A run made faster: wider swings of thighs and arms, higher heels, more lean."""
    local = locals_of(motion)
    for bone, gain in (("thigh", recipe["stride"]), ("calf", recipe["knee"]), ("upperarm", recipe["arms"])):
        for s in rig.SIDES:
            q = rig.quaternions(local[f"{bone}_{s}"])
            q = q * np.where(np.sum(q * q[:1], -1, keepdims=True) < 0, -1, 1)
            middle = rig.unit(q.mean(0))
            base = rig.matrices(middle)
            away = rig.quaternions(base.T @ rig.matrices(q))
            away = away * np.where(away[:, 3:] < 0, -1, 1)
            angle = 2 * np.arccos(np.clip(away[:, 3], -1, 1)) * gain
            local[f"{bone}_{s}"] = base @ turn(away[:, :3] + [1e-9, 0, 0], angle)
    turns = globals_of(local)
    lean = turn(RIGHT, -np.radians(recipe["lean"]))
    for bone in ("spine_01", "spine_02", "spine_03", *[f"{b}_{s}" for b in ("clavicle", "upperarm", "lowerarm", "hand") for s in rig.SIDES]):
        turns[bone] = lean @ turns[bone]
    return Motion(turns, motion.hips, motion.feet)


def standing(motion: Motion) -> Motion:
    """Face forward, with the middle of the feet at the origin."""
    heading = np.median(np.unwrap(yaw_of(motion.turns["pelvis"])))
    middle = np.median((motion.feet["ankle_l"] + motion.feet["ankle_r"]) / 2, axis=0)
    turned = face_forward(motion, float(heading), middle)
    return Motion(turned.turns, turned.hips - [0.03, 0, 0], {n: x - [0.03, 0, 0] for n, x in turned.feet.items()})


def make_stand(take: Motion, body: Body, recipe: dict) -> tuple[Motion, dict]:
    take = steady(standing(take), 3)
    a, b = loop_of(take, *(round(t * FPS) for t in recipe["at"]))
    loop = crossfade(take, a, b, min(45, a))
    down = {s: on_ground(loop, s, 0.22, True) for s in rig.SIDES}
    loop = calm_head(ease_hands(ease_arms(square_feet(loop, down), recipe.get("hang", 0.0)), recipe.get("hands", 180)), recipe.get("life", 0.35))
    return stand_tall(body, stand_feet(body, loop, down, 0.0, True)), {"seconds": round((b - a) / FPS, 4)}


def stand_tall(body: Body, motion: Motion) -> Motion:
    """Raise the hips until the leg that carries is as good as straight."""
    at = joints(body, motion)
    reach = np.maximum(*(np.linalg.norm(at[f"foot_{s}"] - at[f"thigh_{s}"], axis=1) for s in rig.SIDES))
    tall = Motion(dict(motion.turns), motion.hips + UP * (0.995 * body.leg - np.percentile(reach, 70)), motion.feet)
    goals = {s: at[f"foot_{s}"] for s in rig.SIDES}
    return bend_legs(body, tall, goals)


def loop_of(motion: Motion, a: int, b: int) -> tuple[int, int]:
    """Two frames near `a` and `b` where the body is in the same pose, and moves the same way."""
    parts = [f"{b}_{s}" for b in ("upperarm", "lowerarm", "thigh") for s in rig.SIDES] + ["spine_01", "spine_03"]
    local = locals_of(motion)
    pose = np.concatenate([local[p].reshape(len(motion), 9) for p in parts], 1)
    pose = np.concatenate([pose, np.gradient(pose, axis=0) * 8, motion.hips * 6], 1)
    early, late = np.arange(a, a + 60, 3), np.arange(max(b - 75, a + 210), min(b + 30, len(motion) - 1), 3)
    gap = np.linalg.norm(pose[early][:, None] - pose[late][None], axis=2)
    i, j = np.unravel_index(gap.argmin(), gap.shape)
    return int(early[i]), int(late[j])


def make_air(take: Motion, body: Body, recipe: dict) -> tuple[Motion, dict]:
    """From leaving the ground to touching it: the game moves the feet along the arc, so here the
    hips keep to their height above it."""
    a, b = (round(t * FPS) for t in recipe["at"])
    path = take.hips[b] - take.hips[a]
    heading = np.arctan2(-path[2], path[0]) if np.linalg.norm(path[[0, 2]]) > 0.6 else np.median(yaw_of(take.turns["pelvis"][a:b]))
    motion = face_forward(take, float(heading), take.hips[a]).pick(np.arange(a, b + 1.0))
    n = len(motion)
    k = np.linspace(0, 1, n)
    hips = motion.hips.copy()
    hips[:, 0] = 0
    hips[:, 2] -= hips[:, 2].mean()
    height = body.head["thigh_l"][1]
    hips[:, 1] = height * (0.985 - 0.03 * np.sin(np.pi * k))
    return calm_head(steady(Motion(motion.turns, hips), 2), 0.6), {"seconds": round((n - 1) / FPS, 4)}


def make_land(take: Motion, body: Body, recipe: dict) -> tuple[Motion, dict]:
    a, b = (round(t * FPS) for t in recipe["at"])
    motion = face_forward(take, float(np.median(yaw_of(take.turns["pelvis"][a:b]))), (take.feet["ankle_l"][b] + take.feet["ankle_r"][b]) / 2).pick(np.arange(a, b + 1.0))
    down = {s: np.ones(len(motion), dtype=bool) for s in rig.SIDES}
    return stand_feet(body, calm_head(square_feet(motion, down), 0.6), down, 0.0, False), {"seconds": round((b - a) / FPS, 4)}


def make_swim(take: Motion, body: Body, recipe: dict) -> tuple[Motion, dict]:
    """One stroke, lying in the surface with the middle of the body over the origin."""
    # Swum in the air, hanging in one place: the way the head points is forward.
    ahead = take.turns["spine_02"][:, :, 1].mean(0)
    motion = face_forward(take, float(np.arctan2(-ahead[2], ahead[0])), take.hips[0])
    local = locals_of(motion)
    pose = np.stack([rig.quaternions(local[b]) for b in ("upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "thigh_l", "calf_l")], 1)
    near = recipe["cycle_near"] * FPS
    best = (1e9, 0, 0)
    for a in range(int(0.15 * len(pose)), int(0.7 * len(pose)), 2):
        for b in range(int(a + near * 0.7), min(int(a + near * 1.35), len(pose) - 1)):
            best = min(best, (np.abs(np.abs(np.sum(pose[a] * pose[b], -1)) - 1).sum(), a, b))
    _, a, b = best
    cut = motion.pick(np.arange(a, b + 1.0))
    ahead = np.outer(np.arange(len(cut)) / (len(cut) - 1), cut.hips[-1] - cut.hips[0])
    speed = float(np.linalg.norm(cut.hips[-1, [0, 2]] - cut.hips[0, [0, 2]]) / (len(cut) - 1) * FPS)
    loop = periodic(Motion(cut.turns, cut.hips - ahead), 9)
    hips = loop.hips - loop.hips.mean(0) + [-0.1, 0, 0]
    chest = joints(body, Motion(loop.turns, hips))["spine_03"][:, 1].mean()
    hips[:, 1] += SURFACE - 0.09 - chest
    seconds = (b - a) / FPS
    print(f"motion:   stroke of {seconds:.2f} s at {speed:.2f} m/s")
    return Motion(loop.turns, hips), {"seconds": round(seconds, 4), "stride": round(max(speed, 0.6) * seconds, 4)}


def lying(take: Motion, frame: float) -> Motion:
    """The take turned so that the body lies along x, feet forward, hips over the origin."""
    i = int(frame)
    line = (take.feet["ankle_l"][i] + take.feet["ankle_r"][i]) / 2 - take.hips[i]
    return face_forward(take, float(np.arctan2(-line[2], line[0])), take.hips[i])


def on_mattress(body: Body, motion: Motion) -> Motion:
    """Rest the back on the bed: the hips one body's thickness above it."""
    low = joints(body, motion)
    back = np.minimum(low["spine_03"][:, 1] - 0.10, motion.hips[:, 1] - 0.085)
    hips = motion.hips - np.outer(np.full(len(motion), back.min()), UP)
    return Motion(motion.turns, hips, motion.feet)


def rest_limbs(motion: Motion, body: Body, amount: float = 1.0) -> Motion:
    """Lying at ease: legs nearly straight, heels on the sheet, arms along the body, palms down."""
    turns = dict(motion.turns)
    n = len(motion)
    for s, out in (("l", -1.0), ("r", 1.0)):
        leg = rig.frame(np.tile([1.0, 0.035, 0.09 * out], (n, 1)), np.tile([0.0, 0.25 * out, 1.0], (n, 1)))
        shin = rig.frame(np.tile([1.0, -0.075, 0.06 * out], (n, 1)), np.tile([0.0, 0.25 * out, 1.0], (n, 1)))
        foot = np.tile(turn(FORWARD, 0.45 * out) @ turn(RIGHT, np.radians(62)), (n, 1, 1))
        arm = rig.frame(np.tile([0.93, -0.06, 0.28 * out], (n, 1)), np.tile([0.0, 1.0, 0.2 * out], (n, 1)))
        fore = rig.frame(np.tile([0.98, 0.02, 0.05 * out], (n, 1)), np.tile([0.0, 1.0, 0.2 * out], (n, 1)))
        hand = rig.frame(np.tile([0.99, -0.03, 0.02 * out], (n, 1)), np.cross(np.tile([0.0, -1.0, 0.0], (n, 1)), np.tile([1.0, 0, 0], (n, 1))))
        for bone, goal in ((f"thigh_{s}", leg), (f"calf_{s}", shin), (f"foot_{s}", foot), (f"ball_{s}", foot),
                           (f"upperarm_{s}", arm), (f"lowerarm_{s}", fore), (f"hand_{s}", hand)):  # fmt: skip
            turns[bone] = slerp(turns[bone], goal, amount)
    return Motion(turns, motion.hips, motion.feet)


def make_lie(take: Motion, body: Body, recipe: dict) -> tuple[Motion, dict]:
    """Asleep: one held pose, breathing slowly (a breath in four seconds, a head that stirs)."""
    middle = np.mean(recipe["at"]) * FPS
    n = 8 * FPS
    held = lying(take, middle).pick(np.full(n, middle))
    held = rest_limbs(held, body)
    turns = dict(held.turns)
    t = np.arange(n) / n * 2 * np.pi
    breath = np.sin(2 * t)
    back = turn(RIGHT, np.pi / 2)
    for bone, share in (("pelvis", 0.0), ("spine_01", 0.0), ("spine_02", 0.012), ("spine_03", 0.022)):
        turns[bone] = turn(RIGHT, breath * share) @ np.tile(back, (n, 1, 1))
    pillow = turn(RIGHT, np.radians(-24))
    aside = turn(UP, 0.35 + 0.05 * np.sin(t))
    turns["neck_01"] = np.tile(turn(RIGHT, np.radians(-12)) @ back, (n, 1, 1))
    turns["head"] = np.tile(pillow @ back, (n, 1, 1)) @ aside
    for s in rig.SIDES:
        turns[f"clavicle_{s}"] = np.tile(back, (n, 1, 1)) @ turn(FORWARD, (0.03 if s == "l" else -0.03) * breath)
    hips = np.tile([0.0, 0.10, 0.0], (n, 1)) + np.outer(breath, [0, 0.0015, 0])
    return Motion(turns, hips), {"seconds": n / FPS}


def make_get_up(take: Motion, body: Body, recipe: dict, takes) -> tuple[Motion, dict]:
    """Out of bed in one unit of progress: sit up (0 to 0.3), swing the legs over the edge while the
    game moves and turns the body (0.25 to 0.65), and rise from the edge (0.65 to 1)."""
    n = 133
    p = np.linspace(0, 1, n)
    a, b = (t * FPS for t in recipe["at"])
    asleep = make_lie(take, body, {"at": [6.4, 9.4]})[0].pick(np.zeros(n))
    sitting = lying(take, a).pick(a + (b - a) * step(p, 0.02, 0.33))
    sitting = Motion(sitting.turns, np.tile([0.0, 0.10, 0.0], (n, 1)))
    chair = takes(recipe["rise"])
    c, d = (t * FPS for t in recipe["rise_at"])
    heading = float(np.median(yaw_of(chair.turns["pelvis"][int(c) : int(d)])))
    feet = (chair.feet["ankle_l"][int(c)] + chair.feet["ankle_r"][int(c)]) / 2
    chair = face_forward(chair, heading, feet)
    rise = chair.pick(c + (d - c) * np.clip((p - 0.6) / 0.4, 0, 1))
    seat = MATTRESS + 0.10
    drop = (rise.hips[0, 1] - seat) * (1 - step(p, 0.62, 0.86))
    rise = Motion(rise.turns, rise.hips - np.outer(drop, UP))
    rise = stand_feet(body, rise, {s: np.ones(n, dtype=bool) for s in rig.SIDES}, 0.0, False)
    # The wrists of the chair take flip over: hands as when standing.
    resting = locals_of(make_stand_pose(takes("113_21"), body, n))
    for s in rig.SIDES:
        rise.turns[f"hand_{s}"] = rise.turns[f"lowerarm_{s}"] @ resting[f"hand_{s}"]
    lie_to_sit = mix(asleep, sitting, step(p, 0.0, 0.16))
    # As the rules move the body from the mattress to the floor beside it: the hips stay on the edge.
    out = mix(lie_to_sit, rise, step(p, 0.25, 0.65))
    end = make_stand_pose(takes("113_21"), body, n)
    out = mix(out, end, step(p, 0.86, 1.0))
    # Swinging the legs over the edge: they lift a little and stay together.
    lift = np.sin(np.pi * np.clip((p - 0.28) / 0.34, 0, 1)) ** 2
    turns = dict(out.turns)
    for s in rig.SIDES:
        for bone in ("thigh", "calf", "foot", "ball"):
            turns[f"{bone}_{s}"] = turn(RIGHT, 0.22 * lift) @ turns[f"{bone}_{s}"]
    return Motion(turns, out.hips), {"seconds": 2.2}


def make_stand_pose(take: Motion, body: Body, n: int) -> Motion:
    a = 0.7 * FPS
    down = {s: np.ones(n, dtype=bool) for s in rig.SIDES}
    held = calm_head(ease_hands(ease_arms(square_feet(standing(take).pick(np.full(n, a)), down), 1.0)), 0.0)
    return stand_tall(body, stand_feet(body, held, down, 0.0, False))


def mix(a: Motion, b: Motion, k: np.ndarray) -> Motion:
    la, lb = locals_of(a), locals_of(b)
    return Motion(globals_of({n: slerp(la[n], lb[n], k, True) for n in la}), a.hips * (1 - k[:, None]) + b.hips * k[:, None])


# --- posed clips ---------------------------------------------------------------------------------


def pose(body: Body, n: int, hips: np.ndarray, pelvis: np.ndarray, spine: list[np.ndarray], look: np.ndarray, shrug: dict[str, np.ndarray],
         hands: dict[str, tuple], feet: dict[str, tuple]) -> Motion:  # fmt: skip
    """Build a motion from where hips, hands and feet are. `spine` adds up joint by joint; a hand is
    (wrist, hand rotation, elbow axis), a foot (ankle, foot rotation, knee axis, toe rotation)."""
    turns = {"pelvis": pelvis}
    for bone, extra in zip(("spine_01", "spine_02", "spine_03"), spine, strict=True):
        turns[bone] = turns[rig.PARENT[bone]] @ extra
    turns["neck_01"] = slerp(turns["spine_03"], look, 0.5)
    turns["head"] = look
    for s in rig.SIDES:
        turns[f"clavicle_{s}"] = turns["spine_03"] @ shrug[s]
        for bone in ("upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "ball"):
            turns[f"{bone}_{s}"] = np.tile(np.eye(3), (n, 1, 1))
    at = joints(body, Motion(turns, hips))
    for s in rig.SIDES:
        wrist, hand, elbow = hands[s]
        turns[f"upperarm_{s}"], turns[f"lowerarm_{s}"] = bend(at[f"upperarm_{s}"], wrist, body.upper, body.fore, elbow, False)
        turns[f"hand_{s}"] = hand
        ankle, foot, knee, toes = feet[s]
        turns[f"thigh_{s}"], turns[f"calf_{s}"] = bend(at[f"thigh_{s}"], ankle, body.thigh, body.shin, knee, True)
        turns[f"foot_{s}"], turns[f"ball_{s}"] = foot, toes
    return Motion(turns, hips)


def hold(phase: np.ndarray, held: float) -> tuple[np.ndarray, np.ndarray]:
    """A limb that holds on for the first part of its cycle and then reaches for the next hold:
    how far through its travel it is (0 at the top, 1 at the bottom), and how far off the wall."""
    phase = phase % 1.0
    u = np.clip((phase - held) / (1 - held), 0, 1)
    speed = (1 - held) / held  # of the wall going by, so that letting go and taking hold are smooth
    back = (2 * u**3 - 3 * u**2 + 1) + (u**3 - 2 * u**2 + u) * speed + (u**3 - u**2) * speed
    return np.where(phase < held, phase / held, back), np.sin(np.pi * u) ** 2 * (phase >= held)


def make_climb(body: Body) -> tuple[Motion, dict]:
    """Up a rough stone wall, hand over hand: opposite hand and foot hold while the others reach.
    The knees point out to the sides, for the thighs are longer than the room before the wall."""
    n = 48
    p = np.arange(n) / n
    stride, held = 1.25, 0.52
    size = body.leg / 0.86
    travelled = stride * held
    w = 2 * np.pi
    sway = np.sin(w * (p - 0.05))
    ones = np.ones(n)
    hips = np.stack([-0.05 + 0.015 * np.cos(2 * w * p), 0.90 * size + 0.02 * np.cos(2 * w * (p - 0.12)), 0.05 * sway], -1)
    pelvis = turn(UP, 0.14 * sway) @ turn(FORWARD, 0.11 * sway) @ np.tile(turn(RIGHT, -0.12), (n, 1, 1))
    spine = [turn(RIGHT, 0.04 * ones) @ turn(UP, -0.11 * sway) @ turn(FORWARD, -0.075 * sway)] * 3
    look = turn(UP, 0.10 * np.sin(w * (p - 0.2))) @ np.tile(turn(RIGHT, 0.38), (n, 1, 1))
    hands, feet, shrug = {}, {}, {}
    for s, out, start in (("l", -1.0, 0.0), ("r", 1.0, 0.5)):
        travel, off = hold(p + start, held)
        wrist = np.stack([WALL - 0.055 - 0.11 * off, 1.93 * size - travelled * travel, out * (0.22 + 0.06 * travel + 0.03 * off)], -1)
        fingers = np.stack([0.10 + 0.25 * off, ones, -out * (0.10 + 0.12 * travel)], -1)
        palm = np.tile([1.0, 0.0, 0.0], (n, 1))
        # Reaching up the elbow points out and back; pulling, down and out.
        low = travel[:, None]
        elbow = np.array([-0.8 * out, 0.2 * out, 0.1]) * (1 - low) + np.array([-0.35 * out, 0.45 * out, 0.85]) * low
        hands[s] = (wrist, rig.frame(fingers, np.cross(palm, fingers)), elbow)
        shrug[s] = turn(FORWARD, -out * (0.40 - 0.38 * travel))
        travel, off = hold(p + start + 0.5, held)
        ball = np.stack([WALL - 0.08 - 0.10 * off, 0.56 * size - travelled * travel, out * (0.17 + 0.03 * off - 0.02 * travel)], -1)
        # Standing on the front of the shoe: the heel hangs low at first and lifts at the end.
        foot = turn(UP, -out * 0.45 * ones) @ turn(RIGHT, 0.32 - 0.62 * travel - 0.25 * off)
        ankle = ball - foot @ body.sole[s]["ball"]
        knee = np.stack([-out * (0.95 - 0.5 * travel), 0 * p, 0.45 + 0.4 * travel], -1)
        feet[s] = (ankle, foot, knee, foot @ turn(RIGHT, 0.25 * travel))
    return pose(body, n, hips, pelvis, spine, look, shrug, hands, feet), {"seconds": round(stride / 2.4, 4), "stride": stride}


def make_mantle(body: Body) -> tuple[Motion, dict]:
    """Over a ledge 1.35 m up, in one unit of progress. The rules carry the feet up (0 to 0.6) and
    then in over the edge (0.4 to 1); the hands stay on the ledge until the first foot is up."""
    n = 61
    p = np.linspace(0, 1, n)
    size = body.leg / 0.86
    ledge, into = 1.35, 0.77
    origin = np.stack([into * step(p, 0.4, 1.0), ledge * step(p, 0.0, 0.6), 0 * p], -1)
    keys = lambda *kv: np.stack([np.interp(p, [k for k, _ in kv], [v[i] for _, v in kv]) for i in range(len(kv[0][1]))], -1)  # noqa: E731
    ease = lambda x: blur(x, 3)  # noqa: E731
    # The hips, in the world: hang, drive up close to the wall, over the edge in a crouch, stand up.
    up = size * 0.93
    hips = ease(keys((0, (0.02, up)), (0.12, (0.0, up - 0.03)), (0.3, (0.07, 1.22)), (0.46, (0.16, ledge + 0.38)), (0.6, (0.38, ledge + 0.60)), (0.78, (0.60, ledge + 0.78)), (0.95, (into, ledge + up - 0.01)), (1, (into, ledge + up))))
    hips = np.column_stack([hips, 0.03 * np.sin(np.pi * p) ** 2]) - origin
    pitch = ease(keys((0, (0.05,)), (0.3, (-0.35,)), (0.5, (-0.75,)), (0.7, (-0.5,)), (0.9, (-0.12,)), (1, (-0.03,))))[:, 0]
    pelvis = turn(UP, 0.18 * np.sin(np.pi * p)) @ turn(RIGHT, pitch)
    curl = -0.10 * np.sin(np.pi * np.clip(p / 0.9, 0, 1)) ** 2
    spine = [turn(RIGHT, curl)] * 3
    look = turn(RIGHT, ease(keys((0, (0.55,)), (0.35, (0.1,)), (0.55, (-0.35,)), (0.8, (-0.12,)), (1, (0.0,))))[:, 0])
    down = np.concatenate([np.zeros((n, 1)), -np.ones((n, 1)), np.zeros((n, 1))], 1)
    at_rest = make_hang(body, n)
    hands, feet, shrug = {}, {}, {}
    for s, out in (("l", -1.0), ("r", 1.0)):
        spot = np.array([WALL + 0.02, ledge + 0.055, out * 0.24]) - origin
        gone = step(p, 0.55 + (0.05 if s == "r" else 0.0), 0.86)
        wrist = spot * (1 - gone[:, None]) + at_rest[s][0] * gone[:, None] - np.outer(np.sin(np.pi * gone) * 0.10, [1.0, 0, 0])
        fingers = np.tile([1.0, 0.12, -out * 0.35], (n, 1))
        hand = slerp(rig.frame(fingers, np.cross(down, fingers)), at_rest[s][1], gone)
        elbow = np.tile([0.35, -out * 1.0, 0.9], (n, 1)) * (1 - gone[:, None]) + np.tile([0.0, 0.0, 1.0], (n, 1)) * gone[:, None]
        hands[s] = (wrist, hand, elbow)
        shrug[s] = turn(FORWARD, -out * 0.45 * (1 - step(p, 0.05, 0.4)))
        ankle_y = body.head[f"foot_{s}"][1]
        final = np.array([into, ledge + ankle_y, out * 0.11])
        if s == "r":  # the leading leg: knee up beside the hands, foot on the ledge
            world = keys((0, (0.12, 0.20, 0.13)), (0.15, (0.13, 0.42, 0.14)), (0.32, (0.08, 1.02, 0.20)), (0.46, (0.36, ledge + 0.22, 0.2)), (0.56, (into - 0.04, ledge + ankle_y + 0.01, 0.15)), (1, final))
        else:  # the other pushes off the wall and follows
            world = keys((0, (0.12, 0.12, -0.12)), (0.12, (0.14, 0.10, -0.12)), (0.38, (0.10, 0.72, -0.13)), (0.55, (0.02, ledge - 0.10, -0.15)), (0.68, (0.16, ledge + 0.22, -0.15)), (0.86, (into - 0.03, ledge + ankle_y + 0.02, -0.12)), (1, final))
        ankle = ease(world) - origin
        tilt = keys((0, (0.45,)), (0.3, (-0.2,)), (0.5, (-0.25,)), (0.6, (0.0,)), (1, (0.0,))) if s == "r" else keys((0, (0.4,)), (0.3, (-0.3,)), (0.6, (-0.9,)), (0.8, (-0.35,)), (0.9, (0.0,)), (1, (0.0,)))
        foot = turn(UP, np.full(n, -out * 0.1)) @ turn(RIGHT, ease(tilt)[:, 0])
        knee = np.tile([0.18 * out, 0.0, 1.0], (n, 1))
        feet[s] = (ankle, foot, knee, foot)
    out_motion = pose(body, n, hips, pelvis, spine, look, shrug, hands, feet)
    return out_motion, {"seconds": 0.46}


def make_hang(body: Body, n: int) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Hands of someone standing at ease, to end a posed clip on."""
    out = {}
    for s, side in (("l", -1.0), ("r", 1.0)):
        shoulder = body.head[f"upperarm_{s}"]
        wrist = np.tile(shoulder + [0.05, -(body.upper + body.fore) * 0.985, side * 0.07], (n, 1))
        fingers = np.tile([0.12, -1.0, 0.0], (n, 1))
        palm = np.tile([-0.25, 0.0, -side], (n, 1))
        out[s] = (wrist, rig.frame(fingers, np.cross(palm, fingers)))
    return out


def make_tread(body: Body) -> tuple[Motion, dict]:
    """Treading water: the head out, hands sculling, legs circling one after the other."""
    n = 96
    p = np.arange(n) / n
    w = 2 * np.pi
    size = body.leg / 0.86
    hips = np.stack([-0.06 + 0 * p, SURFACE - 0.66 * size + 0.018 * np.sin(2 * w * p), 0.01 * np.sin(w * p)], -1)
    pelvis = turn(UP, 0.05 * np.sin(w * p)) @ np.tile(turn(RIGHT, -0.22), (n, 1, 1))
    spine = [np.tile(turn(RIGHT, 0.03), (n, 1, 1))] * 3
    look = np.tile(turn(RIGHT, 0.06), (n, 1, 1)) @ turn(UP, 0.04 * np.sin(w * p))
    hands, feet, shrug = {}, {}, {}
    chest = hips[:, 1].mean() + 0.36 * size
    for s, out, start in (("l", -1.0, 0.0), ("r", 1.0, 0.5)):
        q = w * (2 * p)
        wrist = np.stack([0.34 + 0.05 * np.sin(q + 0.6), chest - 0.02 + 0.035 * np.sin(2 * q), out * (0.40 + 0.13 * np.sin(q))], -1)
        fingers = np.stack([np.ones(n), -0.05 + 0 * p, -out * (0.25 + 0.2 * np.sin(q))], -1)
        palm = np.stack([0 * p, -np.ones(n), out * 0.45 * np.cos(q)], -1)
        hands[s] = (wrist, rig.frame(fingers, np.cross(palm, fingers)), np.tile([0.0, -out * 0.9, 0.8], (n, 1)))
        shrug[s] = np.tile(np.eye(3), (n, 1, 1))
        c = w * (p + start)
        ankle = np.stack([-0.02 + 0.20 * np.cos(c), hips[:, 1] - 0.66 * size + 0.13 * np.sin(c), out * (0.19 + 0.09 * np.sin(c))], -1)
        foot = turn(RIGHT, -0.75 + 0.45 * np.sin(c)) @ turn(UP, np.full(n, 0.0))
        feet[s] = (ankle, foot, np.tile([0.45 * out, 0.0, 1.0], (n, 1)), foot)
    return pose(body, n, hips, pelvis, spine, look, shrug, hands, feet), {"seconds": 1.9}


# --- writing -------------------------------------------------------------------------------------


def write(path: str, body: Body, clips: dict[str, tuple[Motion, dict]]) -> dict:
    gltf = rig.Gltf()
    nodes = rig.add_skeleton(gltf, body.head, body.rest)
    gltf.add("scenes", {"name": "Motion", "nodes": [0]})
    # A skin makes importers see these nodes as a skeleton.
    skin = rig.add_skin(gltf, body.head, body.rest)
    dot = {
        "POSITION": gltf.accessor(np.array([[0, 0, 0], [0, 1e-4, 0], [1e-4, 0, 0]], dtype=np.float32), 34962, bounds=True),
        "JOINTS_0": gltf.accessor(np.zeros((3, 4), dtype=np.uint8), 34962),
        "WEIGHTS_0": gltf.accessor(np.tile(np.array([1, 0, 0, 0], dtype=np.float32), (3, 1)), 34962),
    }
    gltf.doc["scenes"][0]["nodes"].append(gltf.add("nodes", {"name": "Dot", "mesh": gltf.add("meshes", {"primitives": [{"attributes": dot}]}), "skin": skin}))
    facts = {}
    for name, (motion, about) in clips.items():
        loop = about.get("loop", False)
        local = locals_of(motion)
        pelvis = pelvis_of(body, motion)
        frames = len(motion) + (1 if loop else 0)
        time = gltf.accessor((np.linspace(0, about["seconds"], frames)).astype(np.float32), bounds=True)
        samplers, channels = [], []
        tracks = [("pelvis", "translation", pelvis)] + [(b, "rotation", rig.quaternions(m)) for b, m in local.items()]
        for bone, kind, value in tracks:
            value = follow(value) if kind == "rotation" else value
            value = np.concatenate([value, value[:1]]) if loop else value
            samplers.append({"input": time, "output": gltf.accessor(value.astype(np.float32)), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": nodes[bone], "path": kind}})
        gltf.add("animations", {"name": name, "samplers": samplers, "channels": channels})
        facts[name] = about
    size = gltf.write(path)
    print(f"motion: {len(clips)} clips -> {path} ({size // 1024} kB)")
    return {"leg": round(body.leg, 4), "clips": facts}


def make(recipe: dict, body: Body, takes) -> tuple[Motion, dict]:
    kind = recipe["make"]
    if kind in ("climb", "mantle", "tread"):
        motion, about = {"climb": make_climb, "mantle": make_mantle, "tread": make_tread}[kind](body)
    elif kind == "get_up":
        motion, about = make_get_up(takes(recipe["from"]), body, recipe, takes)
    else:
        maker = {"gait": make_gait, "stand": make_stand, "air": make_air, "land": make_land, "swim": make_swim, "lie": make_lie}[kind]
        motion, about = maker(takes(recipe["from"]), body, recipe)
    return motion, about | {"loop": kind in ("gait", "stand", "swim", "lie", "climb", "tread")}


def main() -> None:
    args = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else sys.argv[1:]
    source, cache, person, out_dir = args[:4]
    with open(source, encoding="utf-8") as f:
        recipes = json.load(f)["clips"]
    body = Body(person)
    known: dict[str, Motion] = {}

    def takes(name: str) -> Motion:
        if name not in known:
            known[name] = retarget(os.path.join(cache, f"{name}.glb"), body)
        return known[name]

    clips = {}
    for name, recipe in recipes.items():
        clips[name] = make(recipe, body, takes)
        print(f"motion: {name}: {len(clips[name][0])} frames, {clips[name][1]}")
    facts = write(os.path.join(out_dir, "motion.glb"), body, clips)
    with open(os.path.join(out_dir, "motion.json"), "w", encoding="utf-8") as f:
        json.dump(facts, f, indent=1)


main()
