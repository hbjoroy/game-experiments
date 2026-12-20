// Builds Parikia's meshes from the world data and the Blender models (models.ts). Two layers
// (docs/streaming.md): what every device holds is built once from base.json (ground, streets,
// shore, seafront, businesses, piers, bushes and stones, the low-detail town and every shared
// material); a tile's whitewashed houses with painted shutters and doors, church domes, windmills,
// trees and parked vehicles are built when its chunk streams in, and freed again when it is released.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { PIER_TOP, type BaseData, type Building, type ChunkData, type Pier, type Terrain, type Vec2 } from "../types";
import { groundMesh } from "./ground";
import { businesses } from "./businesses";
import { seafront } from "./seafront";
import { shore } from "./shore";
import { shoreline } from "./shoreline";
import { streets } from "./streets";
import { planter, scenery } from "./vegetation";
import { garage } from "./vehicles";
import { harbour } from "./boats";
import { shopMaterials, shopMeshes } from "./shopfronts";
import { type BarrierMaterials, barrierMeshes } from "./barriers";
import type { Models, Parts } from "./models";
import { heightField, type HeightField } from "./terrain";
import { masonry, plaster, shutters } from "./textures";

/** Core coordinates (x east, y north, z up) → three.js (x, y up, z south). */
export const toThree = (x: number, y: number, z: number): THREE.Vector3 => new THREE.Vector3(x, z, -y);

/** One tile's detailed scene: added to the town while the tile is loaded. */
export type ChunkScene = {
  readonly group: THREE.Group;
  /** Meshes the camera must not pass through. */
  readonly solids: readonly THREE.Object3D[];
  readonly animate: (time: number) => void;
  /** Frees what only this tile uses (its geometries and instance buffers); shared geometries,
   * materials and textures stay. The scene must not be drawn afterwards. */
  readonly dispose: () => void;
  /** Triangles it draws, instances counted, and the geometries it owns (streaming readout). */
  readonly triangles: number;
  readonly geometries: number;
};

export type Town = {
  /** The base scene and the low-detail town; chunk groups are added to it as they load. */
  readonly group: THREE.Group;
  /** Land-surface height at a core (x, y). */
  readonly ground: HeightField;
  /** Each tile's low-detail buildings by tile key, visible until its chunk replaces it. */
  readonly far: ReadonlyMap<string, THREE.Object3D>;
  /** Builds a tile's scene from its chunk data and house bodies (null for a tile without a
   * model). Takes ownership of the body geometries. */
  readonly chunk: (data: ChunkData, bodies: Parts | null) => ChunkScene;
};

const LEVEL = 3.1;
/** Shutter and door paint, weighted as seen in Parikia: mostly Cycladic blues, a fair share of
 * oxblood red, and now and then green, turquoise or grey. Repeats set the odds. */
const SHUTTER_COLOURS = [
  ...Array<string>(5).fill("#1f5fa8"),
  ...Array<string>(4).fill("#1d4f8f"),
  ...Array<string>(3).fill("#2a6fb8"),
  ...Array<string>(3).fill("#7c2f2a"),
  "#2c7a5b",
  "#3c9fb0",
  "#5f6f78",
] as const;

const hash = (n: number): number => {
  const h = Math.sin(n * 12.9898) * 43758.5453;
  return h - Math.floor(h);
};

// --- terrain ---------------------------------------------------------------------------------

export const decodeTerrain = (t: Terrain): Uint8Array =>
  Uint8Array.from(
    t.runs.flatMap((runs) =>
      runs.flatMap((value, i) => (i % 2 === 0 ? Array.from({ length: runs[i + 1] ?? 0 }, () => value) : [])),
    ),
  );

// --- buildings ---------------------------------------------------------------------------------

type Opening = { readonly matrix: THREE.Matrix4; readonly colour: THREE.Color };

/** Shutters and doors along the walls of a house. */
const openings = (b: Building, height: HeightField): { readonly windows: readonly Opening[]; readonly doors: readonly Opening[] } => {
  const colour = new THREE.Color(SHUTTER_COLOURS[Math.floor(hash(b.id) * SHUTTER_COLOURS.length)] ?? "#1f5fa8");
  const fp = b.footprint;
  const edges = fp.map((a, i) => [a, fp[(i + 1) % fp.length] ?? a] as const);
  const longest = edges.reduce((best, e, i) => {
    const l = Math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]);
    return l > best.len ? { i, len: l } : best;
  }, { i: 0, len: 0 }).i;
  const place = (a: Vec2, c: Vec2, t: number, z: number): THREE.Matrix4 => {
    const dx = c[0] - a[0];
    const dy = c[1] - a[1];
    const len = Math.hypot(dx, dy) || 1;
    const outward = new THREE.Vector3(dy / len, 0, dx / len);
    const at = toThree(a[0] + dx * t, a[1] + dy * t, z);
    const yaw = Math.atan2(outward.x, outward.z);
    return new THREE.Matrix4().compose(at, new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), yaw), new THREE.Vector3(1, 1, 1));
  };
  const slots = edges.flatMap(([a, c], e) => {
    const len = Math.hypot(c[0] - a[0], c[1] - a[1]);
    const count = Math.floor((len - 1.2) / 2.8);
    return Array.from({ length: Math.max(0, count) }, (_, k) => {
      const t = (k + 1) / (count + 1);
      // On a slope each slot has its own street level: count storeys from there.
      const ground = height(a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t);
      return { a, c, e, t, ground };
    });
  });
  // A hand-described house (the home) has its street front modelled in Blender: no generic door,
  // nor windows on the wall nearest its street door or on the walls it lists as plain (round the
  // outside space at its SE end).
  const door = b.detail?.door;
  const near = (p: Vec2, q: Vec2): boolean => Math.hypot(p[0] - q[0], p[1] - q[1]) < 0.05;
  const plain = (a: Vec2, c: Vec2): boolean => (b.detail?.plain ?? []).some(([pa, pc]) => near(a, pa) && near(c, pc));
  const streetEdge = door
    ? edges.reduce(
        (best, [a, c], i) => {
          const d = Math.hypot((a[0] + c[0]) / 2 - door[0], (a[1] + c[1]) / 2 - door[1]);
          return d < best.d ? { i, d } : best;
        },
        { i: -1, d: Infinity },
      ).i
    : -1;
  // Shopfronts: their sign and awning keep generic shutters and doors off that stretch of wall
  // up to `clear` above the street (a rule for every building with a shopfront).
  const shops = b.shopfronts ?? [];
  const covered = (s: (typeof slots)[number], z: number): boolean => {
    const x = s.a[0] + (s.c[0] - s.a[0]) * s.t;
    const y = s.a[1] + (s.c[1] - s.a[1]) * s.t;
    return shops.some((span) => {
      const dx = span.b[0] - span.a[0];
      const dy = span.b[1] - span.a[1];
      const len2 = dx * dx + dy * dy || 1;
      const u = ((x - span.a[0]) * dx + (y - span.a[1]) * dy) / len2;
      const off = Math.abs((x - span.a[0]) * dy - (y - span.a[1]) * dx) / Math.sqrt(len2);
      // a window is 1.3 m tall around z: its bottom must clear the sign and awning
      return u >= 0 && u <= 1 && off < 1.0 && z - 0.75 < s.ground + span.clear;
    });
  };
  const doorSlot = door ? -1 : slots.findIndex((s) => s.e === longest && !covered(s, s.ground + 1.65));
  // The door model's origin is its threshold, the window's the middle of the opening.
  const doors = doorSlot >= 0 ? [slots[doorSlot]].flatMap((s) => (s ? [{ matrix: place(s.a, s.c, s.t, s.ground), colour }] : [])) : [];
  const windows = slots.flatMap((s, si) => {
    const floors = Math.max(1, Math.round((b.top - s.ground - 0.45) / LEVEL));
    return Array.from({ length: floors }, (_, f) => f).flatMap((f) => {
      const z = s.ground + f * LEVEL + 1.65;
      const skip = (f === 0 && si === doorSlot) || s.e === streetEdge || plain(s.a, s.c) || covered(s, z) || hash(b.id * 31 + si * 7 + f) < 0.25;
      return skip ? [] : [{ matrix: place(s.a, s.c, s.t, z), colour }];
    });
  });
  return { windows, doors };
};

/** A Blender model at every opening: one instanced mesh per material; only shutters take the
 * house's colour. None for a tile without openings. */
const instancedParts = (parts: Parts, material: (name: string) => THREE.Material, items: readonly Opening[]): THREE.InstancedMesh[] =>
  items.length === 0 ? [] : [...parts].map(([name, geometry]) => {
    const mesh = new THREE.InstancedMesh(geometry, material(name), items.length);
    const white = new THREE.Color(1, 1, 1);
    items.forEach((it, i) => {
      mesh.setMatrixAt(i, it.matrix);
      mesh.setColorAt(i, name.startsWith("Shutter") ? it.colour : white);
    });
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    mesh.computeBoundingSphere();
    return mesh;
  });

const centroid = (fp: readonly Vec2[]): Vec2 => [
  fp.reduce((s, p) => s + p[0], 0) / fp.length,
  fp.reduce((s, p) => s + p[1], 0) / fp.length,
];

const area = (fp: readonly Vec2[]): number =>
  Math.abs(fp.reduce((s, p, i) => {
    const q = fp[(i + 1) % fp.length] ?? p;
    return s + p[0] * q[1] - q[0] * p[1];
  }, 0)) / 2;

/** A dome of radius 1 sitting on the roof: drum, cap and cross share these geometries in every
 * church, scaled per building, so domes add nothing to free when a tile goes. */
type DomeKit = { readonly cap: THREE.BufferGeometry; readonly drum: THREE.BufferGeometry; readonly cross: THREE.BufferGeometry };

const domeKit = (): DomeKit => ({
  cap: new THREE.SphereGeometry(1, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2),
  drum: new THREE.CylinderGeometry(1, 1, 1, 32),
  cross: new THREE.BoxGeometry(0.06, 0.6, 0.06),
});

const dome = (kit: DomeKit, b: Building, material: THREE.Material): THREE.Group => {
  const [cx, cy] = centroid(b.footprint);
  const r = Math.min(4.5, Math.max(1.2, Math.sqrt(area(b.footprint)) * 0.2));
  const cap = new THREE.Mesh(kit.cap, material);
  cap.scale.setScalar(r);
  cap.position.y = r * 0.45;
  const drum = new THREE.Mesh(kit.drum, material);
  drum.scale.set(r, r * 0.45, r);
  drum.position.y = r * 0.225;
  const cross = new THREE.Mesh(kit.cross, material);
  cross.position.y = r * 1.45 + 0.3;
  const group = new THREE.Group();
  group.position.copy(toThree(cx, cy, b.top));
  [cap, drum, cross].forEach((m) => {
    m.castShadow = true;
    group.add(m);
  });
  return group;
};

type MillMaterials = { readonly wall: THREE.Material; readonly wood: THREE.Material; readonly door: THREE.Material; readonly canvas: THREE.Material };

/** A windmill's own geometries depend on its size; the materials are shared. */
const windmill = (b: Building, mat: MillMaterials, height: HeightField): { readonly object: THREE.Group; readonly sails: THREE.Group } => {
  const [cx, cy] = centroid(b.footprint);
  const ground = height(cx, cy);
  const tall = b.top - ground;
  const r = b.footprint.reduce((s, p) => s + Math.hypot(p[0] - cx, p[1] - cy), 0) / b.footprint.length;
  const group = new THREE.Group();
  group.position.copy(toThree(cx, cy, ground - 0.5));
  const tower = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.85, r, tall + 0.5, 32), mat.wall);
  tower.position.y = (tall + 0.5) / 2;
  const roof = new THREE.Mesh(new THREE.ConeGeometry(r * 0.95, 1.8, 32), mat.wood);
  roof.position.y = tall + 0.5 + 0.9;
  const door = new THREE.Mesh(new THREE.BoxGeometry(0.9, 1.9, 0.2), mat.door);
  door.position.set(0, 0.5 + 0.95, r * 0.98);
  // The sails face the bay (north-west).
  const hub = new THREE.Group();
  hub.position.y = tall + 0.5 + 0.4;
  hub.rotation.y = Math.atan2(-1, -1);
  const sails = new THREE.Group();
  sails.position.z = r * 0.95 + 0.3;
  const spar = new THREE.BoxGeometry(0.08, 4.2, 0.08);
  const sail = new THREE.PlaneGeometry(1.1, 3.4);
  Array.from({ length: 8 }, (_, i) => i).forEach((i) => {
    const arm = new THREE.Group();
    arm.rotation.z = (i / 8) * Math.PI * 2;
    const sparMesh = new THREE.Mesh(spar, mat.wood);
    sparMesh.position.y = 2.1;
    const sailMesh = new THREE.Mesh(sail, mat.canvas);
    sailMesh.position.set(0.55, 2.4, 0.02);
    sailMesh.rotation.y = 0.25;
    arm.add(sparMesh, sailMesh);
    sails.add(arm);
  });
  hub.add(sails);
  [tower, roof, door].forEach((m) => {
    m.castShadow = true;
    m.receiveShadow = true;
  });
  group.add(tower, roof, door, hub);
  return { object: group, sails };
};

/** The meshes under `root` (a traversal callback: collecting into a local array is the plain way). */
const meshesUnder = (root: THREE.Object3D): THREE.Mesh[] => {
  const out: THREE.Mesh[] = [];
  root.traverse((o) => {
    if (o instanceof THREE.Mesh) out.push(o);
  });
  return out;
};

/** Every geometry under `root`, each once (a windmill's arms share theirs). */
const geometriesOf = (root: THREE.Object3D): Set<THREE.BufferGeometry> => new Set(meshesUnder(root).map((m) => m.geometry));

/** Triangles drawn by the meshes under `root`, instances counted. */
export const trianglesOf = (root: THREE.Object3D): number =>
  meshesUnder(root).reduce((total, m) => {
    const g: THREE.BufferGeometry = m.geometry;
    const vertices = g.index?.count ?? g.getAttribute("position").count;
    return total + (vertices / 3) * (m instanceof THREE.InstancedMesh ? m.count : 1);
  }, 0);

// --- piers -----------------------------------------------------------------------------------

const pierGeometry = (pier: Pier): THREE.BufferGeometry | null => {
  const top = PIER_TOP;
  const depth = 4;
  switch (pier.shape.kind) {
    case "Area": {
      const shape = new THREE.Shape(pier.shape.polygon.map(([x, y]) => new THREE.Vector2(x, y)));
      const g = new THREE.ExtrudeGeometry(shape, { depth, bevelEnabled: false });
      // Extrusion runs along +z of the shape plane: lay it down so the top is at street level.
      g.rotateX(-Math.PI / 2);
      g.translate(0, top - depth, 0);
      return g;
    }
    case "Line": {
      const { width, points } = pier.shape;
      const boxes = points.slice(1).map((b, i) => {
        const a = points[i] ?? b;
        const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
        const g = new THREE.BoxGeometry(len + width * 0.5, depth, width);
        g.rotateY(Math.atan2(b[1] - a[1], b[0] - a[0]));
        g.translate((a[0] + b[0]) / 2, top - depth / 2, -(a[1] + b[1]) / 2);
        return g.toNonIndexed();
      });
      return boxes.length > 0 ? mergeGeometries(boxes) : null;
    }
  }
};

// --- assembly --------------------------------------------------------------------------------

const surfaceMaterial = (s: { readonly map: THREE.Texture; readonly bump: THREE.Texture }, opts: THREE.MeshStandardMaterialParameters): THREE.MeshStandardMaterial =>
  new THREE.MeshStandardMaterial({ map: s.map, bumpMap: s.bump, bumpScale: 1.5, ...opts });

export const buildTown = (world: BaseData, models: Models, lite: boolean): Town => {
  const group = new THREE.Group();
  const cells = decodeTerrain(world.terrain);
  const height = heightField(world.elevation);

  // Materials and textures: created once here and shared by every tile, so loading and releasing
  // tiles never creates or frees one (nor compiles a shader).
  const whitewash = plaster();
  const wallMat = surfaceMaterial(whitewash, { roughness: 0.92, bumpScale: 2 });
  const domeBlue = new THREE.MeshStandardMaterial({ color: 0x2a5ea8, roughness: 0.55 });
  const domeWhite = surfaceMaterial(whitewash, { roughness: 0.9 });
  const concrete = new THREE.MeshStandardMaterial({ color: 0xb8b4aa, roughness: 0.95 });
  const mill: MillMaterials = {
    wall: wallMat,
    wood: new THREE.MeshStandardMaterial({ color: 0x5a3c26, roughness: 0.85 }),
    door: new THREE.MeshStandardMaterial({ color: 0x1f5fa8, roughness: 0.6 }),
    canvas: new THREE.MeshStandardMaterial({ color: 0xf2ebdc, roughness: 0.9, side: THREE.DoubleSide }),
  };

  // House bodies come from Blender with ambient occlusion baked into the vertex colours; the
  // materials here (by the names Blender gave them) multiply by it.
  const ao = { vertexColors: true } as const;
  const roof = surfaceMaterial(whitewash, { roughness: 0.95, color: 0xecebe6 });
  const bodyMaterials: Readonly<Record<string, THREE.Material>> = {
    Plaster: surfaceMaterial(whitewash, { ...ao, roughness: 0.92, bumpScale: 2 }),
    // The foot of the wall: splashed and re-limed, a shade greyer.
    PlasterBase: surfaceMaterial(whitewash, { ...ao, roughness: 0.95, bumpScale: 2.5, color: 0xdcd8cf }),
    // A roof's only vertices sit against its parapet, so baked AO would grey the whole deck;
    // the screen-space pass (post.ts) shades the parapet's foot instead.
    Roof: roof,
    Stone: surfaceMaterial(masonry(), { ...ao, roughness: 0.9, bumpScale: 3 }),
    // Solar water heaters on the roofs: dark glass panel, pale tank, painted frame.
    Reveal: new THREE.MeshStandardMaterial({ color: 0x16222e, roughness: 0.25, metalness: 0.2 }),
    Marble: new THREE.MeshStandardMaterial({ color: 0xd4d7d9, roughness: 0.45, metalness: 0.3 }),
    Trim: new THREE.MeshStandardMaterial({ ...ao, color: 0xe9e7e0, roughness: 0.85 }),
    // The home's roof terrace and furniture (blender_town.py add_detail): pale cream tiles, grey
    // screed, rough beige render, teak, cobalt shutters, cream canvas, terracotta, glass, leaves.
    Tile: new THREE.MeshStandardMaterial({ ...ao, color: 0xe6dfcf, roughness: 0.6 }),
    Screed: new THREE.MeshStandardMaterial({ ...ao, color: 0xa69d8c, roughness: 0.97 }),
    Render: new THREE.MeshStandardMaterial({ ...ao, color: 0xc9bca2, roughness: 1 }),
    Wood: new THREE.MeshStandardMaterial({ ...ao, color: 0x8a5f3a, roughness: 0.8 }),
    Paint: new THREE.MeshStandardMaterial({ ...ao, color: 0x1f4fa0, roughness: 0.6 }),
    Fabric: new THREE.MeshStandardMaterial({ ...ao, color: 0xeee4cc, roughness: 0.95, side: THREE.DoubleSide }),
    Terracotta: new THREE.MeshStandardMaterial({ ...ao, color: 0xa8532e, roughness: 0.9 }),
    Glass: new THREE.MeshStandardMaterial({ color: 0x22303a, roughness: 0.1, metalness: 0.4 }),
    Leaf: new THREE.MeshStandardMaterial({ ...ao, color: 0x4a6a30, roughness: 0.95 }),
    // White painted metal and concrete without baked AO (thin bars would bake almost black), the
    // shaded inside of the home's arched recess, its dark red-brown door.
    Rail: new THREE.MeshStandardMaterial({ color: 0xf4f2ec, roughness: 0.7 }),
    Shade: new THREE.MeshStandardMaterial({ color: 0x8e8b85, roughness: 0.95 }),
    DoorWood: new THREE.MeshStandardMaterial({ color: 0x4a2216, roughness: 0.7 }),
    // The home's broken beige roller blind, hanging askew over the owner's balcony door.
    // (no baked AO: it sits between the door, the hood and the awning, which baked it nearly brown)
    Blind: new THREE.MeshStandardMaterial({ color: 0xd9c49b, roughness: 0.85, side: THREE.DoubleSide }),
    // The lean-to's corrugated sheet roof over the outside space at the home's SE end (no baked AO:
    // a big face with its few vertices against the walls baked nearly black).
    Sheet: new THREE.MeshStandardMaterial({ color: 0x8d8780, roughness: 0.6, metalness: 0.35 }),
  };
  const propMaterials: Readonly<Record<string, THREE.Material>> = {
    Trim: new THREE.MeshStandardMaterial({ color: 0xf3f1ea, roughness: 0.85 }),
    Marble: new THREE.MeshStandardMaterial({ color: 0xe4e2dc, roughness: 0.45 }),
    Reveal: new THREE.MeshStandardMaterial({ color: 0x1c1b1a, roughness: 0.9 }),
    Shutter: new THREE.MeshStandardMaterial({ map: shutters(), roughness: 0.6 }),
  };
  const propMaterial = (name: string): THREE.Material =>
    propMaterials[name.startsWith("Shutter") ? "Shutter" : name] ?? propMaterials["Trim"] ?? wallMat;
  const domes = domeKit();
  const plant = planter(models.trees, height);
  const park = garage(models.vehicles, height);
  const moor = harbour(models.boats, height);
  const shops = shopMaterials();
  const fences: BarrierMaterials = {
    wall: wallMat,
    coping: new THREE.MeshStandardMaterial({ color: 0xe9e7e0, roughness: 0.9 }),
    hedge: new THREE.MeshStandardMaterial({ color: 0x3b5426, roughness: 0.95, vertexColors: true }),
    kerb: new THREE.MeshStandardMaterial({ color: 0xeceae3, roughness: 0.92 }),
  };

  // The low-detail town: plain footprints, so no baked AO (a vertex-colour material would turn
  // them black); the same whitewash and roof deck as the detailed houses, so a tile changing over
  // reads as gaining detail rather than changing colour. Shadows are nearly free: far tiles lie
  // outside the shadow camera (environment.ts) whenever they are shown while exploring.
  const farMaterial = (name: string): THREE.Material => (name === "Roof" ? roof : wallMat);
  const far = new Map(
    [...models.far].map(([key, parts]) => {
      const tile = new THREE.Group();
      tile.name = `far_${key}`;
      [...parts].forEach(([name, geometry]) => {
        const mesh = new THREE.Mesh(geometry, farMaterial(name));
        mesh.castShadow = true;
        mesh.receiveShadow = true;
        tile.add(mesh);
      });
      return [key, tile] as const;
    }),
  );

  const piers = world.piers.flatMap((p) => {
    const g = pierGeometry(p);
    if (!g) return [];
    const m = new THREE.Mesh(g, concrete);
    m.receiveShadow = true;
    m.castShadow = true;
    return [m];
  });

  group.add(
    groundMesh(world.terrain, cells, height, shoreline(world.seawalls)),
    scenery(world.terrain, cells, height),
    streets(world.paths, height),
    shore(world.terrain, cells, height, world.piers, world.seawalls),
    seafront(world.paths, height),
    businesses(world.places, height),
    // The landmark trees (the Norfolk Island pine): in the base, so they show from every tile.
    ...plant((world.landmarks ?? []).map((l) => ({ ...l, trunk: 0.35 }))),
    ...piers,
    ...far.values(),
  );

  const chunk = (data: ChunkData, bodies: Parts | null): ChunkScene => {
    const buildings = data.buildings ?? [];
    const houses = [...(bodies ?? new Map<string, THREE.BufferGeometry>())].map(([name, geometry]) => {
      const m = new THREE.Mesh(geometry, bodyMaterials[name] ?? bodyMaterials["Plaster"] ?? wallMat);
      m.castShadow = true;
      m.receiveShadow = true;
      return m;
    });
    const tileOpenings = buildings.filter((b) => b.kind === "House").map((b) => openings(b, height));
    const fronts = shopMeshes(data.shopfronts ?? [], data.terraces ?? [], shops, lite);
    const instanced = [
      ...instancedParts(models.window, propMaterial, tileOpenings.flatMap((o) => o.windows)),
      ...instancedParts(models.door, propMaterial, tileOpenings.flatMap((o) => o.doors)),
      // Landmark trees are drawn from the base (above).
      ...plant((data.trees ?? []).filter((t) => t.kind !== "Araucaria")),
      ...park(data.vehicles ?? []),
      ...moor(data.boats ?? []),
    ];
    const churchDomes = buildings
      .filter((b) => b.kind === "Church")
      // Most domes are painted blue; about one in five is left white, more often on the big churches.
      .map((b) => dome(domes, b, hash(b.id * 7 + 3) < (area(b.footprint) < 150 ? 0.12 : 0.35) ? domeWhite : domeBlue));
    const mills = buildings.filter((b) => b.kind === "Windmill").map((b) => windmill(b, mill, height));
    const walls = barrierMeshes(data.barriers ?? [], height, fences);
    const tile = new THREE.Group();
    const parts = [...houses, ...instanced, ...churchDomes, ...mills.map((m) => m.object), ...walls, ...fronts];
    if (parts.length > 0) tile.add(...parts);
    // Only what this tile created: body geometries (handed over by the caller), the mills' and the walls'.
    const owned = [
      ...houses.map((h) => h.geometry),
      ...mills.flatMap((m) => [...geometriesOf(m.object)]),
      ...walls.map((w) => w.geometry),
      ...fronts.map((f) => f.geometry),
    ];
    // The sign board material and its atlas are this tile's alone.
    const ownMaterials = fronts.flatMap((f) => (f.material instanceof THREE.MeshStandardMaterial && f.material.map ? [f.material] : []));
    return {
      group: tile,
      solids: [...houses, ...mills.map((m) => m.object), ...walls],
      animate: (time) => mills.forEach((m) => void (m.sails.rotation.z = -time * 0.35)),
      dispose: () => {
        owned.forEach((g) => g.dispose());
        ownMaterials.forEach((m) => {
          m.map?.dispose();
          m.dispose();
        });
        // Frees the instance matrix and colour buffers; the shared model geometry stays.
        instanced.forEach((m) => m.dispose());
      },
      triangles: trianglesOf(tile),
      geometries: owned.length,
    };
  };

  return { group, ground: height, far, chunk };
};
