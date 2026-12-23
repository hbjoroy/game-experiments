// Models built in Blender by assets/scripts/blender_town.py. Loaded once, before the town is built:
// one window and one door (instanced at every slot), the tree variants, the parked vehicles
// (blender_vehicles.py), and the low-detail town
// (far.glb, one node per tile). Parsed per tile as it streams in: that tile's house bodies (rounded
// corners, parapet lips, chimneys, baked ambient occlusion in the vertex colours).

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import propsUrl from "../../../assets/export/models/props.glb?url";
import treesUrl from "../../../assets/export/models/trees.glb?url";
import vehiclesUrl from "../../../assets/export/models/vehicles.glb?url";
import boatsUrl from "../../../assets/export/models/boats.glb?url";
import homeUrl from "../../../assets/export/models/home.glb?url";
import type { BoatKind, Tree } from "../types";

/** A model's meshes by material name (glTF splits a mesh into one primitive per material). */
export type Parts = ReadonlyMap<string, THREE.BufferGeometry>;

export type Models = {
  readonly window: Parts;
  readonly door: Parts;
  /** Variants of each tree kind (blender_trees.py): parts Bark, Leaves, PalmBark, Frond. */
  readonly trees: Readonly<Record<Tree["kind"], readonly Parts[]>>;
  /** The low-detail town by tile key ("<i>_<j>"): parts Plaster and Roof, in world coordinates. */
  readonly far: ReadonlyMap<string, Parts>;
  /** Parked vehicles (blender_vehicles.py), front along +x, origin at the ground centre: parts
   * Body, Glass, Tyre, Trim, Light, TailLight, Rim. */
  readonly vehicles: Readonly<Record<VehicleModel, Parts>>;
  /** Boats (blender_boats.py), bow along +x, origin midships on the waterline: parts Hull, Band,
   * Antifoul, Deck, Cabin, Glass, Trim, Wood, Canvas, Tube; and the Cradle (part Steel, Wood) a
   * hauled-out boat stands on. */
  readonly boats: Readonly<Record<BoatKind | "Cradle", Parts>>;
  /** The inside of the home (blender_home.py), in world coordinates: parts Wall, Matte, Satin,
   * Door, Terrazzo, FloorTile, Cloth, Metal, Glass; and the bed clothes over the sleeping player
   * (part Cloth). */
  readonly home: { readonly rooms: Parts; readonly cover: Parts };
};

export type VehicleModel = "Hatchback" | "Saloon" | "Van" | "Scooter";

const VARIANTS = 3;

const meshesOf = (root: THREE.Object3D): THREE.Mesh[] => {
  const out: THREE.Mesh[] = [];
  root.traverse((o) => {
    if (o instanceof THREE.Mesh) out.push(o);
  });
  return out;
};

const materialName = (m: THREE.Mesh): string => (Array.isArray(m.material) ? "" : m.material.name);

/** A copy of the geometry with the transform applied. Positions arrive quantised (normalised
 * 16-bit integers that the node's matrix scales back to metres), so they are widened to floats
 * first; transforming them in place would clamp every vertex to the unit cube. */
const placed = (geometry: THREE.BufferGeometry, matrix: THREE.Matrix4): THREE.BufferGeometry => {
  const g = geometry.clone();
  const p = g.getAttribute("position");
  const floats = Float32Array.from({ length: p.count * p.itemSize }, (_, i) => p.getComponent(Math.floor(i / p.itemSize), i % p.itemSize));
  g.setAttribute("position", new THREE.BufferAttribute(floats, p.itemSize));
  return g.applyMatrix4(matrix);
};

/** Geometries of the named node's primitives, in the node's own frame. */
export const parts = (root: THREE.Object3D, name: string): Parts => {
  const node = root.getObjectByName(name);
  if (!node) throw new Error(`no ${name} in the models`);
  node.updateMatrixWorld(true);
  return new Map(meshesOf(node).map((m) => [materialName(m), placed(m.geometry, m.matrixWorld)] as const));
};

export const homeParts = (scene: THREE.Object3D): Models["home"] => ({ rooms: parts(scene, "home"), cover: parts(scene, "cover") });

/** Texture coordinates for a house body, 3 m to a tile: roofs are mapped from above, walls along
 * whichever horizontal axis they face across. Computed here rather than shipped in the .glb, which
 * keeps the file a third smaller. */
const wallUvs = (g: THREE.BufferGeometry): THREE.BufferGeometry => {
  const p = g.getAttribute("position");
  const n = g.getAttribute("normal");
  const uv = Float32Array.from({ length: p.count * 2 }, (_, k) => {
    const i = k >> 1;
    const [nx, ny, nz] = [Math.abs(n.getX(i)), Math.abs(n.getY(i)), Math.abs(n.getZ(i))];
    const along = ny > 0.6 ? p.getX(i) : nx > nz ? p.getZ(i) : p.getX(i);
    const up = ny > 0.6 ? p.getZ(i) : p.getY(i);
    return (k & 1 ? up : along) / 3;
  });
  g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
  return g;
};

// One loader for everything: it holds no per-file state, and the meshopt decoder it carries is
// worth setting up only once.
const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);

/** Each primitive under `root`, by material name, with its node transform baked in (so the mesh
 * can live at the origin) and wall texture coordinates. */
const bodies = (root: THREE.Object3D): Parts => {
  root.updateMatrixWorld(true);
  return new Map(meshesOf(root).map((m) => [materialName(m), wallUvs(placed(m.geometry, m.matrixWorld))] as const));
};

/** A tile's house bodies from its `c_<i>_<j>.glb`: geometries by material name (Plaster,
 * PlasterBase, Roof, Stone, Trim, Marble, Reveal) in world coordinates. The caller owns them. */
export const parseBodies = async (glb: ArrayBuffer): Promise<Parts> => bodies((await loader.parseAsync(glb, "")).scene);

/** `far` is the content of far.glb, fetched from the world server with the rest of the base
 * (a promise, so the bundled models load meanwhile). */
export const loadModels = async (far: Promise<ArrayBuffer>): Promise<Models> => {
  const [props, trees, vehicles, boats, home, town] = await Promise.all([
    loader.loadAsync(propsUrl),
    loader.loadAsync(treesUrl),
    loader.loadAsync(vehiclesUrl),
    loader.loadAsync(boatsUrl),
    loader.loadAsync(homeUrl),
    far.then((b) => loader.parseAsync(b, "")),
  ]);
  const variants = (kind: Tree["kind"], count = VARIANTS): Parts[] => Array.from({ length: count }, (_, v) => parts(trees.scene, `${kind}${v}`));
  const farTiles = town.scene.children.flatMap((node) => {
    const key = /^far_(-?\d+_-?\d+)$/.exec(node.name)?.[1];
    return key ? [[key, bodies(node)] as const] : [];
  });
  return {
    window: parts(props.scene, "Window"),
    door: parts(props.scene, "Door"),
    trees: {
      Pine: variants("Pine"),
      Olive: variants("Olive"),
      Palm: variants("Palm"),
      Tamarisk: variants("Tamarisk"),
      Broadleaf: variants("Broadleaf"),
      // One landmark tree: one variant (blender_trees.py VARIANTS_OF).
      Araucaria: variants("Araucaria", 1),
    },
    far: new Map(farTiles),
    vehicles: {
      Hatchback: parts(vehicles.scene, "Hatchback"),
      Saloon: parts(vehicles.scene, "Saloon"),
      Van: parts(vehicles.scene, "Van"),
      Scooter: parts(vehicles.scene, "Scooter"),
    },
    boats: {
      Varka: parts(boats.scene, "Varka"),
      Caique: parts(boats.scene, "Caique"),
      Rib: parts(boats.scene, "Rib"),
      Yacht: parts(boats.scene, "Yacht"),
      Cruiser: parts(boats.scene, "Cruiser"),
      Cradle: parts(boats.scene, "Cradle"),
    },
    home: homeParts(home.scene),
  };
};
