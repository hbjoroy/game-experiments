// Builds Parikia's meshes from world.json and the Blender models (models.ts): ground, streets,
// whitewashed houses with painted shutters and doors, churches, the harbour windmill and the piers.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { PIER_TOP, type Building, type Pier, type Terrain, type Vec2, type WorldData } from "../types";
import { groundMesh } from "./ground";
import { businesses } from "./businesses";
import { seafront } from "./seafront";
import { shore } from "./shore";
import { streets } from "./streets";
import { vegetation } from "./vegetation";
import type { Models, Parts } from "./models";
import { heightField, type HeightField } from "./terrain";
import { masonry, plaster, shutters } from "./textures";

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
  const doorSlot = slots.findIndex((s) => s.e === longest);
  // The door model's origin is its threshold, the window's the middle of the opening.
  const doors = doorSlot >= 0 ? [slots[doorSlot]].flatMap((s) => (s ? [{ matrix: place(s.a, s.c, s.t, s.ground), colour }] : [])) : [];
  const windows = slots.flatMap((s, si) => {
    const floors = Math.max(1, Math.round((b.top - s.ground - 0.45) / LEVEL));
    return Array.from({ length: floors }, (_, f) => f).flatMap((f) => {
      const skip = (f === 0 && si === doorSlot) || hash(b.id * 31 + si * 7 + f) < 0.25;
      return skip ? [] : [{ matrix: place(s.a, s.c, s.t, s.ground + f * LEVEL + 1.65), colour }];
    });
  });
  return { windows, doors };
};

/** A Blender model at every opening: one instanced mesh per material; only shutters take the
 * house's colour. */
const instancedParts = (parts: Parts, material: (name: string) => THREE.Material, items: readonly Opening[]): THREE.InstancedMesh[] =>
  [...parts].map(([name, geometry]) => {
    const mesh = new THREE.InstancedMesh(geometry, material(name), Math.max(1, items.length));
    const white = new THREE.Color(1, 1, 1);
    items.forEach((it, i) => {
      mesh.setMatrixAt(i, it.matrix);
      mesh.setColorAt(i, name.startsWith("Shutter") ? it.colour : white);
    });
    mesh.count = items.length;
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

export const buildTown = (world: WorldData, models: Models): Town => {
  const group = new THREE.Group();
  const cells = decodeTerrain(world.terrain);
  const height = heightField(world.elevation);

  const ground = groundMesh(world.terrain, cells, height);
  const whitewash = plaster();
  const wallMat = surfaceMaterial(whitewash, { roughness: 0.92, bumpScale: 2 });
  const domeBlue = new THREE.MeshStandardMaterial({ color: 0x2a5ea8, roughness: 0.55 });
  const domeWhite = surfaceMaterial(whitewash, { roughness: 0.9 });
  const concrete = new THREE.MeshStandardMaterial({ color: 0xb8b4aa, roughness: 0.95 });

  // House bodies come from Blender with ambient occlusion baked into the vertex colours; the
  // materials here (by the names Blender gave them) multiply by it.
  const ao = { vertexColors: true } as const;
  const bodyMaterials: Readonly<Record<string, THREE.Material>> = {
    Plaster: surfaceMaterial(whitewash, { ...ao, roughness: 0.92, bumpScale: 2 }),
    // The foot of the wall: splashed and re-limed, a shade greyer.
    PlasterBase: surfaceMaterial(whitewash, { ...ao, roughness: 0.95, bumpScale: 2.5, color: 0xdcd8cf }),
    // A roof's only vertices sit against its parapet, so baked AO would grey the whole deck;
    // the screen-space pass (post.ts) shades the parapet's foot instead.
    Roof: surfaceMaterial(whitewash, { roughness: 0.95, color: 0xecebe6 }),
    Stone: surfaceMaterial(masonry(), { ...ao, roughness: 0.9, bumpScale: 3 }),
    // Solar water heaters on the roofs: dark glass panel, pale tank, painted frame.
    Reveal: new THREE.MeshStandardMaterial({ color: 0x16222e, roughness: 0.25, metalness: 0.2 }),
    Marble: new THREE.MeshStandardMaterial({ color: 0xd4d7d9, roughness: 0.45, metalness: 0.3 }),
    Trim: new THREE.MeshStandardMaterial({ ...ao, color: 0xe9e7e0, roughness: 0.85 }),
  };
  const solids = models.houses.map((m) => {
    m.material = bodyMaterials[m.name] ?? bodyMaterials["Plaster"] ?? wallMat;
    m.castShadow = true;
    m.receiveShadow = true;
    return m;
  });

  const houses = world.buildings.filter((b) => b.kind !== "Windmill");
  const allOpenings = houses.filter((b) => b.kind === "House").map((b) => openings(b, height));
  const propMaterials: Readonly<Record<string, THREE.Material>> = {
    Trim: new THREE.MeshStandardMaterial({ color: 0xf3f1ea, roughness: 0.85 }),
    Marble: new THREE.MeshStandardMaterial({ color: 0xe4e2dc, roughness: 0.45 }),
    Reveal: new THREE.MeshStandardMaterial({ color: 0x1c1b1a, roughness: 0.9 }),
    Shutter: new THREE.MeshStandardMaterial({ map: shutters(), roughness: 0.6 }),
  };
  const propMaterial = (name: string): THREE.Material =>
    propMaterials[name.startsWith("Shutter") ? "Shutter" : name] ?? propMaterials["Trim"] ?? wallMat;
  const windows = instancedParts(models.window, propMaterial, allOpenings.flatMap((o) => o.windows));
  const doors = instancedParts(models.door, propMaterial, allOpenings.flatMap((o) => o.doors));

  const domes = world.buildings
    .filter((b) => b.kind === "Church")
    // Most domes are painted blue; about one in five is left white, more often on the big churches.
    .map((b) => dome(b, hash(b.id * 7 + 3) < (area(b.footprint) < 150 ? 0.12 : 0.35) ? domeWhite : domeBlue));

  const mills = world.buildings.filter((b) => b.kind === "Windmill").map((b) => windmill(b, wallMat, height));

  const piers = world.piers.flatMap((p) => {
    const g = pierGeometry(p);
    if (!g) return [];
    const m = new THREE.Mesh(g, concrete);
    m.receiveShadow = true;
    m.castShadow = true;
    return [m];
  });

  group.add(ground, vegetation(world.terrain, cells, height, world.trees, models.trees), streets(world.paths, height), shore(world.terrain, cells, height, world.piers, world.seawalls), seafront(world.paths, height), businesses(world.places, height), ...solids, ...windows, ...doors, ...domes, ...piers, ...mills.map((m) => m.object));

  return {
    group,
    solids: [...solids, ...mills.map((m) => m.object)],
    animate: (time) => mills.forEach((m) => void (m.sails.rotation.z = -time * 0.35)),
    ground: height,
  };
};
