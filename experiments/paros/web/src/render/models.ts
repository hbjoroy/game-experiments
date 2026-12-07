// Models built in Blender by assets/scripts/blender_town.py: the house bodies (rounded corners,
// parapet lips, chimneys, baked ambient occlusion in the vertex colours) and one window and one
// door, which the town instances at every slot. Loaded once, before the town is built.

import * as THREE from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import townUrl from "../../../assets/export/models/town.glb?url";
import propsUrl from "../../../assets/export/models/props.glb?url";
import treesUrl from "../../../assets/export/models/trees.glb?url";
import type { Tree } from "../types";

/** A model's meshes by material name (glTF splits a mesh into one primitive per material). */
export type Parts = ReadonlyMap<string, THREE.BufferGeometry>;

export type Models = {
  /** House bodies: meshes whose materials are named Plaster, PlasterBase, Roof or Stone. */
  readonly houses: readonly THREE.Mesh[];
  readonly window: Parts;
  readonly door: Parts;
  /** Variants of each tree species (blender_trees.py): parts Bark, Leaves, PalmBark, Frond. */
  readonly trees: Readonly<Record<Tree["kind"], readonly Parts[]>>;
};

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
const parts = (root: THREE.Object3D, name: string): Parts => {
  const node = root.getObjectByName(name);
  if (!node) throw new Error(`no ${name} in the models`);
  node.updateMatrixWorld(true);
  return new Map(meshesOf(node).map((m) => [materialName(m), placed(m.geometry, m.matrixWorld)] as const));
};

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

export const loadModels = async (): Promise<Models> => {
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const [town, props, trees] = await Promise.all([loader.loadAsync(townUrl), loader.loadAsync(propsUrl), loader.loadAsync(treesUrl)]);
  town.scene.updateMatrixWorld(true);
  const houses = meshesOf(town.scene).map((m) => {
    // Bake each primitive's node transform into its geometry so the mesh can live at the origin.
    const mesh = new THREE.Mesh(wallUvs(placed(m.geometry, m.matrixWorld)), m.material);
    mesh.name = materialName(m);
    return mesh;
  });
  const variants = (kind: Tree["kind"]): Parts[] => Array.from({ length: VARIANTS }, (_, v) => parts(trees.scene, `${kind}${v}`));
  return {
    houses,
    window: parts(props.scene, "Window"),
    door: parts(props.scene, "Door"),
    trees: { Pine: variants("Pine"), Olive: variants("Olive"), Palm: variants("Palm"), Tamarisk: variants("Tamarisk") },
  };
};
