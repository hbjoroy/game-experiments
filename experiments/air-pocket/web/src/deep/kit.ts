// Small helpers for building the 3D caverns: coordinates, textures and batched geometry.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { clamp, noise3 } from "./kit-math";

export * from "./kit-math";

export const TILE = 8;
/** Of the caverns that fit on one screen. */
export const COLS = 32;
export const ROWS = 16;

// One world unit is one tile. The floor of the cavern is y = 0, its middle x = 0 (a round cavern has no
// middle, there it is column 16), and z runs from the front (0) into the screen (negative).
export const worldX = (px: number): number => px / TILE - COLS / 2;
export const worldY = (py: number): number => ROWS - 1 - py / TILE;
export const worldZ = (depth: number): number => -depth / TILE;

// ── Textures ────────────────────────────────────────────────────────────────

export const paint = (w: number, h: number, draw: (c: CanvasRenderingContext2D) => void, color = true): T.CanvasTexture => {
  const surface = document.createElement("canvas");
  surface.width = w;
  surface.height = h;
  const c = surface.getContext("2d");
  if (!c) throw new Error("2D canvas unavailable");
  draw(c);
  const map = new T.CanvasTexture(surface);
  if (color) map.colorSpace = T.SRGBColorSpace;
  map.wrapS = map.wrapT = T.RepeatWrapping;
  map.anisotropy = 8;
  return map;
};

// ── Geometry ────────────────────────────────────────────────────────────────

/** Texture coordinates from position, so a texture keeps its size on parts of any size. */
const planarUv = (g: T.BufferGeometry, scale: number): T.BufferGeometry => {
  const p = g.getAttribute("position");
  const n = g.getAttribute("normal");
  const uv = new Float32Array(p.count * 2);
  for (let i = 0; i < p.count; i++) {
    const [ax, ay, az] = [Math.abs(n.getX(i)), Math.abs(n.getY(i)), Math.abs(n.getZ(i))];
    const flat = ay >= ax && ay >= az;
    const side = ax > az;
    uv[i * 2] = (side && !flat ? p.getZ(i) : p.getX(i)) * scale;
    uv[i * 2 + 1] = (flat ? p.getZ(i) : p.getY(i)) * scale;
  }
  g.setAttribute("uv", new T.BufferAttribute(uv, 2));
  return g;
};

/** Separate triangles, for hard edges and for merging. */
export const loose = (g: T.BufferGeometry): T.BufferGeometry => (g.index ? g.toNonIndexed() : g.clone());

type Turn = { readonly rx?: number; readonly ry?: number; readonly rz?: number };

/** Collects still parts and turns them into one mesh per material: few draw calls, any number of parts. */
export const createBatch = () => {
  const parts = new Map<T.Material, T.BufferGeometry[]>();
  const add = (material: T.Material, shape: T.BufferGeometry, x: number, y: number, z: number, turn: Turn = {}, uvScale = 1): void => {
    const g = loose(shape);
    const { rx = 0, ry = 0, rz = 0 } = turn;
    g.applyMatrix4(new T.Matrix4().makeRotationFromEuler(new T.Euler(rx, ry, rz)).setPosition(x, y, z));
    Object.keys(g.attributes)
      .filter((name) => !["position", "normal"].includes(name))
      .forEach((name) => g.deleteAttribute(name));
    parts.set(material, [...(parts.get(material) ?? []), planarUv(g, uvScale)]);
  };
  return {
    add,
    /** A box by its extents. */
    box: (m: T.Material, x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, uvScale = 1): void =>
      add(m, new T.BoxGeometry(x1 - x0, y1 - y0, z1 - z0), (x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2, {}, uvScale),
    /** A round bar between two points. */
    bar: (m: T.Material, a: T.Vector3Tuple, b: T.Vector3Tuple, r: number, sides = 8): void => {
      const from = new T.Vector3(...a);
      const span = new T.Vector3(...b).sub(from);
      const g = new T.CylinderGeometry(r, r, span.length(), sides);
      g.applyQuaternion(new T.Quaternion().setFromUnitVectors(new T.Vector3(0, 1, 0), span.clone().normalize()));
      const mid = from.addScaledVector(span, 0.5);
      add(m, g, mid.x, mid.y, mid.z);
    },
    /** What has been collected for each material, for those who put it up themselves. */
    merged: (): readonly (readonly [T.Material, T.BufferGeometry])[] => [...parts].map(([material, geometries]) => [material, mergeGeometries(geometries)] as const),
    build: (parent: T.Object3D): void =>
      parts.forEach((geometries, material) => {
        const mesh = new T.Mesh(mergeGeometries(geometries), material);
        mesh.castShadow = mesh.receiveShadow = true;
        parent.add(mesh);
      }),
  };
};
export type Batch = ReturnType<typeof createBatch>;

export type Bump = (x: number, y: number, z: number, seed: number) => number;
const bumpy: Bump = (x, y, z, seed) => noise3(x * 1.3 + seed, y * 1.3 - seed, z * 1.3 + 2 * seed);
/** Rough rock filling a box. Its top stays level, because someone may stand on it. */
export const rockGeometry = (
  [x0, x1]: readonly [number, number],
  [y0, y1]: readonly [number, number],
  [z0, z1]: readonly [number, number],
  rough = 0.22,
  noise: Bump = bumpy,
): T.BufferGeometry => {
  const cells = (len: number) => clamp(Math.round(len / 0.55), 1, noise === bumpy ? 44 : 120);
  const g = new T.BoxGeometry(x1 - x0, y1 - y0, z1 - z0, cells(x1 - x0), cells(y1 - y0), cells(z1 - z0)).toNonIndexed();
  g.translate((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)];
    const bump = (k: number) => (noise(x, y, z, k) - 0.5) * 2 * rough;
    const top = y > y1 - 0.01;
    p.setXYZ(i, x + bump(3) * (top ? 0.3 : 1), top ? y : y + bump(11), z + bump(23));
  }
  g.deleteAttribute("uv");
  g.computeVertexNormals();
  return g;
};

/** Put something somewhere. */
export const add = <O extends T.Object3D>(parent: T.Object3D, o: O, x = 0, y = 0, z = 0): O => {
  o.position.set(x, y, z);
  parent.add(o);
  return o;
};
/** The same for a shape with a shadow. */
export const solid = (parent: T.Object3D, shape: T.BufferGeometry, material: T.Material, x = 0, y = 0, z = 0): T.Mesh => {
  const m = add(parent, new T.Mesh(shape, material), x, y, z);
  m.castShadow = m.receiveShadow = true;
  return m;
};
