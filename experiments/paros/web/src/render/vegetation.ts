// Plants over the land cover. Trees (Aleppo pines in the grove, olives in parks and on the hills,
// palms along the seafront road, tamarisks behind the beaches and a few surveyed big shade trees)
// are solid, so the converter
// places them and they arrive with the tile they stand in (docs/streaming.md). Phrygana bushes and
// stones (and the shrubs and bougainvillea of private gardens) are scenery you walk through: hashed from the cell index here, the same every visit, and
// built once for the whole town since they come from the terrain every device holds.

import * as THREE from "three";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CELL, TREE_KINDS, type Terrain, type Tree, type Vec2 } from "../types";
import { foliage } from "./foliage";
import type { Models, Parts } from "./models";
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
  // Private gardens: shrubs, some of them bougainvillea; the odd one in a paved courtyard.
  [CELL.Garden]: { bush: 0.14 },
  [CELL.Courtyard]: { bush: 0.015 },
};

/** Watered garden shrubs: a deeper green than the phrygana, and about one in five a bougainvillea
 * in flower (magenta). */
const gardenShrub = (k: number): THREE.Color =>
  hash(k, 42) < 0.2 ? tint(0xa8306a, 0.6, k) : hash(k, 43) < 0.5 ? tint(0x3f5f2a, 1, k) : tint(0x2f4a24, 1, k);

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
    const yard = v === CELL.Garden || v === CELL.Courtyard;
    const size = (yard ? 1.1 : 0.7) + hash(k, salt + 30) * 0.6;
    const scale = {
      bush: new THREE.Vector3(0.5 * size, 0.38 * size, 0.5 * size),
      stone: new THREE.Vector3(0.35 * size, 0.22 * size, 0.28 * size),
    }[kind];
    const colour = {
      // Thyme and sage greys, darker lentisk, and the odd bush already burnt brown by July.
      bush: yard
        ? gardenShrub(k)
        : hash(k, 40) < 0.1 ? tint(0x6e5f40, 1, k) : hash(k, 41) < 0.55 ? tint(0x56603f, 1, k) : tint(0x36442a, 1, k),
      stone: tint(0xb8b2a4, 0.3, k),
    }[kind];
    out.push({ x, y, z: height(x, y), scale, turn: hash(k, salt + 50) * Math.PI * 2, colour });
  });
  return out;
};

/** Foliage tints; they multiply the leaf textures (mid-grey), so they run about twice as bright
 * as the colour seen. */
const CROWN: Readonly<Record<Tree["kind"], number>> = {
  Pine: 0x6f9a4e,
  Olive: 0xa9b693,
  Palm: 0x98b058,
  // Tamarisk foliage is fine, scale-like and grey-green: paler than the pines.
  Tamarisk: 0x93a482,
  // Big shade trees: deep, glossy summer green, darker than the olives.
  Broadleaf: 0x6f9448,
  // The Norfolk Island pine: a dark, slightly bluish green, darker than any other tree in town.
  Araucaria: 0x4a7a44,
};

/** A number from a tree's position, to hash its variant and tint by. Its index in the chunk would
 * do as well within one load, but the position stays the same however often the tile reloads (and
 * whichever tile layout the server uses), so a tree always looks the same. */
const spot = ([x, y]: Vec2): number => (Math.round(x * 10) * 7919 + Math.round(y * 10)) % 1_000_003;

/** A tree as a plant instance; the trunk geometry has radius 1 at the ground. */
const treePlant = (height: HeightField) => (tree: Tree): Plant => {
  const [x, y] = tree.pos;
  const tall = tree.kind === "Pine" || tree.kind === "Palm" ? 0.85 + tree.size * 0.3 : tree.size;
  return {
    x,
    y,
    z: height(x, y),
    scale: new THREE.Vector3(tree.size, tall, tree.size),
    turn: tree.turn,
    colour: tint(CROWN[tree.kind], tree.kind === "Pine" ? 0.6 : tree.kind === "Araucaria" ? 0.1 : 0.4, spot(tree.pos)),
  };
};

const instancedTiles = (plants: readonly Plant[], geometry: THREE.BufferGeometry, material: THREE.Material, shadows: boolean, sink: number): THREE.InstancedMesh[] => {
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

/** Bushes and stones over the whole town's land cover. */
export const scenery = (t: Terrain, cells: Uint8Array, height: HeightField): THREE.Group => {
  const group = new THREE.Group();
  const leaves = new THREE.MeshStandardMaterial({ roughness: 0.95 });
  const rock = new THREE.MeshStandardMaterial({ roughness: 1, flatShading: true });
  group.add(
    ...detail(instancedTiles(plantsOf(t, cells, height, "bush"), blob(5, 1, 0.3), leaves, false, 0.25)),
    ...detail(instancedTiles(plantsOf(t, cells, height, "stone"), blob(9, 0, 0.5), rock, false, 0.4)),
  );
  return group;
};

/** Plants one tile's trees. The meshes share the tree geometries and materials, so releasing a
 * tile only has to free its instance buffers (`InstancedMesh.dispose`). */
export type Planter = (trees: readonly Tree[]) => readonly THREE.InstancedMesh[];

/** Creates the tree materials once; the returned planter is called per tile. */
export const planter = (models: Models["trees"], height: HeightField): Planter => {
  // Blender trees (blender_trees.py): bark tubes and leaf cards cut out by the foliage textures.
  // Vertex colours darken the inside of each crown; instance colours tint each tree.
  const shaded = { vertexColors: true } as const;
  const bark = new THREE.MeshStandardMaterial({ ...shaded, color: 0x6a5644, roughness: 1 });
  const palmBark = new THREE.MeshStandardMaterial({ ...shaded, color: 0x9a8a70, roughness: 1 });
  const textures = foliage();
  const card = (map: THREE.Texture): THREE.Material =>
    new THREE.MeshStandardMaterial({ ...shaded, map, alphaTest: 0.45, side: THREE.DoubleSide, roughness: 0.85 });
  const cards: Readonly<Record<Tree["kind"], THREE.Material>> = {
    Pine: card(textures.Pine),
    Olive: card(textures.Olive),
    Palm: card(textures.Palm),
    Tamarisk: card(textures.Tamarisk),
    Broadleaf: card(textures.Broadleaf),
    Araucaria: card(textures.Araucaria),
  };
  const material = (kind: Tree["kind"], part: string): THREE.Material =>
    part === "Bark" ? bark : part === "PalmBark" ? palmBark : cards[kind];
  const plant = treePlant(height);
  const white = new THREE.Color(1, 1, 1);

  return (trees) =>
    TREE_KINDS.flatMap((kind) => {
      const variants: readonly Parts[] = models[kind];
      const plants = trees.filter((tr) => tr.kind === kind);
      return variants.flatMap((parts, v) => {
        const mine = plants.filter((tr) => Math.floor(hash(spot(tr.pos), 61) * variants.length) === v).map(plant);
        return mine.length === 0
          ? []
          : [...parts].flatMap(([part, geometry]) => {
              const foliagePart = part === "Leaves" || part === "Frond";
              const placed = foliagePart ? mine : mine.map((p) => ({ ...p, colour: white }));
              return instancedTiles(placed, geometry, material(kind, part), true, 0);
            });
      });
    });
};
