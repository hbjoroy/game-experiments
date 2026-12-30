"""Builds the focus area round the home as plain geometry, and everything the game reads about it.

  python3 assets/scripts/build_town.py [--atlas 4096]

Reads assets/source/world.json and neighbourhood.json. Writes
  assets/cache/town/*.mesh     meshes per chunk and material, for blender_light.py and godot/dev/build_town.gd (ignored by git)
  godot/data/town.json         the rules' map: world.json plus what was added here to bump into
  godot/data/placements.json   where every model from another file stands
  godot/textures/ground_*.png, signs.png
Needs numpy, shapely and Pillow; no Blender.
"""

import argparse
import json
import math
import shutil
from pathlib import Path

from shapely import STRtree
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from town import ground, home, houses, street
from town.houses import WALLS, Town, tone
from town.mesh import Chart, Dice, Frame, Mesh, arrays, pack, save, standing
from town.parts import paint

ROOT = Path(__file__).resolve().parents[2]
SOURCE, CACHE, GODOT = ROOT / "assets/source", ROOT / "assets/cache/town", ROOT / "godot"
HOME_ID = 1474966089
CENTRE = (395.0, 166.0)
CHUNK, FAR_TILE = 48.0, 128.0
FULL, PLAIN = 140.0, 215.0  # metres from the home: all details, then openings without small things
HEDGE = (2.0, 1.8)  # the model: how long one piece is, how tall
STROLL = (384.0, 180.0, 118.0)  # how far the rules let you wander: inside what has all its details
MODELS = {"Olive": ["olive_a", "olive_b"], "Broadleaf": ["broadleaf_a", "broadleaf_b"], "Palm": ["palm_a", "palm_b"], "Pine": ["pine_a"], "Tamarisk": ["tamarisk_a", "tamarisk_b"], "Araucaria": ["araucaria"], "Cypress": ["pine_a"]}
CARS = ["hatch_a", "hatch_b", "hatch_a", "saloon", "suv", "hatch_b", "pickup"]
BOATS = {"Varka": ["varka_a", "varka_b"], "Caique": ["caique"], "Rib": ["rib"], "Yacht": ["yacht"], "Cruiser": ["cruiser"]}
# Linear car colours, as common on a Greek island: mostly white and silver.
PAINTS = [(0.78, 0.78, 0.76)] * 6 + [(0.42, 0.43, 0.44)] * 4 + [(0.10, 0.105, 0.11)] * 3 + [(0.015, 0.015, 0.017)] * 2 + [(0.28, 0.02, 0.018)] * 2 + [(0.02, 0.06, 0.20)] * 2 + [(0.05, 0.14, 0.26), (0.36, 0.30, 0.20), (0.10, 0.15, 0.08)]


def centre_of(b):
    return tuple(Polygon(b["footprint"]).centroid.coords[0])


class Chunks:
    """Meshes by place: a `body` seen from anywhere, a `detail` drawn near by, and a `mid` that takes
    over from the detail further away."""

    def __init__(self, charts):
        self.charts, self.meshes = charts, {}

    def get(self, x, y, kind):
        key = (math.floor((x - CENTRE[0]) / CHUNK + 0.5), math.floor((y - CENTRE[1]) / CHUNK + 0.5), kind)
        if key not in self.meshes:
            self.meshes[key] = Mesh(self.charts)
        return self.meshes[key]


def far_house(m: Mesh, town: Town, b: dict, chart):
    """A house seen from far away: walls, roof and flat dark windows with shutters."""
    plan = houses.design(town, b)
    style, ring, dice = plan["style"], plan["ring"], plan["dice"]
    top, low = b["top"], plan["ground"] - 0.5
    lie = Frame((0, 0, 0))
    base = WALLS["white"] if b["kind"] == "Church" else style.wall
    col = lambda z: tone(base, z, plan["ground"], top, style.wear)
    for a, c in zip(ring, ring[1:] + ring[:1]):
        n = math.dist(a, c)
        if n < 0.2:
            continue
        u = ((c[0] - a[0]) / n, (c[1] - a[1]) / n, 0)
        f = Frame((*a, 0), u, (u[1], -u[0], 0))
        cover = town.cover(*f.p(n / 2, 0.3, 0)[:2], b["id"])
        if cover > top:
            continue
        m.face("TownFar", f, [(0, 0, low), (n, 0, low), (n, 0, top), (0, 0, top)], (0, 1, 0), chart, [col(low), col(low), col(top), col(top)])
        if b["kind"] != "House" or n < 2.2:
            continue
        cols = max(1, int((n - 1) / 3.0))
        for z0, z1 in plan["floors"]:
            if z0 + 1 < cover:
                continue
            for k in range(cols):
                if dice.chance(0.25):
                    continue
                s = 0.5 + (n - 1) * (k + 0.5) / cols
                door = dice.chance(0.4)
                lo, hi, h = z0 + (0.1 if door else 0.95), z0 + 2.15, 0.45
                m.face("TownPaint", f, [(s - h, 0.02, lo), (s + h, 0.02, lo), (s + h, 0.02, hi), (s - h, 0.02, hi)], (0, 1, 0), chart, (0.03, 0.035, 0.04, 0.15) if dice.chance(0.5) else style.paint())
    houses.flat(m, "TownFar", Polygon(ring).buffer(0), top, chart, tone(base, top, plan["ground"], top, style.wear))


def place(groups, model, x, y, z, turn=0.0, size=(1, 1, 1), tint=(1, 1, 1), seed=0.0):
    size = (size,) * 3 if isinstance(size, (int, float)) else size
    groups.setdefault(model, []).append([round(v, 3) for v in (x, y, z, turn, *size, *tint, seed)])


def main():
    args = argparse.ArgumentParser()
    args.add_argument("--atlas", type=int, default=4096)
    size = args.parse_args().atlas
    world = json.loads((SOURCE / "world.json").read_text())
    folk = json.loads((SOURCE / "neighbourhood.json").read_text())
    land = ground.Land(world)
    town = Town(world, land.height, CENTRE)
    charts, groups = [], {}
    sky = Chart((0, 0, 0), (1, 0, 0), (0, 1, 0), 0.3, 0.3, 4)  # for what stands out of reach of the light atlas
    chunks = Chunks(charts)
    far = {}
    far_of = lambda p: math.dist(p, CENTRE)
    window = box(*ground.WINDOW)
    spot = [s["pos"] for s in folk["people"]] + [folk["kiosk"]["pos"]]

    # --- houses ---
    fronts = []
    footprints = []
    for b, shape in zip(town.buildings, town.shapes):
        c = centre_of(b)
        d = min(math.dist(p, CENTRE) for p in b["footprint"])
        if b["id"] == HOME_ID:
            home.draw_home(chunks.get(*c, "body"), chunks.get(*c, "detail"), chunks.get(*c, "mid"), town, b, 15.0)
        elif d < PLAIN and b["kind"] == "House":
            extra = houses.rooftop(town, b, houses.design(town, b)) if d < FULL else None
            if extra:
                b.setdefault("parts", []).append({"kind": "Rooftop", "top": round(extra["top"], 2), "footprint": [[round(v, 2) for v in p] for p in extra["footprint"]]})
            density = 14.0 if d < 45 else 10.5 if d < 80 else 7.5 if d < FULL else 3.0
            _, f = houses.draw_house(chunks.get(*c, "body"), chunks.get(*c, "detail") if d < FULL else None, chunks.get(*c, "mid"), town, b, density, extra)
            fronts += [(b, w, o) for w, o in f]
        else:
            key = (math.floor(c[0] / FAR_TILE), math.floor(c[1] / FAR_TILE))
            far_house(far.setdefault(key, Mesh(charts)), town, b, sky)
        if shape.intersects(window):
            footprints.append(shape.buffer(-0.05))
    # The home's street door leads into a passage; the ground goes in under it.
    built = unary_union(footprints)
    built = built.difference(Polygon([(391.5, 170.7), (392.4, 169.75), (394.2, 171.5), (393.3, 172.4)]))

    # --- ground ---
    meshes, zones, shapes = ground.build(world, land, built, charts, 4.0 * size / 4096 + 0.5)
    (GODOT / "textures").mkdir(parents=True, exist_ok=True)
    ground.paint_maps(world, zones, built, GODOT / "textures")
    beyond = Mesh(charts)
    ground.surroundings(beyond, land, sky)
    ground.hills(beyond, land, sky, SOURCE / "dem")
    meshes["beyond"] = beyond
    rocks = Mesh(charts)
    print(ground.boulders(rocks, sky), "boulders")
    meshes["rocks"] = rocks
    chart_ground = shapes["chart"]
    chart_of = lambda x, y: chart_ground if window.contains(Point(x, y)) else sky

    # --- what is in the way ---
    blocks = [s for s in town.shapes] + [Polygon([(v["pos"][0] + 2.2 * math.cos(v["heading"]) * i - 0.95 * math.sin(v["heading"]) * j, v["pos"][1] + 2.2 * math.sin(v["heading"]) * i + 0.95 * math.cos(v["heading"]) * j) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]) for v in world["vehicles"]]
    blocks += [LineString(b["points"]).buffer(0.15) for b in world["barriers"]] + [Point(p).buffer(1.0) for p in spot] + [Point(t["pos"]).buffer(0.35) for t in world["trees"]]
    blocks.append(Point(392.3, 170.8).buffer(2.4))
    tree = STRtree(blocks)
    added = []
    avoid = lambda p, r: any(blocks[i].distance(Point(p)) < r for i in tree.query(Point(p).buffer(r + 0.1))) or any(q.distance(Point(p)) < r for q in added)
    dice = Dice(3.3)

    # --- garden walls and hedges ---
    for b in world["barriers"]:
        x, y = b["points"][0]
        if far_of((x, y)) > PLAIN:
            continue
        if b["kind"] == "Wall":
            street.garden_wall(chunks.get(x, y, "body"), town, b["points"], b["height"], 7.0 if far_of((x, y)) < 90 else 3.5, dice)
        elif b["kind"] == "Hedge":
            for a, c in zip(b["points"], b["points"][1:]):
                n = math.dist(a, c)
                k = max(1, round(n / HEDGE[0]))
                for q in range(k):
                    t = (q + 0.5) / k
                    p = (a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t)
                    place(groups, "vegetation/hedge", *p, land.height(*p), math.atan2(c[1] - a[1], c[0] - a[0]) + (math.pi if dice.chance(0.5) else 0), (n / k / HEDGE[0], dice(0.8, 1.0), b["height"] / HEDGE[1] * dice(0.93, 1.05)), seed=dice())
        elif b["kind"] == "Kerb":
            for a, c in zip(b["points"], b["points"][1:]):
                n = math.dist(a, c)
                u = ((c[0] - a[0]) / n, (c[1] - a[1]) / n, 0)
                m = chunks.get(x, y, "body")
                for q in range(max(1, round(n / 2))):
                    s = q * n / max(1, round(n / 2))
                    p = (a[0] + u[0] * s, a[1] + u[1] * s)
                    m.box("TownKerb", Frame((*p, land.height(*p)), u, (u[1], -u[0], 0)), (0, -0.09, -0.3), (n / max(1, round(n / 2)) - 0.01, 0.09, b["height"]), chart_of(*p))

    # --- poles, lamps, bollards, bins ---
    runs = street.poles_along(town, world, avoid, 165.0, CENTRE)
    for run in runs:
        for x, y, _ in run:
            added.append(Point(x, y).buffer(0.2))
            world["trees"].append({"kind": "Pine", "pos": [round(x, 2), round(y, 2)], "size": 1.0, "trunk": 0.14, "turn": 0.0})
    near = [i for i, s in enumerate(town.shapes) if s.distance(Point(CENTRE)) < 180]
    for run in runs:
        x, y, _ = run[0]
        street.string_up(chunks.get(x, y, "body"), chunks.get(x, y, "detail"), town, [run], chart_of, Dice(x), [town.shapes[i] for i in near], [town.buildings[i] for i in near])
    dry = shapes["shore"].buffer(-0.2)
    for q in zones["quays"][:1]:
        inner = q.offset_curve(1.0)
        s = 4.0
        while s < inner.length:
            p = inner.interpolate(s)
            if dry.contains(p) and not avoid((p.x, p.y), 0.4):
                street.bollard(chunks.get(p.x, p.y, "detail"), standing(p.x, p.y, land.height(p.x, p.y)), chart_of(p.x, p.y))
            s += 9.0
        inner = q.offset_curve(3.2)
        s = 12.0
        while s < inner.length:
            p, r = inner.interpolate(s), inner.interpolate(s + 1)
            if dry.contains(p) and not avoid((p.x, p.y), 0.6):
                street.quay_lamp(chunks.get(p.x, p.y, "body"), standing(p.x, p.y, land.height(p.x, p.y), math.atan2(r.y - p.y, r.x - p.x) + math.pi / 2), chart_of(p.x, p.y))
                added.append(p.buffer(0.15))
                world["trees"].append({"kind": "Pine", "pos": [round(p.x, 2), round(p.y, 2)], "size": 1.0, "trunk": 0.1, "turn": 0.0})
            s += 21.0
    for x, y, long in ground.PLANTERS:
        if avoid((x, y), 1.0):
            continue
        line = min(zones["quays"], key=lambda q: q.distance(Point(x, y)))
        s = line.project(Point(x, y))
        a, c = line.interpolate(s), line.interpolate(s + 1)
        turn = math.atan2(c.y - a.y, c.x - a.x)
        street.planter(chunks.get(x, y, "body"), town, x, y, long, turn, 8.0)
        added.append(Polygon([(x + math.cos(turn) * i * long / 2 - math.sin(turn) * j * 0.85, y + math.sin(turn) * i * long / 2 + math.cos(turn) * j * 0.85) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]))
        world["barriers"].append({"id": f"godot/planter-{x}", "kind": "Hedge", "height": 1.2, "points": [[round(x - math.cos(turn) * long / 2, 2), round(y - math.sin(turn) * long / 2, 2)], [round(x + math.cos(turn) * long / 2, 2), round(y + math.sin(turn) * long / 2, 2)]]})
        for k in range(4):
            t = (k + 0.5) / 4 - 0.5
            place(groups, "vegetation/hedge", x + math.cos(turn) * long * t, y + math.sin(turn) * long * t, land.height(x, y) + 0.38, turn, (long / 4 / HEDGE[0], 1.2, 0.8 / HEDGE[1]), seed=dice())
    # Bins stand in twos at street corners.
    corners = [Point(384.6, 180.0), Point(402.5, 158.0), Point(437.5, 130.5), Point(434.5, 226.0), Point(368.0, 118.5), Point(471.0, 209.0), Point(332.0, 150.5), Point(306.0, 176.0)]
    for k, c in enumerate(corners):
        for r in (0, 1.2, 2.2, 3.2, 4.4):
            p = next(((c.x + r * math.cos(a), c.y + r * math.sin(a)) for a in (q * 0.7 for q in range(9)) if not avoid((c.x + r * math.cos(a), c.y + r * math.sin(a)), 0.95)), None)
            if p:
                break
        if not p:
            continue
        lane = min(town.paths, key=lambda q: q[1].distance(Point(p)))[1]
        o = lane.interpolate(lane.project(Point(p)))
        turn = math.atan2(o.y - p[1], o.x - p[0])
        for j, col in enumerate([paint("green", 0.55, 1.6), paint("sky", 0.5, 0.7)][: 2 if k % 3 else 1]):
            q = (p[0] - math.sin(turn) * 1.45 * j, p[1] + math.cos(turn) * 1.45 * j)
            if j and avoid(q, 0.6):
                continue
            street.wheelie_bin(chunks.get(*q, "detail"), standing(*q, land.height(*q), turn + dice(-0.08, 0.08)), chart_of(*q), col)
            added.append(Point(q).buffer(0.6))
            world["trees"].append({"kind": "Pine", "pos": [round(q[0], 2), round(q[1], 2)], "size": 1.0, "trunk": 0.5, "turn": 0.0})

    # --- tavernas, signs, the kiosk ---
    names = {s["name"]: s for s in world["shopfronts"] if far_of(s["pos"]) < PLAIN}
    boards = [(n, *(((22, 52, 98), (244, 240, 228), "serif") if k % 3 == 0 else ((238, 234, 222), (26, 62, 110), "plain") if k % 3 == 1 else ((40, 38, 36), (232, 206, 150), "serif"))) for k, n in enumerate(names)]
    boards += [("ΝΕΡΟ · WATER", (240, 245, 250), (18, 88, 168), "plain"), ("ΜΙΝΙ ΜΑΡΚΕΤ", (28, 92, 60), (248, 246, 238), "plain"), ("ΕΝΟΙΚΙΑΖΟΝΤΑΙ ΔΩΜΑΤΙΑ", (244, 242, 236), (30, 74, 140), "plain"), ("ROOMS TO LET", (244, 242, 236), (30, 74, 140), "plain"), ("LITTLE GREEN ROCKET", (30, 78, 42), (240, 238, 220), "plain"), ("ΨΑΡΟΤΑΒΕΡΝΑ", (24, 60, 112), (246, 244, 236), "serif")]
    cells = street.paint_signs(boards, GODOT / "textures/signs.png")
    dining_at = []
    for name, s in names.items():
        b, w = next(((b, w) for b, w, _ in fronts for u in [w] if abs((s["pos"][0] - w.a[0]) * w.n[0] + (s["pos"][1] - w.a[1]) * w.n[1]) < 0.6 and 0 < (s["pos"][0] - w.a[0]) * w.u[0] + (s["pos"][1] - w.a[1]) * w.u[1] < w.length), (None, None))
        if not w:
            continue
        x, y = s["pos"]
        q = (x - w.a[0]) * w.u[0] + (y - w.a[1]) * w.u[1]
        g = w.ground_at(q)
        m = chunks.get(x, y, "detail")
        half = min(s["width"] * 0.42, 2.2)
        z = min(g + 3.0, w.top - 0.9)
        street.sign(m, w.f, q - half, q + half, z, z + half * 2 * 160 / 1024, 0.09, w.chart, cells[name])
        tint = tuple(((int(s["colour"][i : i + 2], 16) / 255) ** 2.2) for i in (1, 3, 5))
        if s["terrace"] > 0:
            deep = min(s["terrace"], 5.2)
            corners = [w.at(q - s["width"] / 2, 0.4), w.at(q + s["width"] / 2, 0.4), w.at(q + s["width"] / 2, deep), w.at(q - s["width"] / 2, deep)]
            street.parts.awning(m, w.f, q - s["width"] / 2 + 0.1, q + s["width"] / 2 - 0.1, z - 0.12, 2.3, w.chart, (*((0.70, 0.68, 0.62) if s["awning"] != "Stripes" else (0.72, 0.70, 0.66)), 1), (*tint, 1) if s["awning"] == "Stripes" else None)
            dining_at.append((corners, tint, dice.pick([None, (0.68, 0.66, 0.60), (0.05, 0.16, 0.34)])))
    for t in world["terraces"]:
        street.canopy(chunks.get(*t["polygon"][0], "body"), chunks.get(*t["polygon"][0], "detail"), t["polygon"], land.height(*Polygon(t["polygon"]).centroid.coords[0]), t["height"], t["style"], 8.0)
        dining_at.append((t["polygon"], (0.62, 0.36, 0.03) if t["style"] == "Vine" else (0.05, 0.16, 0.08), None))
    chairs = [paint("ochre", 0.45, 1.3), paint("sky", 0.45, 0.8), paint("white", 0.45), paint("green", 0.45, 1.5), paint("blue", 0.45, 1.2)]
    for k, (ring, tint, cloth) in enumerate(dining_at):
        m = chunks.get(*Polygon(ring).centroid.coords[0], "detail")
        street.dining(m, town, ring, avoid, Dice(k + 1.7), chart_of, chairs[k % len(chairs)], chairs[k % len(chairs)] if k % 2 else paint("white", 0.4), cloth)
    kx, ky = folk["kiosk"]["pos"]
    street.water_machine(chunks.get(kx, ky, "body"), standing(kx, ky, land.height(kx, ky), folk["kiosk"]["facing"]), 8.0, cells["ΝΕΡΟ · WATER"])

    # --- the home's terrace furniture and pots ---
    h = next(b for b in world["buildings"] if b["id"] == HOME_ID)
    m, roof_chart = chunks.get(*centre_of(h), "detail"), None
    roof_chart = next(c for c in charts if c.density > 16 and c.v == (0, 1, 0) and abs(c.o[0] - 388.03) < 0.1)
    for i in h["detail"]["items"]:
        f = standing(*i["pos"], i["z"], i["turn"])
        if i["kind"] == "Table":
            street.table(m, f, roof_chart, paint("white", 0.4), None, 1.0)
        elif i["kind"] == "Chair":
            street.chair(m, f, roof_chart, paint("blue", 0.45, 1.3))
        elif i["kind"] == "Parasol":
            street.parasol(m, f, roof_chart, (0.70, 0.66, 0.56))
        elif i["kind"] == "Lounger":
            street.lounger(m, f, roof_chart)
        elif i["kind"] == "Pot":
            place(groups, f"vegetation/pot_{'abc'[int(dice() * 3)]}", *i["pos"], i["z"], i["turn"], i["size"] * 0.95, seed=dice())

    # --- green things, cars, boats ---
    for t in world["trees"]:
        if t["trunk"] in (0.14, 0.1, 0.5) and t["kind"] == "Pine":
            continue  # a pole, a lamp or a bin: only for the rules
        x, y = t["pos"]
        model = dice.pick(MODELS.get(t["kind"], ["broadleaf_a"]))
        place(groups, f"vegetation/{model}", x, y, land.height(x, y), t["turn"], t["size"], seed=dice())
    for t in world["landmarks"]:
        if any(q["kind"] == t["kind"] and math.dist(q["pos"], t["pos"]) < 3 for q in world["trees"]):
            continue
        place(groups, "vegetation/araucaria", *t["pos"], land.height(*t["pos"]), t["turn"], t["size"])
    for v in world["vehicles"]:
        model = {"Van": ["van"], "Scooter": ["scooter"], "Quad": ["quad"]}.get(v["kind"], CARS)
        x, y = v["pos"]
        place(groups, f"vehicles/{dice.pick(model)}", x, y, land.height(x, y), v["heading"], 1.0, dice.pick(PAINTS), dice())
    hulls = {"varka_a": 5.5, "varka_b": 5.5, "caique": 9.0, "rib": 6.0, "yacht": 13.0, "cruiser": 11.0}
    drafts = {"varka_a": 0.4, "varka_b": 0.4, "caique": 1.0, "rib": 0.35, "yacht": 2.0, "cruiser": 0.9}  # as in the core: the models' origin is the waterline
    for v in world["boats"]:
        model = dice.pick(BOATS.get(v["kind"], ["varka_a"]))
        size_ = v["length"] / hulls[model]
        z = land.height(*v["pos"]) + 0.45 + drafts[model] * size_ if v["berth"] == "Ashore" else 0.0
        place(groups, f"boats/{model}", *v["pos"], z, v["heading"], size_, dice.pick([(0.75, 0.75, 0.73)] * 4 + [(0.03, 0.12, 0.32), (0.04, 0.22, 0.30), (0.35, 0.04, 0.03)]), dice())
    greens(world, town, land, fronts, groups, avoid, zones, shapes)

    # --- write ---
    scale = pack(charts, size, size / 4096)
    print(f"light atlas {size}: {len(charts)} charts at scale {scale:.3f}")
    shutil.rmtree(CACHE, ignore_errors=True)
    CACHE.mkdir(parents=True)
    everything = {f"ground_{k}": m for k, m in meshes.items()} | {f"near_{i}_{j}_{k}": m for (i, j, k), m in chunks.meshes.items()} | {f"far_{i}_{j}": m for (i, j), m in far.items()}
    for name, m in everything.items():
        save(CACHE / f"{name}.mesh", {mat: arrays(mat, b, charts, size) for mat, b in m.parts.items() if len(b.i)})
    total = {k: sum(m.triangles() for n, m in everything.items() if n.startswith(k)) for k in ("ground", "near", "far")}
    print("triangles", total, "placed", {k: len(v) for k, v in groups.items()})
    data = GODOT / "data"
    x0, y0, x1, y1 = ground.WINDOW
    r = chart_ground.rect
    # World (x east, y north) to light-atlas uv for things that only stand on the ground: u = a x + b, v = c y + d (v down).
    light = [r[2] / size, (r[0] - x0 * r[2]) / size, r[2] / size, (r[1] - y0 * r[2]) / size]
    (data / "placements.json").write_text(json.dumps({"window": [x0, y0, x1, y1], "light": light, "atlas": size, "groups": groups}, separators=(",", ":")))
    world["stroll"] = {"centre": list(STROLL[:2]), "radius": STROLL[2]}
    (data / "town.json").write_text(json.dumps(world, ensure_ascii=False, separators=(",", ":")))
    for name in ("neighbourhood", "home"):
        shutil.copy(SOURCE / f"{name}.json", data / f"{name}.json")


def greens(world, town, land, fronts, groups, avoid, zones, shapes):
    """What grows without being on the map: weeds along walls, bougainvillea, pots by the doors, dry grass."""
    dice = Dice(6.6)
    blooms = 0
    for b, w, openings in fronts:
        mid = w.at(w.length / 2, 0)
        d = math.dist(mid, CENTRE)
        if d > 120:
            continue
        doors = [o for o in openings if o["kind"] == "door"]
        for o in doors:
            for s in (o["s"][0] - 0.42, o["s"][1] + 0.75):
                p = w.at(s, 0.3)
                if 0.3 < s < w.length - 0.3 and dice.chance(0.6) and not avoid(p, 0.0):
                    place(groups, f"vegetation/pot_{dice.pick('abc')}", *p, land.height(*p), dice(0, 6.28), dice(0.7, 1.1), seed=dice())
        for o in openings:
            if o["kind"] == "balcony" and dice.chance(0.35):
                p = w.at(o["s"][0] - 0.2, 0.62)
                place(groups, f"vegetation/pot_{dice.pick('abc')}", *p, o["z"][0] + 0.02, dice(0, 6.28), dice(0.45, 0.7), seed=dice())
        if blooms < 16 and w.length > 4 and dice.chance(0.16):
            s = 0.6 if dice.chance(0.5) else w.length - 0.6
            p = w.at(s, 0.08)
            if w.free(s - 0.5, s + 0.5, w.ground_at(s)) and not any(o["s"][0] - 0.5 < s < o["s"][1] + 0.5 and o["kind"] in ("door", "shop") for o in openings) and not avoid(w.at(s, 0.6), 0.3):
                place(groups, "vegetation/bougainvillea_wall", *p, w.ground_at(s), math.atan2(w.n[1], w.n[0]), dice(0.85, 1.15), seed=dice())
                blooms += 1
        s = dice(0, 2)
        while s < w.length:
            p = w.at(s, dice(0.04, 0.14))
            if dice.chance(0.5) and not any(o["s"][0] < s < o["s"][1] and o["kind"] in ("door", "shop") for o in openings) and town.cover(*p, None) == -math.inf:
                place(groups, "vegetation/weeds", *p, land.height(*p), dice(0, 6.28), dice(0.35, 0.95), seed=dice())
            s += dice(0.8, 3.2)
    loose = [(n, s) for n, s in zones["layers"] if n in ("dirt", "grass", "gravel")]
    streets = unary_union([s for n, s in zones["layers"] if n not in ("dirt", "grass", "gravel")])
    built = unary_union([s for s in town.shapes if s.distance(Point(CENTRE)) < 170])
    for name, shape in loose:
        open_ = shape.difference(streets).difference(built.buffer(0.25)).intersection(Point(CENTRE).buffer(150)).intersection(shapes["shore"].buffer(-0.5))
        if open_.is_empty:
            continue
        x0, y0, x1, y1 = open_.bounds
        from shapely.prepared import prep
        ready = prep(open_)
        density = {"grass": 0.8, "dirt": 0.32, "gravel": 0.05}[name]
        for _ in range(int((x1 - x0) * (y1 - y0) * density)):
            x, y = dice(x0, x1), dice(y0, y1)
            clump = math.sin(x * 0.31 + 1.7 * math.sin(y * 0.23)) * math.sin(y * 0.37 + 1.3 * math.sin(x * 0.19))
            if clump < dice(-0.8, 0.5) or not ready.contains(Point(x, y)) or avoid((x, y), 0.15):
                continue
            place(groups, f"vegetation/{dice.pick(['grass_tuft_a', 'grass_tuft_a', 'grass_tuft_b', 'grass_tuft_b', 'weeds'])}", x, y, land.height(x, y), dice(0, 6.28), dice(0.6, 1.3), seed=dice())
            if dice.chance(0.012) and not avoid((x, y), 1.4):
                place(groups, f"vegetation/{dice.pick(['shrub_a', 'shrub_b', 'oleander', 'bougainvillea_bush'])}", x, y, land.height(x, y), dice(0, 6.28), dice(0.7, 1.15), seed=dice())


if __name__ == "__main__":
    main()
