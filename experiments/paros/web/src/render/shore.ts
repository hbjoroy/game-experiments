// The shoreline: Parikia's seafront road is held by a bank of pale marble boulders (riprap), seen in
// Commons photos of Akti Poseidonos. Boulders line every stretch where land meets open sea, except
// beaches, the piers themselves, and the harbour front, where the edge is a low quay wall of rough
// stone under a white marble cap (photos north of the ferry quay); the converter lists those
// stretches as `seawalls`.

import * as THREE from "three";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CELL, SEA_LEVEL, type Pier, type Terrain, type Vec2 } from "../types";
import type { HeightField } from "./terrain";
import { masonry } from "./textures";

const QUAY_REACH = 30;

const hash = (n: number, salt: number): number => {
  const h = Math.sin(n * 91.345 + salt * 47.853) * 43758.5453;
  return h - Math.floor(h);
};

const boulderGeometry = (): THREE.BufferGeometry => {
  // An angular quarried block: a low-detail icosahedron, jittered, flat-shaded.
  const g = mergeVertices(new THREE.IcosahedronGeometry(1, 1).deleteAttribute("normal").deleteAttribute("uv"));
  const p = g.attributes["position"];
  if (p) {
    for (let i = 0; i < p.count; i++) {
      const k = 0.82 + hash(i, 1) * 0.36;
      p.setXYZ(i, p.getX(i) * k, p.getY(i) * k * 0.75, p.getZ(i) * k);
    }
  }
  // Flat normals: the material shades flat anyway, but the GTAO normal pass reads them.
  const flat = g.toNonIndexed();
  flat.computeVertexNormals();
  return flat;
};

const pierPoints = (piers: readonly Pier[]): Vec2[] =>
  piers.flatMap((p) => (p.shape.kind === "Area" ? p.shape.polygon : p.shape.points));

const WALL_FOOT = SEA_LEVEL - 0.6;
const WALL_ABOVE = 0.15; // the cap stands this far above the promenade
const WALL_THICK = 0.6;
const CAP_OVERHANG = 0.05;

/** Quay walls along polylines (water on the right of each, as the rules read them): one oriented
 * block per segment, stone below a marble cap, its water face on the line itself, where the ground
 * mesh ends the paving and the rules end the land. */
const quayWalls = (walls: readonly (readonly Vec2[])[], height: HeightField): THREE.Object3D[] => {
  const blocks = walls.flatMap((line) =>
    line.slice(1).map((b, i) => {
      const a = line[i] ?? b;
      const mid: Vec2 = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      const len = Math.hypot(b[0] - a[0], b[1] - a[1]);
      // Left of a→b is the land.
      const left: Vec2 = [-(b[1] - a[1]) / (len || 1), (b[0] - a[0]) / (len || 1)];
      return {
        mid,
        left,
        len: len + 0.08,
        yaw: Math.atan2(b[1] - a[1], b[0] - a[0]),
        top: Math.max(height(mid[0], mid[1]), SEA_LEVEL + 0.5) + WALL_ABOVE,
      };
    }),
  );
  const unit = new THREE.BoxGeometry(1, 1, 1);
  const place = (material: THREE.Material, size: (k: (typeof blocks)[number]) => [number, number, number, number, number]): THREE.InstancedMesh => {
    const mesh = new THREE.InstancedMesh(unit, material, blocks.length);
    const m = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const up = new THREE.Vector3(0, 1, 0);
    blocks.forEach((k, i) => {
      const [len, h, thick, y, inland] = size(k);
      const [cx, cy] = [k.mid[0] + k.left[0] * inland, k.mid[1] + k.left[1] * inland];
      // Core yaw (CCW from east) → three rotation about y: the same angle, as z points south.
      mesh.setMatrixAt(i, m.compose(new THREE.Vector3(cx, y, -cy), q.setFromAxisAngle(up, k.yaw), new THREE.Vector3(len, h, thick)));
    });
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    mesh.computeBoundingSphere();
    return mesh;
  };
  const stone = new THREE.MeshStandardMaterial({ map: masonry().map, color: 0xd2ccc0, roughness: 0.95 });
  const marble = new THREE.MeshStandardMaterial({ color: 0xeeece6, roughness: 0.5 });
  return [
    place(stone, (k) => [k.len, k.top - 0.1 - WALL_FOOT, WALL_THICK, (k.top - 0.1 + WALL_FOOT) / 2, WALL_THICK / 2]),
    place(marble, (k) => [k.len, 0.12, WALL_THICK + CAP_OVERHANG, k.top - 0.04, (WALL_THICK - CAP_OVERHANG) / 2]),
  ];
};

/** Land higher than this above the sea ends in a cliff face rather than a boulder slope. */
const CLIFF = 3.5;

export const shore = (t: Terrain, cells: Uint8Array, height: HeightField, piers: readonly Pier[], walls: readonly (readonly Vec2[])[]): THREE.Object3D => {
  const group = new THREE.Group();
  group.add(...quayWalls(walls, height));
  // Points every 2 m along the quay walls (a surveyed quay has a vertex only where it turns),
  // bucketed by 8 m: no boulders within 6 m of a wall.
  const wallPoints = walls.flatMap((line) =>
    line.slice(1).flatMap((b, i) => {
      const a = line[i] ?? b;
      const n = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 2));
      return Array.from({ length: n + 1 }, (_, k): Vec2 => [a[0] + ((b[0] - a[0]) * k) / n, a[1] + ((b[1] - a[1]) * k) / n]);
    }),
  );
  const wallBuckets = wallPoints.reduce((m, p) => {
    const key = `${Math.floor(p[0] / 8)},${Math.floor(p[1] / 8)}`;
    return m.set(key, [...(m.get(key) ?? []), p]);
  }, new Map<string, Vec2[]>());
  const onQuay = (x: number, y: number): boolean =>
    [-1, 0, 1].some((i) =>
      [-1, 0, 1].some((j) => (wallBuckets.get(`${Math.floor(x / 8) + i},${Math.floor(y / 8) + j}`) ?? []).some(([wx, wy]) => Math.hypot(wx - x, wy - y) < 6)),
    );
  const at = (c: number, r: number): number =>
    c >= 0 && r >= 0 && c < t.cols && r < t.rows ? (cells[r * t.cols + c] ?? CELL.Sea) : CELL.Sea;
  const quays = pierPoints(piers);
  const nearQuay = (x: number, y: number): boolean => quays.some(([px, py]) => Math.hypot(px - x, py - y) < QUAY_REACH);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const e = new THREE.Euler();
  const transforms: THREE.Matrix4[] = [];
  const colours: THREE.Color[] = [];
  const block = (k: number, j: number, x: number, y: number, z: number, size: number): void => {
    e.set(hash(k, j + 10) * 0.8, hash(k, j + 11) * Math.PI * 2, hash(k, j + 12) * 0.8);
    transforms.push(m.clone().compose(new THREE.Vector3(x, z, -y), q.setFromEuler(e), new THREE.Vector3(size, size * 0.8, size)));
    // Grey-brown island stone, a little different block to block.
    const shade = 0.75 + hash(k, j + 20) * 0.25;
    colours.push(new THREE.Color(0.32 * shade, 0.3 * shade, 0.27 * shade));
  };
  cells.forEach((v, k) => {
    const c = k % t.cols;
    const r = Math.floor(k / t.cols);
    const x0 = t.origin[0] + (c + 0.5) * t.cell;
    const y0 = t.origin[1] + (r + 0.5) * t.cell;
    const jitter = (j: number): readonly [number, number] => [x0 + (hash(k, j * 3) - 0.5) * t.cell, y0 + (hash(k, j * 3 + 1) - 0.5) * t.cell];
    if (v === CELL.Rock) {
      // The armour-stone bank below the seafront road: big blocks lying on the ground, which the
      // converter slopes down to the water.
      [0, 1, 2].forEach((j) => {
        const [x, y] = jitter(j);
        const size = 0.9 + hash(k, j * 3 + 2) * 0.9;
        block(k, j, x, y, height(x, y) - size * 0.3 - j * 0.15, size);
      });
      return;
    }
    if (v !== CELL.Sea) return;
    const land = [at(c + 1, r), at(c - 1, r), at(c, r + 1), at(c, r - 1)];
    const shoreline = land.some((n) => n !== CELL.Sea && n !== CELL.Pier && n !== CELL.Sand);
    if (!shoreline || land.includes(CELL.Sand)) return;
    if (nearQuay(x0, y0) || onQuay(x0, y0)) return;
    const top = height(x0, y0);
    if (top > CLIFF) {
      // At the foot of a cliff: a few fallen blocks at the waterline.
      if (hash(k, 40) < 0.5) {
        const [x, y] = jitter(0);
        const size = 0.7 + hash(k, 2) * 1.1;
        block(k, 0, x, y, 0.1 - size * 0.3, size);
      }
      return;
    }
    // A low rocky shore: two blocks per cell, tumbling from the land's edge into the water.
    [0, 1].forEach((j) => {
      const [x, y] = jitter(j);
      const size = 0.55 + hash(k, j * 3 + 2) * 0.7;
      block(k, j, x, y, top - 0.4 - j * 0.5 - size * 0.3, size);
    });
  });
  const material = new THREE.MeshStandardMaterial({ roughness: 0.95, flatShading: true });
  const mesh = new THREE.InstancedMesh(boulderGeometry(), material, transforms.length);
  // ~80 triangles a block keeps the whole shoreline cheap enough to cast shadows.
  transforms.forEach((tr, i) => {
    mesh.setMatrixAt(i, tr);
    mesh.setColorAt(i, colours[i] ?? new THREE.Color(1, 1, 1));
  });
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.computeBoundingSphere();
  group.add(mesh);
  return group;
};
