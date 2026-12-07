// Plants over the land cover. Trees (Aleppo pines in the grove, olives in parks and on the hills,
// palms along the seafront road and tamarisks behind the beaches) are solid, so the converter
// places them and they come from world.json. Phrygana bushes and
// stones are scenery you walk through: hashed from the cell index here, the same every visit.

import * as THREE from "three";
import { mergeGeometries, mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CELL, type Terrain, type Tree } from "../types";
import type { HeightField } from "./terrain";

type Plant = {
  readonly x: number;
  readonly y: number;
  readonly z: number;
  readonly scale: THREE.Vector3;
  readonly turn: number;
  readonly colour: THREE.Color;
};

type Kind = "bush" | "stone";

/** Chance per 2 m cell of each plant, by cover. */
const DENSITY: Readonly<Record<number, Partial<Record<Kind, number>>>> = {
  [CELL.Scrub]: { bush: 0.2, stone: 0.025 },
  [CELL.Grass]: { bush: 0.025 },
  [CELL.Wood]: { bush: 0.05 },
};

/** Instanced meshes are split into tiles this big so the camera culls what it cannot see. */
const TILE = 128;

const hash = (n: number, salt: number): number => {
  const h = Math.sin(n * 12.9898 + salt * 78.233) * 43758.5453;
  return h - Math.floor(h);
};

/** A lumpy blob: an icosphere with hashed vertex jitter, flattened at the bottom. */
const blob = (seed: number, detail: number, roughness = 0.4): THREE.BufferGeometry => {
  // Merge the icosphere's duplicated vertices first, so jitter keeps the surface closed.
  const g = mergeVertices(new THREE.IcosahedronGeometry(1, detail).deleteAttribute("normal").deleteAttribute("uv"));
  const p = g.attributes["position"];
  if (!p) return g;
  for (let i = 0; i < p.count; i++) {
    const k = 1 - roughness / 2 + hash(i * 7 + seed, 3) * roughness;
    p.setXYZ(i, p.getX(i) * k, Math.max(-0.35, p.getY(i)) * k, p.getZ(i) * k);
  }
  g.computeVertexNormals();
  return g;
};

/** A tree: a leaning trunk and a few crown blobs. Returned as (trunk, crown) geometries. */
/** `trunkRadius` matches core's collision circle per unit of tree size (see the converter). */
const tree = (crowns: readonly (readonly [number, number, number, number])[], trunkHeight: number, trunkRadius: number, lean: number) => {
  const trunk = new THREE.CylinderGeometry(trunkRadius * 0.55, trunkRadius, trunkHeight, 7, 1);
  trunk.translate(0, trunkHeight / 2, 0);
  trunk.applyMatrix4(new THREE.Matrix4().makeShear(0, 0, lean, 0, 0, 0));
  const crown = mergeGeometries(
    crowns.map(([x, y, z, r], i) => blob(i * 13, 2, 0.35).scale(r, r * 0.55, r).translate(x + y * lean, y, z)),
  );
  return { trunk, crown: crown ?? new THREE.BufferGeometry() };
};

/** A palm: a slightly curving, tapering trunk and a head of arching fronds. Trunk radius 1 at
 * the ground per `trunkRadius`, like the other trees. */
const palm = (height: number, trunkRadius: number) => {
  const bend = 0.6;
  const trunk = new THREE.CylinderGeometry(trunkRadius * 0.75, trunkRadius, height, 8, 8);
  trunk.translate(0, height / 2, 0);
  const tp = trunk.attributes["position"];
  if (tp) {
    for (let i = 0; i < tp.count; i++) {
      const f = tp.getY(i) / height;
      // Gentle curve plus the swollen base and the knobbly leaf-scar rings of a date palm.
      const ring = 1 + 0.06 * Math.sin(tp.getY(i) * 9);
      tp.setXYZ(i, tp.getX(i) * ring + bend * f * f, tp.getY(i), tp.getZ(i) * ring);
    }
  }
  trunk.computeVertexNormals();
  const top = new THREE.Vector3(bend, height, 0);
  const fronds = Array.from({ length: 14 }, (_, i) => {
    const angle = (i / 14) * Math.PI * 2 + hash(i, 4) * 0.4;
    const length = 2.6 + hash(i, 5) * 0.9;
    // Upper fronds rise, lower ones droop: alternate a little.
    const rise = 0.5 + (i % 3) * 0.25 - hash(i, 6) * 0.2;
    const along = new THREE.Vector3(Math.cos(angle), 0, Math.sin(angle));
    const across = new THREE.Vector3(-Math.sin(angle), 0, Math.cos(angle));
    const steps = 6;
    const spine = Array.from({ length: steps + 1 }, (_, k) => {
      const s = (k / steps) * length;
      return top.clone().addScaledVector(along, s * 0.92).add(new THREE.Vector3(0, s * rise - 0.32 * s * s / length * 1.6, 0));
    });
    // Each frond: a strip with a raised midrib (three vertices across), widest a third along.
    const positions = spine.flatMap((p, k) => {
      const w = 0.42 * Math.sin(Math.PI * Math.min(1, (k / steps) * 1.15)) + 0.04;
      const l = p.clone().addScaledVector(across, w).add(new THREE.Vector3(0, -0.12, 0));
      const r = p.clone().addScaledVector(across, -w).add(new THREE.Vector3(0, -0.12, 0));
      return [l.x, l.y, l.z, p.x, p.y, p.z, r.x, r.y, r.z];
    });
    const index = Array.from({ length: steps }, (_, k) => {
      const a = k * 3;
      const b = a + 3;
      return [a, b, a + 1, a + 1, b, b + 1, a + 1, b + 1, a + 2, a + 2, b + 1, b + 2];
    }).flat();
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
    g.setIndex(index);
    return g;
  });
  const head = blob(3, 1, 0.3).scale(0.45, 0.5, 0.45).translate(top.x, top.y, top.z);
  const crown = mergeGeometries([...fronds, head.deleteAttribute("normal")]) ?? new THREE.BufferGeometry();
  crown.computeVertexNormals();
  return { trunk, crown };
};

const tint = (base: number, spread: number, k: number): THREE.Color => {
  const c = new THREE.Color(base);
  const hsl = { h: 0, s: 0, l: 0 };
  c.getHSL(hsl);
  return c.setHSL(hsl.h + (hash(k, 9) - 0.5) * spread * 0.1, hsl.s, hsl.l * (0.8 + hash(k, 10) * 0.4));
};

const plantsOf = (t: Terrain, cells: Uint8Array, height: HeightField, kind: Kind): Plant[] => {
  const salt = { bush: 1, stone: 2 }[kind];
  // Hot loop over every cell: accumulate into a local array.
  const out: Plant[] = [];
  cells.forEach((v, k) => {
    const chance = DENSITY[v]?.[kind] ?? 0;
    if (chance === 0 || hash(k, salt) >= chance) return;
    const x = t.origin[0] + ((k % t.cols) + hash(k, salt + 10)) * t.cell;
    const y = t.origin[1] + (Math.floor(k / t.cols) + hash(k, salt + 20)) * t.cell;
    const size = 0.7 + hash(k, salt + 30) * 0.6;
    const scale = {
      bush: new THREE.Vector3(0.5 * size, 0.38 * size, 0.5 * size),
      stone: new THREE.Vector3(0.35 * size, 0.22 * size, 0.28 * size),
    }[kind];
    const colour = {
      // Thyme and sage greys, darker lentisk, and the odd bush already burnt brown by July.
      bush: hash(k, 40) < 0.1 ? tint(0x6e5f40, 1, k) : hash(k, 41) < 0.55 ? tint(0x56603f, 1, k) : tint(0x36442a, 1, k),
      stone: tint(0xb8b2a4, 0.3, k),
    }[kind];
    out.push({ x, y, z: height(x, y), scale, turn: hash(k, salt + 50) * Math.PI * 2, colour });
  });
  return out;
};

const CROWN: Readonly<Record<Tree["kind"], number>> = {
  Pine: 0x3d5a2c,
  Olive: 0x7d8a66,
  Palm: 0x5f7a32,
  // Tamarisk foliage is fine, scale-like and grey-green: paler than the pines.
  Tamarisk: 0x84957a,
};

/** A tree from world.json as a plant instance; the trunk geometry has radius 1 at the ground. */
const treePlant = (height: HeightField) => (tree: Tree, k: number): Plant => {
  const [x, y] = tree.pos;
  const tall = tree.kind === "Pine" || tree.kind === "Palm" ? 0.85 + tree.size * 0.3 : tree.size;
  return {
    x,
    y,
    z: height(x, y),
    scale: new THREE.Vector3(tree.size, tall, tree.size),
    turn: tree.turn,
    colour: tint(CROWN[tree.kind], tree.kind === "Pine" ? 0.6 : 0.4, k),
  };
};

const instancedTiles = (plants: readonly Plant[], geometry: THREE.BufferGeometry, material: THREE.Material, shadows: boolean, sink: number): THREE.Object3D[] => {
  const tiles = new Map<string, Plant[]>();
  plants.forEach((p) => {
    const key = `${Math.floor(p.x / TILE)},${Math.floor(p.y / TILE)}`;
    const tile = tiles.get(key);
    if (tile) tile.push(p);
    else tiles.set(key, [p]);
  });
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const up = new THREE.Vector3(0, 1, 0);
  return [...tiles.values()].map((group) => {
    const mesh = new THREE.InstancedMesh(geometry, material, group.length);
    group.forEach((p, i) => {
      m.compose(new THREE.Vector3(p.x, p.z - sink * p.scale.y, -p.y), q.setFromAxisAngle(up, p.turn), p.scale);
      mesh.setMatrixAt(i, m);
      mesh.setColorAt(i, p.colour);
    });
    mesh.castShadow = shadows;
    mesh.receiveShadow = true;
    mesh.computeBoundingSphere();
    return mesh;
  });
};

/** Layer for small scenery (bushes, stones): drawn by the main camera only, so the sea's reflection
 * and the shadow pass skip thousands of instances nobody would notice there. */
export const DETAIL_LAYER = 1;

const detail = (objects: readonly THREE.Object3D[]): THREE.Object3D[] =>
  objects.map((o) => {
    o.layers.set(DETAIL_LAYER);
    return o;
  });

export const vegetation = (t: Terrain, cells: Uint8Array, height: HeightField, trees: readonly Tree[]): THREE.Group => {
  const group = new THREE.Group();
  const leaves = new THREE.MeshStandardMaterial({ roughness: 0.95 });
  const rock = new THREE.MeshStandardMaterial({ roughness: 1, flatShading: true });
  const bark = new THREE.MeshStandardMaterial({ color: 0x5a4636, roughness: 1 });

  // Aleppo pine: a tall bare trunk and a broad, uneven umbrella crown.
  const pine = tree(
    [
      [0, 6.2, 0, 2.6],
      [1.4, 5.6, 0.6, 1.8],
      [-1.2, 5.8, -0.8, 1.9],
      [0.3, 7.0, -0.4, 1.6],
    ],
    6.4,
    0.22,
    0.12,
  );
  // Olive: short gnarled trunk, wide silvery crown.
  const olive = tree(
    [
      [0, 2.7, 0, 1.9],
      [0.9, 2.4, 0.5, 1.3],
      [-0.8, 2.5, -0.4, 1.4],
    ],
    2.2,
    0.26,
    0.25,
  );

  // Tamarisk: two or three low, leaning stems under a loose, drooping crown of small feathery
  // clumps, the lowest hanging almost to the sand.
  const tamariskTree = tree(
    Array.from({ length: 11 }, (_, i): readonly [number, number, number, number] => {
      const a = i * 2.4;
      const reach = i === 0 ? 0 : 0.6 + hash(i, 21) * 1.4;
      return [Math.cos(a) * reach, 3.0 - reach * 1.05 + hash(i, 22) * 0.4, Math.sin(a) * reach, 0.7 + hash(i, 23) * 0.35];
    }),
    2.1,
    0.2,
    0.45,
  );
  const stems = [0.9, -1.1].map((turn) =>
    new THREE.CylinderGeometry(0.06, 0.11, 1.9, 6, 1)
      .translate(0, 0.95, 0)
      .applyMatrix4(new THREE.Matrix4().makeShear(0, 0, 0.55, 0, 0, 0))
      .rotateY(turn),
  );
  const tamarisk = {
    trunk: mergeGeometries([tamariskTree.trunk.toNonIndexed(), ...stems.map((g) => g.toNonIndexed())]) ?? tamariskTree.trunk,
    crown: tamariskTree.crown,
  };
  const date = palm(6.8, 0.24);
  const fronds = new THREE.MeshStandardMaterial({ roughness: 0.8, side: THREE.DoubleSide });
  const palmBark = new THREE.MeshStandardMaterial({ color: 0x8a7a62, roughness: 1 });

  const plant = treePlant(height);
  const ofKind = (kind: Tree["kind"]) => trees.filter((tr) => tr.kind === kind).map(plant);
  const pines = ofKind("Pine");
  const olives = ofKind("Olive");
  const palms = ofKind("Palm");
  const tamarisks = ofKind("Tamarisk");
  const trunks = (plants: readonly Plant[]) => plants.map((p) => ({ ...p, colour: new THREE.Color(1, 1, 1) }));
  group.add(
    ...detail(instancedTiles(plantsOf(t, cells, height, "bush"), blob(5, 1, 0.3), leaves, false, 0.25)),
    ...detail(instancedTiles(plantsOf(t, cells, height, "stone"), blob(9, 0, 0.5), rock, false, 0.4)),
    ...instancedTiles(trunks(pines), pine.trunk, bark, true, 0),
    ...instancedTiles(pines, pine.crown, leaves, true, 0),
    ...instancedTiles(trunks(olives), olive.trunk, bark, true, 0),
    ...instancedTiles(olives, olive.crown, leaves, true, 0),
    ...instancedTiles(trunks(palms), date.trunk, palmBark, true, 0),
    ...instancedTiles(palms, date.crown, fronds, true, 0),
    ...instancedTiles(trunks(tamarisks), tamarisk.trunk, bark, true, 0),
    ...instancedTiles(tamarisks, tamarisk.crown, leaves, true, 0),
  );
  return group;
};
