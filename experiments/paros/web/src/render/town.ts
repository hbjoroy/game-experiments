// Builds Parikia's meshes from world.json: ground, streets, whitewashed houses with painted
// shutters and doors, churches, the harbour windmill and the piers.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { PIER_TOP, type Building, type Path, type Pier, type Terrain, type Vec2, type WorldData } from "../types";
import { heightField, type HeightField } from "./terrain";
import { LIMESTONE, asphalt, masonry, paving, plaster, shutters } from "./textures";

/** Core coordinates (x east, y north, z up) → three.js (x, y up, z south). */
export const toThree = (x: number, y: number, z: number): THREE.Vector3 => new THREE.Vector3(x, z, -y);

export type Town = {
  readonly group: THREE.Group;
  /** Meshes the camera must not pass through. */
  readonly solids: readonly THREE.Object3D[];
  readonly animate: (time: number) => void;
  /** Land-surface height at a core (x, y). */
  readonly ground: HeightField;
};

const LEVEL = 3.1;
const SHUTTER_COLOURS = ["#1f5fa8", "#2c7a5b", "#3c9fb0", "#7c2f2a", "#4f6d8a", "#1d4f8f"] as const;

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

const groundMesh = (t: Terrain, cells: Uint8Array, height: HeightField, material: THREE.Material): THREE.Mesh => {
  const land = (c: number, r: number): boolean =>
    c >= 0 && r >= 0 && c < t.cols && r < t.rows && cells[r * t.cols + c] === 1;
  const vcols = t.cols + 1;
  const vrows = t.rows + 1;
  const corner = (i: number, j: number): boolean =>
    land(i - 1, j - 1) || land(i, j - 1) || land(i - 1, j) || land(i, j);
  const positions = new Float32Array(vcols * vrows * 3);
  const uvs = new Float32Array(vcols * vrows * 2);
  for (let j = 0; j < vrows; j++) {
    for (let i = 0; i < vcols; i++) {
      const x = t.origin[0] + i * t.cell;
      const y = t.origin[1] + j * t.cell;
      const k = j * vcols + i;
      positions.set([x, corner(i, j) ? height(x, y) : -3.5, -y], k * 3);
      uvs.set([x / 4, y / 4], k * 2);
    }
  }
  const indices: number[] = [];
  for (let j = 0; j < t.rows; j++) {
    for (let i = 0; i < t.cols; i++) {
      const near = [-1, 0, 1].some((dj) => [-1, 0, 1].some((di) => land(i + di, j + dj)));
      if (!near) continue;
      const a = j * vcols + i;
      const b = a + 1;
      const c = a + vcols;
      const d = c + 1;
      indices.push(a, b, d, a, d, c);
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
  geometry.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, material);
  mesh.receiveShadow = true;
  return mesh;
};

// --- streets ---------------------------------------------------------------------------------

/** A ribbon along a polyline, draped over the ground, with world-space UVs (overlaps at joints
 * look seamless). Long segments are split so the ribbon follows the slope. */
const ribbon = (points: readonly Vec2[], width: number, lift: number, uvScale: number, height: HeightField): THREE.BufferGeometry => {
  const half = width / 2;
  const quads = points.slice(1).flatMap((b, i) => {
    const a = points[i] ?? b;
    const dx = b[0] - a[0];
    const dy = b[1] - a[1];
    const len = Math.hypot(dx, dy) || 1;
    const ux = dx / len;
    const uy = dy / len;
    const nx = -uy * half;
    const ny = ux * half;
    const pieces = Math.max(1, Math.ceil(len / 2));
    // Extend the first and last piece a little so consecutive segments overlap at bends.
    return Array.from({ length: pieces }, (_, k) => {
      const s0 = (k / pieces) * len - (k === 0 ? half * 0.8 : 0);
      const s1 = ((k + 1) / pieces) * len + (k === pieces - 1 ? half * 0.8 : 0);
      const p = [
        [a[0] + ux * s0 + nx, a[1] + uy * s0 + ny],
        [a[0] + ux * s0 - nx, a[1] + uy * s0 - ny],
        [a[0] + ux * s1 - nx, a[1] + uy * s1 - ny],
        [a[0] + ux * s1 + nx, a[1] + uy * s1 + ny],
      ] as const;
      return [p[0], p[1], p[2], p[0], p[2], p[3]];
    }).flat();
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(quads.flatMap(([x, y]) => [x, height(x, y) + lift, -y]), 3));
  geometry.setAttribute("uv", new THREE.Float32BufferAttribute(quads.flatMap(([x, y]) => [x / uvScale, y / uvScale]), 2));
  geometry.computeVertexNormals();
  return geometry;
};

const streets = (paths: readonly Path[], paved: THREE.Material, road: THREE.Material, height: HeightField): THREE.Group => {
  const group = new THREE.Group();
  const build = (subset: readonly Path[], material: THREE.Material, lift: number, scale: number): void => {
    const geometries = subset.map((p) => ribbon(p.points, p.width, lift, scale, height));
    const merged = geometries.length > 0 ? mergeGeometries(geometries) : null;
    if (!merged) return;
    const mesh = new THREE.Mesh(merged, material);
    mesh.receiveShadow = true;
    group.add(mesh);
  };
  build(paths.filter((p) => p.kind === "Road"), road, 0.03, 3);
  build(paths.filter((p) => p.kind !== "Road"), paved, 0.05, 2.4);
  return group;
};

// --- buildings ---------------------------------------------------------------------------------

type Shell = { readonly walls: THREE.BufferGeometry; readonly roof: THREE.BufferGeometry };

const shell = (b: Building): Shell => {
  const base = b.base;
  const fp = b.footprint;
  const edges = fp.map((a, i) => [a, fp[(i + 1) % fp.length] ?? a] as const);
  const lengths = edges.map(([a, c]) => Math.hypot(c[0] - a[0], c[1] - a[1]));
  const starts = lengths.map((_, i) => lengths.slice(0, i).reduce((s, l) => s + l, 0));
  const wallPos = edges.flatMap(([a, c]) => {
    const q = [
      [a[0], base, -a[1]],
      [c[0], base, -c[1]],
      [c[0], b.top, -c[1]],
      [a[0], b.top, -a[1]],
    ] as const;
    return [q[0], q[1], q[2], q[0], q[2], q[3]].flat();
  });
  const wallUv = edges.flatMap((_, i) => {
    const u0 = (starts[i] ?? 0) / 3;
    const u1 = u0 + (lengths[i] ?? 0) / 3;
    const v0 = base / 3;
    const v1 = b.top / 3;
    return [u0, v0, u1, v0, u1, v1, u0, v0, u1, v1, u0, v1];
  });
  const wallNormal = edges.flatMap(([a, c], i) => {
    const len = lengths[i] || 1;
    const n = [(c[1] - a[1]) / len, 0, (c[0] - a[0]) / len];
    return [n, n, n, n, n, n].flat();
  });
  const walls = new THREE.BufferGeometry();
  walls.setAttribute("position", new THREE.Float32BufferAttribute(wallPos, 3));
  walls.setAttribute("uv", new THREE.Float32BufferAttribute(wallUv, 2));
  walls.setAttribute("normal", new THREE.Float32BufferAttribute(wallNormal, 3));

  const contour = fp.map(([x, y]) => new THREE.Vector2(x, y));
  const faces = THREE.ShapeUtils.triangulateShape(contour, []);
  const roofPos = faces.flatMap((face) => {
    const [i, j, k] = face;
    const p = [fp[i ?? 0], fp[j ?? 0], fp[k ?? 0]].map((v) => v ?? [0, 0]);
    const [a, c, d] = p as [Vec2, Vec2, Vec2];
    const up = (c[0] - a[0]) * (d[1] - a[1]) - (c[1] - a[1]) * (d[0] - a[0]) > 0;
    const tri = up ? [a, c, d] : [a, d, c];
    return tri.flatMap(([x, y]) => [x, b.top, -y]);
  });
  const roof = new THREE.BufferGeometry();
  roof.setAttribute("position", new THREE.Float32BufferAttribute(roofPos, 3));
  roof.setAttribute(
    "uv",
    new THREE.Float32BufferAttribute(
      roofPos.flatMap((v, i) => (i % 3 === 0 ? [v / 3] : i % 3 === 2 ? [-v / 3] : [])),
      2,
    ),
  );
  roof.setAttribute("normal", new THREE.Float32BufferAttribute(roofPos.map((_, i) => (i % 3 === 1 ? 1 : 0)), 3));
  return { walls, roof };
};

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
    const at = toThree(a[0] + dx * t, a[1] + dy * t, z).addScaledVector(outward, 0.04);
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
  const doorSlot = slots.findIndex((s) => s.e === longest);
  const doors = doorSlot >= 0 ? [slots[doorSlot]].flatMap((s) => (s ? [{ matrix: place(s.a, s.c, s.t, s.ground + 1.05), colour }] : [])) : [];
  const windows = slots.flatMap((s, si) => {
    const floors = Math.max(1, Math.round((b.top - s.ground - 0.45) / LEVEL));
    return Array.from({ length: floors }, (_, f) => f).flatMap((f) => {
      const skip = (f === 0 && si === doorSlot) || hash(b.id * 31 + si * 7 + f) < 0.25;
      return skip ? [] : [{ matrix: place(s.a, s.c, s.t, s.ground + f * LEVEL + 1.65), colour }];
    });
  });
  return { windows, doors };
};

const instanced = (geometry: THREE.BufferGeometry, material: THREE.Material, items: readonly Opening[]): THREE.InstancedMesh => {
  const mesh = new THREE.InstancedMesh(geometry, material, Math.max(1, items.length));
  items.forEach((it, i) => {
    mesh.setMatrixAt(i, it.matrix);
    mesh.setColorAt(i, it.colour);
  });
  mesh.count = items.length;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
};

const centroid = (fp: readonly Vec2[]): Vec2 => [
  fp.reduce((s, p) => s + p[0], 0) / fp.length,
  fp.reduce((s, p) => s + p[1], 0) / fp.length,
];

const area = (fp: readonly Vec2[]): number =>
  Math.abs(fp.reduce((s, p, i) => {
    const q = fp[(i + 1) % fp.length] ?? p;
    return s + p[0] * q[1] - q[0] * p[1];
  }, 0)) / 2;

const dome = (b: Building, material: THREE.Material): THREE.Group => {
  const [cx, cy] = centroid(b.footprint);
  const r = Math.min(4.5, Math.max(1.2, Math.sqrt(area(b.footprint)) * 0.2));
  const cap = new THREE.Mesh(new THREE.SphereGeometry(r, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), material);
  cap.position.y = r * 0.45;
  const drum = new THREE.Mesh(new THREE.CylinderGeometry(r, r, r * 0.45, 32), material);
  drum.position.y = r * 0.225;
  const cross = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.6, 0.06), material);
  cross.position.y = r * 1.45 + 0.3;
  const group = new THREE.Group();
  group.position.copy(toThree(cx, cy, b.top));
  [cap, drum, cross].forEach((m) => {
    m.castShadow = true;
    group.add(m);
  });
  return group;
};

const windmill = (b: Building, wall: THREE.Material, height: HeightField): { readonly object: THREE.Group; readonly sails: THREE.Group } => {
  const [cx, cy] = centroid(b.footprint);
  const ground = height(cx, cy);
  const tall = b.top - ground;
  const r = b.footprint.reduce((s, p) => s + Math.hypot(p[0] - cx, p[1] - cy), 0) / b.footprint.length;
  const group = new THREE.Group();
  group.position.copy(toThree(cx, cy, ground - 0.5));
  const tower = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.85, r, tall + 0.5, 32), wall);
  tower.position.y = (tall + 0.5) / 2;
  const wood = new THREE.MeshStandardMaterial({ color: 0x5a3c26, roughness: 0.85 });
  const roof = new THREE.Mesh(new THREE.ConeGeometry(r * 0.95, 1.8, 32), wood);
  roof.position.y = tall + 0.5 + 0.9;
  const door = new THREE.Mesh(new THREE.BoxGeometry(0.9, 1.9, 0.2), new THREE.MeshStandardMaterial({ color: 0x1f5fa8, roughness: 0.6 }));
  door.position.set(0, 0.5 + 0.95, r * 0.98);
  // The sails face the bay (north-west).
  const hub = new THREE.Group();
  hub.position.y = tall + 0.5 + 0.4;
  hub.rotation.y = Math.atan2(-1, -1);
  const sails = new THREE.Group();
  sails.position.z = r * 0.95 + 0.3;
  const canvas = new THREE.MeshStandardMaterial({ color: 0xf2ebdc, roughness: 0.9, side: THREE.DoubleSide });
  Array.from({ length: 8 }, (_, i) => i).forEach((i) => {
    const arm = new THREE.Group();
    arm.rotation.z = (i / 8) * Math.PI * 2;
    const spar = new THREE.Mesh(new THREE.BoxGeometry(0.08, 4.2, 0.08), wood);
    spar.position.y = 2.1;
    const sail = new THREE.Mesh(new THREE.PlaneGeometry(1.1, 3.4), canvas);
    sail.position.set(0.55, 2.4, 0.02);
    sail.rotation.y = 0.25;
    arm.add(spar, sail);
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

export const buildTown = (world: WorldData): Town => {
  const group = new THREE.Group();
  const cells = decodeTerrain(world.terrain);
  const height = heightField(world.elevation);

  const ground = groundMesh(world.terrain, cells, height, surfaceMaterial(paving(LIMESTONE), { roughness: 0.9, bumpScale: 1 }));
  const pavedMat = surfaceMaterial(paving(), { roughness: 0.8, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
  const roadMat = surfaceMaterial(asphalt(), { roughness: 0.9, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  const whitewash = plaster();
  const wallMat = surfaceMaterial(whitewash, { roughness: 0.92, bumpScale: 2 });
  const roofMat = surfaceMaterial(whitewash, { roughness: 0.95, color: 0xecebe6 });
  const stoneMat = surfaceMaterial(masonry(), { roughness: 0.9, bumpScale: 3 });
  const domeBlue = new THREE.MeshStandardMaterial({ color: 0x2a5ea8, roughness: 0.55 });
  const domeWhite = surfaceMaterial(whitewash, { roughness: 0.9 });
  const concrete = new THREE.MeshStandardMaterial({ color: 0xb8b4aa, roughness: 0.95 });

  const houses = world.buildings.filter((b) => b.kind !== "Windmill");
  const shells = houses.map((b) => ({ b, s: shell(b) }));
  const meshOf = (geometries: THREE.BufferGeometry[], material: THREE.Material): THREE.Mesh | null => {
    const merged = geometries.length > 0 ? mergeGeometries(geometries) : null;
    if (!merged) return null;
    const mesh = new THREE.Mesh(merged, material);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  };
  const whiteWalls = meshOf(shells.filter(({ b }) => b.kind !== "Castle").map(({ s }) => s.walls), wallMat);
  const stoneWalls = meshOf(shells.filter(({ b }) => b.kind === "Castle").map(({ s }) => s.walls), stoneMat);
  const roofs = meshOf(shells.map(({ s }) => s.roof), roofMat);
  const solids = [whiteWalls, stoneWalls, roofs].flatMap((m) => (m ? [m] : []));

  const allOpenings = houses.filter((b) => b.kind === "House").map((b) => openings(b, height));
  const shutterMat = new THREE.MeshStandardMaterial({ map: shutters(), roughness: 0.6 });
  const windows = instanced(new THREE.BoxGeometry(0.85, 1.15, 0.07), shutterMat, allOpenings.flatMap((o) => o.windows));
  const doors = instanced(new THREE.BoxGeometry(1.0, 2.1, 0.07), shutterMat, allOpenings.flatMap((o) => o.doors));

  const domes = world.buildings
    .filter((b) => b.kind === "Church")
    .map((b) => dome(b, area(b.footprint) < 150 ? domeBlue : domeWhite));

  const mills = world.buildings.filter((b) => b.kind === "Windmill").map((b) => windmill(b, wallMat, height));

  const piers = world.piers.flatMap((p) => {
    const g = pierGeometry(p);
    if (!g) return [];
    const m = new THREE.Mesh(g, concrete);
    m.receiveShadow = true;
    m.castShadow = true;
    return [m];
  });

  group.add(ground, streets(world.paths, pavedMat, roadMat, height), ...solids, windows, doors, ...domes, ...piers, ...mills.map((m) => m.object));

  return {
    group,
    solids: [...solids, ...mills.map((m) => m.object)],
    animate: (time) => mills.forEach((m) => void (m.sails.rotation.z = -time * 0.35)),
    ground: height,
  };
};
