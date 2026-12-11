"""Parked vehicles for Parikia, modelled in Blender: a small hatchback, a compact saloon, a small
panel van and a step-through scooter, written to one glTF (`vehicles.glb`) that the web client
instances at the vehicles in world.json.

    blender -b -P assets/scripts/blender_vehicles.py -- assets/export/models/vehicles.glb

Conventions (the client and the rules rely on them):
- Blender units are metres, z up. The origin is the centre of the footprint at ground level (the
  bottom of the tyres), and the front faces +x. The glTF exporter turns Blender (x, y, z) into
  three.js (x, z, -y), the same mapping as the client's `toThree`, so the client turns a model by
  the core heading (radians counter-clockwise from east) about three's y axis, unchanged.
- Each model's bounding box is exactly SIZE for its kind (length along x, width, height), the
  numbers in VehicleKind::size (crates/core/src/world.rs) and VEHICLE_SIZE in osm_to_world.py. The
  script checks this and fails rather than export a model that disagrees with the collision box.
- Materials by name: Body (white; the client tints it per vehicle), Glass, Tyre, Trim (black
  plastic, pillars, wheel wells), Light (head lamps, number plates), TailLight, Rim (alloy
  wheels). Flat shaded, no textures, no UVs.

The car bodies are lofts of a Profile: smooth curves (Catmull-Rom through key points) for the
half-width, roof half-width, bottom, window line and roof along the length, sampled every 12-13 cm
into rings of sixteen points (sill, door, shoulder, window line, side glass, roof edge, crown on each
side), joined by quads. The sills rise over the wheels as round arches. Which band at which x is
glass (windscreen, side windows, rear window), black (B and C pillars) or body is decided from
window ranges along x. Each car is about 2,300-2,400 triangles: the body about 1,100, the four
wheels (tyre, dark well, five-spoke alloy, centre cap) about 1,000, lamps, mirrors and handles the rest.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

MATERIALS = ["Body", "Glass", "Tyre", "Trim", "Light", "TailLight", "Rim"]
SLOT = {name: i for i, name in enumerate(MATERIALS)}
# Base colours, so the .glb looks right in any viewer; the client sets its own materials by name.
COLOURS = {
    "Body": (0.9, 0.9, 0.9, 1),
    "Glass": (0.05, 0.07, 0.09, 1),
    "Tyre": (0.03, 0.03, 0.03, 1),
    "Trim": (0.06, 0.06, 0.065, 1),
    "Light": (0.9, 0.9, 0.85, 1),
    "TailLight": (0.6, 0.03, 0.03, 1),
    "Rim": (0.7, 0.72, 0.74, 1),
}

# Length (x), width (y), height (z) in metres, per core VehicleKind. Keep in sync with
# VehicleKind::size in crates/core/src/world.rs and VEHICLE_SIZE in osm_to_world.py.
SIZE = {"Car": (4.2, 1.78, 1.5), "Van": (4.5, 1.86, 1.9), "Scooter": (1.85, 0.7, 1.15)}


def catmull(keys: list, x: float) -> float:
    """A smooth curve through (x, value) keys (x descending, front to back): Catmull-Rom between the
    two keys either side of x, so roof and bonnet lines are rounded instead of polygonal."""
    xs = [k[0] for k in keys]
    i = max(0, min(len(keys) - 2, next((j for j in range(len(keys) - 1) if xs[j] >= x >= xs[j + 1]), len(keys) - 2)))
    p0, p1, p2, p3 = (keys[max(0, i - 1)][1], keys[i][1], keys[i + 1][1], keys[min(len(keys) - 1, i + 2)][1])
    t = (xs[i] - x) / (xs[i] - xs[i + 1]) if xs[i] != xs[i + 1] else 0.0
    return 0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)


class Profile:
    """A car body as smooth curves along its length (x from the nose at +length/2 to the tail):
    half-width, roof half-width, bottom, belt (the window line) and roof heights, as key points.
    `wheels` are the axles (x), `radius` the tyre radius; the sills rise over them as arches."""

    def __init__(self, length, half, roof_half, bottom, belt, roof, wheels, radius, top):
        self.length, self.half, self.roof_half = length, half, roof_half
        self.widest = max(v for _, v in half)
        self.bottom, self.belt, self.roof = bottom, belt, roof
        self.wheels, self.radius, self.top = wheels, radius, top

    def arch(self, x: float) -> float:
        """Height of the wheel arch's edge at x (0 away from the wheels)."""
        reach = self.radius + 0.07
        return max([0.0] + [self.radius + math.sqrt(reach * reach - (x - w) ** 2) for w in self.wheels if abs(x - w) < reach])

    def ring(self, x: float) -> list:
        """Sixteen points round the body at x, counter-clockwise seen from the front: from the
        bottom of the right side up the door to the window line, the side glass, the roof edge and
        crown, then the same down the left."""
        width = min(self.widest, catmull(self.half, x))
        roof_half = min(width - 0.04, catmull(self.roof_half, x))
        roof = min(self.top, catmull(self.roof, x))
        belt = min(roof - 0.01, catmull(self.belt, x))
        bottom = catmull(self.bottom, x)
        arch = self.arch(x)
        z0 = max(bottom, arch)
        z1 = max(bottom + 0.1, arch)
        z2 = max(bottom + 0.28, arch + 0.02)
        z3 = max(z2 + 0.02, (z2 + belt) / 2 + 0.05)
        z3 = min(z3, belt - 0.005) if belt - 0.005 > z2 else z2 + 0.005
        glass_z = belt + (roof - 0.05 - belt) * 0.55
        right = [
            (-(width - 0.12), z0),
            (-(width - 0.03), z1),
            (-width, z2),
            (-width, z3),
            (-(width - 0.035), max(belt, z3 + 0.004)),
            (-((width - 0.035) * 0.45 + roof_half * 0.55), max(glass_z, z3 + 0.008)),
            (-roof_half, max(roof - 0.05, z3 + 0.012)),
            (-roof_half * 0.5, max(roof, z3 + 0.016)),
        ]
        left = [(-y, z) for y, z in reversed(right)]
        return [Vector((x, y, z)) for y, z in right + left]


# Bands of the ring: index k is the face between point k and k + 1, right side first.
SIDE_GLASS = (4, 5, 9, 10)
ROOF_GLASS = (6, 7, 8)


def body(bm, profile: Profile, step: float, glass) -> None:
    """Loft the profile's rings every `step` metres and cap the nose and tail. glass(x, band) names
    the material of the face at x in that band: Glass for windows, Trim for black pillars."""
    n = max(2, round(profile.length / step))
    xs = [profile.length / 2 - profile.length * i / n for i in range(n + 1)]
    rings = [[bm.verts.new(p) for p in profile.ring(x)] for x in xs]
    for (xa, a), (xb, b) in zip(zip(xs, rings), zip(xs[1:], rings[1:])):
        mid = (xa + xb) / 2
        for k in range(16):
            k1 = (k + 1) % 16
            f = bm.faces.new([a[k], a[k1], b[k1], b[k]])
            f.material_index = SLOT[glass(mid, k)]
    for ring, flip in ((rings[0], False), (rings[-1], True)):
        f = bm.faces.new(list(reversed(ring)) if flip else ring)
        f.material_index = SLOT["Body"]
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def windows(screen: tuple, sides: list, pillars: list, rear: tuple):
    """The glass(x, band) rule from window ranges along x: the windscreen and rear window across
    the roof bands, side windows (and black pillars between them) in the side bands."""

    def inside(x, span) -> bool:
        return span[1] <= x <= span[0]

    def glass(x: float, band: int) -> str:
        if band in ROOF_GLASS and (inside(x, screen) or inside(x, rear)):
            return "Glass"
        if band in SIDE_GLASS:
            if any(inside(x, p) for p in pillars):
                return "Trim"
            if any(inside(x, w) for w in sides):
                return "Glass"
        return "Body"

    return glass


def box(bm, centre, size, material: str, rotation=Matrix.Identity(3)) -> None:
    """An axis-aligned (then rotated) box: lamps, bumpers, mirrors, seats."""
    matrix = Matrix.Translation(Vector(centre)) @ rotation.to_4x4() @ Matrix.Diagonal((*size, 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix)
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = SLOT[material]


def cylinder(bm, centre, radius: float, depth: float, sides: int, material: str) -> None:
    """A cylinder across y (an axle's direction) centred at `centre`."""
    geom = bmesh.ops.create_cone(
        bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=depth,
        matrix=Matrix.Translation(centre) @ Matrix.Rotation(math.pi / 2, 4, "X"),
    )
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = SLOT[material]


def wheel(bm, x: float, y: float, radius: float, width: float, sides: int = 20, hub: float = 0.62) -> None:
    """A tyre (a cylinder across y) with an alloy rim set into its outer face, five spokes and a
    black centre cap: enough to read as a wheel from the street."""
    outward = 1 if y > 0 else -1
    cylinder(bm, (x, y, radius), radius, width, sides, "Tyre")
    face = y + outward * width / 2
    rim = radius * hub
    cylinder(bm, (x, face + outward * 0.004, radius), rim, 0.012, 16, "Trim")  # the dark well behind the spokes
    cylinder(bm, (x, face + outward * 0.012, radius), rim * 0.32, 0.012, 8, "Rim")  # hub
    for k in range(5):
        a = 2 * math.pi * k / 5
        spin = Matrix.Rotation(a, 3, "Y")
        centre = Vector((x, face + outward * 0.012, radius)) + spin @ Vector((rim * 0.6, 0, 0))
        box(bm, centre, (rim * 0.8, 0.012, rim * 0.22), "Rim", spin)
    cylinder(bm, (x, face + outward * 0.016, radius), rim * 0.14, 0.008, 6, "Trim")  # centre cap


def mirror(bm, x: float, reach: float, z: float, side: int) -> None:
    """A door mirror on a short arm; its housing reaches out to `reach`, the model's full width."""
    box(bm, (x, side * (reach - 0.09), z), (0.13, 0.18, 0.11), "Body")
    box(bm, (x - 0.066, side * (reach - 0.09), z), (0.005, 0.15, 0.08), "Glass")
    box(bm, (x + 0.02, side * (reach - 0.2), z - 0.04), (0.08, 0.08, 0.04), "Trim")


def lamps(bm, nose: float, tail: float, half: float, front_z: float, rear_z: float, rear_tall: float) -> None:
    """Head lamps at the front corners, tail lamps at the rear corners, number plates and a black
    lower grille (all inside the model's length, which is the collision box's)."""
    for side in (1, -1):
        box(bm, (nose - 0.09, side * (half - 0.26), front_z), (0.16, 0.28, 0.09), "Light")
        box(bm, (tail + 0.045, side * (half - 0.2), rear_z), (0.08, 0.24, rear_tall), "TailLight")
    box(bm, (nose - 0.06, 0, 0.36), (0.1, half * 1.1, 0.13), "Trim")  # lower grille
    box(bm, (nose - 0.045, 0, 0.48), (0.05, 0.52, 0.11), "Light")  # front plate
    box(bm, (tail + 0.045, 0, 0.5), (0.05, 0.52, 0.11), "Light")  # rear plate
    box(bm, (tail + 0.06, 0, 0.3), (0.1, half * 1.6, 0.06), "Trim")  # rear diffuser strip


def handles(bm, xs: list, half: float, z: float) -> None:
    for x in xs:
        for side in (1, -1):
            box(bm, (x, side * (half + 0.004), z), (0.16, 0.02, 0.035), "Trim")


def hatchback(bm) -> None:
    """A small modern five-door hatchback (4.2 m, Polo/Yaris/Clio class), the commonest car on the
    island: short bonnet, steep windscreen, roof falling to a near-vertical hatch."""
    h = 0.85  # half body width; the mirrors reach 0.89
    profile = Profile(
        4.2,
        half=[(2.1, h - 0.14), (1.9, h - 0.02), (1.4, h), (-1.6, h), (-2.0, h - 0.03), (-2.1, h - 0.12)],
        roof_half=[(2.1, h - 0.2), (1.1, h - 0.1), (0.4, h - 0.24), (-1.4, h - 0.26), (-2.1, h - 0.3)],
        bottom=[(2.1, 0.3), (1.8, 0.2), (-1.8, 0.2), (-2.1, 0.3)],
        belt=[(2.1, 0.55), (1.95, 0.74), (1.5, 0.86), (1.05, 0.93), (0.0, 0.97), (-1.5, 1.02), (-2.1, 0.98)],
        roof=[(2.1, 0.56), (1.95, 0.75), (1.5, 0.87), (1.05, 0.94), (0.3, 1.45), (-0.4, 1.5), (-1.3, 1.47), (-1.85, 1.36), (-2.05, 1.05), (-2.1, 0.99)],
        wheels=(1.3, -1.25),
        radius=0.31,
        top=1.5,
    )
    glass = windows(screen=(1.02, 0.32), sides=[(0.95, -0.25), (-0.37, -1.05), (-1.15, -1.62)], pillars=[(-0.25, -0.37), (-1.05, -1.15)], rear=(-1.88, -2.04))
    body(bm, profile, 0.12, glass)
    for x in profile.wheels:
        for side in (1, -1):
            wheel(bm, x, side * (h - 0.1), 0.31, 0.2)
    lamps(bm, 2.1, -2.1, h, 0.7, 1.08, 0.2)
    for side in (1, -1):
        mirror(bm, 0.92, 0.89, 1.02, side)
    handles(bm, [0.15, -0.85], h, 0.9)


def saloon(bm) -> None:
    """A compact modern saloon with a short boot (4.2 m), a low roof arching back to the boot lid."""
    h = 0.85
    profile = Profile(
        4.2,
        half=[(2.1, h - 0.14), (1.9, h - 0.02), (1.4, h), (-1.6, h), (-2.0, h - 0.03), (-2.1, h - 0.14)],
        roof_half=[(2.1, h - 0.2), (1.0, h - 0.1), (0.3, h - 0.26), (-1.0, h - 0.27), (-1.6, h - 0.12), (-2.1, h - 0.16)],
        bottom=[(2.1, 0.3), (1.8, 0.2), (-1.8, 0.2), (-2.1, 0.3)],
        belt=[(2.1, 0.54), (1.95, 0.72), (1.5, 0.83), (1.0, 0.89), (0.0, 0.93), (-1.6, 0.96), (-2.1, 0.92)],
        roof=[(2.1, 0.55), (1.95, 0.73), (1.5, 0.84), (1.0, 0.9), (0.2, 1.44), (-0.45, 1.5), (-1.0, 1.45), (-1.55, 1.08), (-1.7, 1.0), (-2.05, 0.98), (-2.1, 0.93)],
        wheels=(1.3, -1.3),
        radius=0.31,
        top=1.5,
    )
    glass = windows(screen=(0.97, 0.22), sides=[(0.88, -0.35), (-0.47, -1.15)], pillars=[(-0.35, -0.47)], rear=(-1.05, -1.52))
    body(bm, profile, 0.12, glass)
    for x in profile.wheels:
        for side in (1, -1):
            wheel(bm, x, side * (h - 0.1), 0.31, 0.2)
    lamps(bm, 2.1, -2.1, h, 0.68, 0.86, 0.12)
    for side in (1, -1):
        mirror(bm, 0.88, 0.89, 0.98, side)
    handles(bm, [0.1, -0.95], h, 0.86)


def van(bm) -> None:
    """A small modern panel van (Berlingo/Caddy class, 4.5 m): short sloping bonnet, tall load box
    with rounded roof edges, glass only in the cab and the rear doors."""
    h = 0.9  # the mirrors reach 0.93
    profile = Profile(
        4.5,
        half=[(2.25, h - 0.14), (2.05, h - 0.02), (1.6, h), (-2.15, h), (-2.25, h - 0.05)],
        roof_half=[(2.25, h - 0.2), (1.35, h - 0.1), (0.75, h - 0.14), (-2.25, h - 0.16)],
        bottom=[(2.25, 0.32), (2.0, 0.24), (-2.05, 0.24), (-2.25, 0.32)],
        belt=[(2.25, 0.6), (2.1, 0.82), (1.7, 0.98), (1.35, 1.05), (0.4, 1.1), (-2.25, 1.1)],
        roof=[(2.25, 0.62), (2.1, 0.84), (1.7, 0.99), (1.35, 1.07), (0.65, 1.84), (0.2, 1.9), (-2.15, 1.9), (-2.25, 1.86)],
        wheels=(1.42, -1.42),
        radius=0.32,
        top=1.9,
    )
    glass = windows(screen=(1.32, 0.66), sides=[(1.25, 0.2)], pillars=[], rear=(9.0, 9.0))
    body(bm, profile, 0.13, glass)
    for x in profile.wheels:
        for side in (1, -1):
            wheel(bm, x, side * (h - 0.1), 0.32, 0.21)
    lamps(bm, 2.25, -2.25, h, 0.8, 1.1, 0.34)
    for side in (1, -1):
        mirror(bm, 1.25, 0.93, 1.16, side)
        box(bm, (-2.24, side * 0.42, 1.48), (0.012, 0.62, 0.4), "Glass")  # rear door windows
        box(bm, (-0.45, side * (h + 0.004), 1.06), (2.9, 0.012, 0.025), "Trim")  # sliding-door rail
    box(bm, (-2.245, 0, 1.05), (0.012, 0.025, 1.5), "Trim")  # seam between the rear doors
    handles(bm, [0.55, -0.6], h, 0.98)


class Station:  # the scooter's rear body
    """A cross-section of a loft at `x`: the body's half-width at the sill and shoulder, the roof's
    half-width, and the heights of the bottom, the shoulder (belt line) and the roof."""

    def __init__(self, x, half, roof_half, bottom, belt, roof, bottom_half=None):
        self.x, self.half, self.roof_half = x, half, roof_half
        self.bottom, self.belt, self.roof = bottom, belt, roof
        self.bottom_half = half - 0.06 if bottom_half is None else bottom_half

    def ring(self) -> list:
        """Eight points, counter-clockwise seen from the front (+x): bottom right, sill, shoulder,
        roof edge, then the same on the left."""
        sill = self.bottom + 0.12
        right = [(-self.bottom_half, self.bottom), (-self.half, sill), (-self.half, self.belt), (-self.roof_half, self.roof)]
        left = [(-y, z) for y, z in reversed(right)]
        return [Vector((self.x, y, z)) for y, z in right + left]


# Bands of the ring (index of the face between point k and k+1).
LOWER_R, SIDE_R, WINDOW_R, ROOF, WINDOW_L, SIDE_L, LOWER_L, UNDER = range(8)


def loft(bm: bmesh.types.BMesh, stations: list, glass: dict) -> None:
    """Join the stations (front to back) with quads and cap both ends. `glass[s]` lists the bands
    of segment s (between station s and s + 1) that are glass; every other face is body."""
    rings = [[bm.verts.new(p) for p in st.ring()] for st in stations]
    for s, (a, b) in enumerate(zip(rings, rings[1:])):
        for k in range(8):
            k1 = (k + 1) % 8
            f = bm.faces.new([a[k], a[k1], b[k1], b[k]])
            f.material_index = SLOT["Glass" if k in glass.get(s, ()) else "Body"]
    for ring, flip in ((rings[0], False), (rings[-1], True)):
        f = bm.faces.new(list(reversed(ring)) if flip else ring)
        f.material_index = SLOT["Body"]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])


def scooter(bm) -> None:
    """A step-through scooter on its stand (1.85 m), the way most people get round Paros."""
    r = 0.22
    for x in (0.705, -0.64):
        wheel_x(bm, x, r, 0.11)
    box(bm, (0.08, 0, 0.27), (0.62, 0.32, 0.1), "Body")  # floorboard
    # Rear body under the seat, tapering towards the tail.
    rear = [
        Station(-0.12, 0.17, 0.15, 0.24, 0.5, 0.74, bottom_half=0.1),
        Station(-0.55, 0.19, 0.17, 0.28, 0.55, 0.8, bottom_half=0.12),
        Station(-0.925, 0.12, 0.08, 0.48, 0.62, 0.78, bottom_half=0.06),
    ]
    loft(bm, rear, {})
    box(bm, (-0.45, 0, 0.84), (0.66, 0.28, 0.09), "Trim")  # seat
    box(bm, (-0.89, 0, 0.7), (0.05, 0.14, 0.06), "TailLight")
    # Leg shield and the headset above the front wheel, leaning back like the fork.
    lean = Matrix.Rotation(math.radians(-18), 3, "Y")
    box(bm, (0.46, 0, 0.62), (0.1, 0.42, 0.72), "Body", lean)
    box(bm, (0.64, 0, 0.5), (0.05, 0.06, 0.6), "Trim", lean)  # fork
    box(bm, (0.68, 0, 0.36), (0.36, 0.13, 0.05), "Body")  # front mudguard
    box(bm, (0.36, 0, 1.0), (0.16, 0.5, 0.06), "Trim")  # handlebar
    box(bm, (0.4, 0, 0.98), (0.2, 0.2, 0.12), "Body")  # headset
    box(bm, (0.5, 0, 0.98), (0.03, 0.1, 0.06), "Light")
    for side in (1, -1):
        box(bm, (0.36, side * 0.3, 1.0), (0.06, 0.1, 0.05), "Trim")  # grips: the full width
        box(bm, (0.32, side * 0.2, 1.07), (0.04, 0.02, 0.14), "Trim")  # mirror stalks
        box(bm, (0.32, side * 0.24, 1.125), (0.03, 0.09, 0.05), "Trim")  # mirrors: the full height


def wheel_x(bm, x: float, radius: float, width: float) -> None:
    """A scooter wheel in the vehicle's middle plane."""
    wheel(bm, x, 0.0001, radius, width, sides=12, hub=0.6)


MODELS = {"Hatchback": ("Car", hatchback), "Saloon": ("Car", saloon), "Van": ("Van", van), "Scooter": ("Scooter", scooter)}


def build(name: str, kind: str, make, mats: list) -> bpy.types.Object:
    bm = bmesh.new()
    make(bm)
    for f in bm.faces:
        f.smooth = False
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    lo = Vector([min(v.co[i] for v in me.vertices) for i in range(3)])
    hi = Vector([max(v.co[i] for v in me.vertices) for i in range(3)])
    size = hi - lo
    want = SIZE[kind]
    centre = (lo + hi) / 2
    if any(abs(size[i] - want[i]) > 0.01 for i in range(3)) or abs(centre.x) > 0.01 or abs(centre.y) > 0.01 or abs(lo.z) > 0.005:
        raise SystemExit(f"{name}: bounds {tuple(round(c, 3) for c in lo)}..{tuple(round(c, 3) for c in hi)}, want size {want} centred on the ground")
    return ob


def main() -> None:
    out = Path(sys.argv[sys.argv.index("--") + 1])
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = []
    for n in MATERIALS:
        m = bpy.data.materials.new(n)
        m.use_nodes = True
        m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = COLOURS[n]
        mats.append(m)
    objects = [build(name, kind, make, mats) for name, (kind, make) in MODELS.items()]
    for o in bpy.context.scene.objects:
        o.select_set(o in objects)
    bpy.ops.export_scene.gltf(
        filepath=str(out),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_normals=True,
        export_texcoords=False,
        export_materials="EXPORT",
    )
    for o in objects:
        tris = sum(len(p.vertices) - 2 for p in o.data.polygons)
        print(f"{o.name}: {tris} triangles", flush=True)
    print(f"wrote {out}: {len(objects)} vehicles", flush=True)


if __name__ == "__main__":
    main()
