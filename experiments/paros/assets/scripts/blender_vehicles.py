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
  plastic, wheel hubs), Light (head lamps), TailLight. Flat shaded, no textures, no UVs.

The car bodies are lofts: cross-sections at stations along the length, each the same ring of
eight points (sill, shoulder, roof edge on each side), joined by quads. Which band of which segment
is glass (windscreen, side windows, rear window) or body (pillars, bonnet) is decided per segment,
so the whole body costs a few hundred triangles and still reads as a car from any side.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

MATERIALS = ["Body", "Glass", "Tyre", "Trim", "Light", "TailLight"]
SLOT = {name: i for i, name in enumerate(MATERIALS)}
# Base colours, so the .glb looks right in any viewer; the client sets its own materials by name.
COLOURS = {
    "Body": (0.9, 0.9, 0.9, 1),
    "Glass": (0.05, 0.07, 0.09, 1),
    "Tyre": (0.03, 0.03, 0.03, 1),
    "Trim": (0.06, 0.06, 0.065, 1),
    "Light": (0.9, 0.9, 0.85, 1),
    "TailLight": (0.6, 0.03, 0.03, 1),
}

# Length (x), width (y), height (z) in metres, per core VehicleKind. Keep in sync with
# VehicleKind::size in crates/core/src/world.rs and VEHICLE_SIZE in osm_to_world.py.
SIZE = {"Car": (4.2, 1.78, 1.5), "Van": (4.5, 1.86, 1.9), "Scooter": (1.85, 0.7, 1.15)}


class Station:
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


def box(bm, centre, size, material: str, rotation=Matrix.Identity(3)) -> None:
    """An axis-aligned (then rotated) box: lamps, bumpers, mirrors, seats."""
    matrix = Matrix.Translation(Vector(centre)) @ rotation.to_4x4() @ Matrix.Diagonal((*size, 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=matrix)
    for f in {f for v in geom["verts"] for f in v.link_faces}:
        f.material_index = SLOT[material]


def wheel(bm, x: float, y: float, radius: float, width: float, sides: int = 14, hub: float = 0.55) -> None:
    """A tyre (a cylinder across y) with a hub disc on its outer face."""
    outward = 1 if y > 0 else -1
    rot = Matrix.Rotation(math.pi / 2, 4, "X")
    tyre = bmesh.ops.create_cone(
        bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=width,
        matrix=Matrix.Translation((x, y, radius)) @ rot,
    )
    for f in {f for v in tyre["verts"] for f in v.link_faces}:
        f.material_index = SLOT["Tyre"]
    cap = bmesh.ops.create_cone(
        bm, cap_ends=True, segments=sides, radius1=radius * hub, radius2=radius * hub, depth=0.02,
        matrix=Matrix.Translation((x, y + outward * (width / 2 + 0.005), radius)) @ rot,
    )
    for f in {f for v in cap["verts"] for f in v.link_faces}:
        f.material_index = SLOT["Trim"]


def car_details(bm, length: float, half: float, front_z: float, rear_z: float, wheelbase: float, radius: float, mirror_z: float) -> None:
    """Wheels, lamps, bumpers, grille and mirrors shared by the car bodies."""
    nose, tail = length / 2, -length / 2
    for x in (wheelbase / 2, -wheelbase / 2):
        for side in (1, -1):
            wheel(bm, x, side * (half - 0.08), radius, 0.2)
    for side in (1, -1):
        box(bm, (nose - 0.07, side * (half - 0.25), front_z), (0.14, 0.34, 0.1), "Light")
        box(bm, (tail + 0.06, side * (half - 0.16), rear_z), (0.12, 0.2, 0.16), "TailLight")
        # Door mirrors stick out to the full width.
        box(bm, (0.92, side * (0.89 - 0.06), mirror_z), (0.12, 0.12, 0.1), "Trim")
    box(bm, (nose - 0.08, 0, 0.36), (0.16, half * 2 - 0.08, 0.16), "Trim")  # front bumper
    box(bm, (nose - 0.05, 0, front_z), (0.1, half * 0.7, 0.09), "Trim")  # grille
    box(bm, (tail + 0.08, 0, 0.38), (0.16, half * 2 - 0.08, 0.16), "Trim")  # rear bumper


def hatchback(bm) -> None:
    """A small five-door hatchback, the commonest car on the island (4.2 m)."""
    h = 0.85  # half body width; mirrors reach 0.89
    stations = [
        Station(2.07, h - 0.12, h - 0.18, 0.28, 0.60, 0.64),
        Station(1.92, h - 0.02, h - 0.08, 0.24, 0.80, 0.84),
        Station(1.15, h, h - 0.06, 0.24, 0.93, 0.97),  # base of the windscreen
        Station(0.45, h, h - 0.24, 0.24, 0.98, 1.47),  # top of the windscreen
        Station(-0.25, h, h - 0.22, 0.24, 0.99, 1.50),  # B pillar
        Station(-0.37, h, h - 0.22, 0.24, 0.99, 1.50),
        Station(-1.25, h, h - 0.24, 0.24, 1.00, 1.47),  # C pillar starts
        Station(-1.80, h, h - 0.28, 0.24, 1.00, 1.42),  # top of the hatch
        Station(-2.06, h - 0.02, h - 0.12, 0.26, 0.95, 1.00),  # bottom of the rear window
        Station(-2.07, h - 0.06, h - 0.12, 0.30, 0.62, 0.92),
    ]
    glass = {
        2: (ROOF, WINDOW_R, WINDOW_L),  # windscreen and the small front quarter windows
        3: (WINDOW_R, WINDOW_L),
        5: (WINDOW_R, WINDOW_L),
        7: (ROOF,),  # hatch window
    }
    loft(bm, stations, glass)
    car_details(bm, 4.2, h, 0.58, 0.86, 2.55, 0.3, 1.02)


def saloon(bm) -> None:
    """A compact saloon with a short boot (4.2 m, like the island's older Corollas and Golfs-with-a-boot)."""
    h = 0.85
    stations = [
        Station(2.07, h - 0.12, h - 0.2, 0.28, 0.58, 0.62),
        Station(1.90, h - 0.02, h - 0.08, 0.24, 0.76, 0.80),
        Station(1.05, h, h - 0.06, 0.24, 0.88, 0.92),
        Station(0.30, h, h - 0.26, 0.24, 0.92, 1.48),
        Station(-0.35, h, h - 0.24, 0.24, 0.93, 1.50),
        Station(-0.47, h, h - 0.24, 0.24, 0.93, 1.50),
        Station(-1.05, h, h - 0.26, 0.24, 0.94, 1.46),
        Station(-1.55, h, h - 0.1, 0.24, 0.94, 0.98),  # rear window meets the boot lid
        Station(-2.02, h - 0.02, h - 0.1, 0.26, 0.92, 0.96),
        Station(-2.07, h - 0.08, h - 0.14, 0.30, 0.62, 0.88),
    ]
    glass = {2: (ROOF, WINDOW_R, WINDOW_L), 3: (WINDOW_R, WINDOW_L), 5: (WINDOW_R, WINDOW_L), 6: (ROOF, WINDOW_R, WINDOW_L)}
    loft(bm, stations, glass)
    car_details(bm, 4.2, h, 0.56, 0.80, 2.6, 0.3, 0.98)


def van(bm) -> None:
    """A small panel van (Berlingo/Caddy class, 4.5 m): short bonnet, tall load box, glass only in
    the cab."""
    h = 0.90  # mirrors reach 0.93
    stations = [
        Station(2.22, h - 0.12, h - 0.18, 0.30, 0.66, 0.70),
        Station(2.05, h - 0.02, h - 0.08, 0.26, 0.90, 0.94),
        Station(1.40, h, h - 0.06, 0.26, 1.04, 1.08),  # base of the windscreen
        Station(0.75, h, h - 0.1, 0.26, 1.08, 1.86),
        Station(0.15, h, h - 0.08, 0.26, 1.08, 1.90),  # end of the cab doors
        Station(-2.15, h, h - 0.08, 0.26, 1.08, 1.90),
        Station(-2.22, h - 0.04, h - 0.12, 0.30, 1.08, 1.84),
    ]
    glass = {2: (ROOF, WINDOW_R, WINDOW_L), 3: (WINDOW_R, WINDOW_L)}
    loft(bm, stations, glass)
    for x in (1.42, -1.42):
        for side in (1, -1):
            wheel(bm, x, side * (h - 0.1), 0.32, 0.21)
    for side in (1, -1):
        box(bm, (2.18, side * (h - 0.25), 0.64), (0.14, 0.34, 0.12), "Light")
        box(bm, (-2.19, side * (h - 0.1), 1.0), (0.12, 0.14, 0.34), "TailLight")
        box(bm, (1.28, side * (0.93 - 0.06), 1.16), (0.12, 0.12, 0.14), "Trim")
    box(bm, (2.17, 0, 0.38), (0.16, h * 2 - 0.08, 0.2), "Trim")
    box(bm, (2.19, 0, 0.62), (0.1, h * 0.7, 0.1), "Trim")
    box(bm, (-2.17, 0, 0.42), (0.16, h * 2 - 0.08, 0.2), "Trim")
    # Rear doors: two windows and the seam between them.
    for side in (1, -1):
        box(bm, (-2.225, side * 0.42, 1.45), (0.012, 0.62, 0.42), "Glass")
    box(bm, (-2.225, 0, 1.0), (0.012, 0.03, 1.5), "Trim")
    # A dark strip along the sides, where the sliding door runs.
    for side in (1, -1):
        box(bm, (-0.2, side * (h + 0.005), 0.55), (3.4, 0.02, 0.12), "Trim")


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
