// The shoreline: Parikia's seafront road is held by a bank of pale marble boulders (riprap), seen in
// Commons photos of Akti Poseidonos. Boulders line every stretch where land meets open sea, except
// beaches and the harbour quays (near piers), where the edge is sand or a concrete quay wall.

import * as THREE from "three";
import { mergeVertices } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { CELL, type Pier, type Terrain, type Vec2 } from "../types";
import type { HeightField } from "./terrain";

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
  return g.toNonIndexed();
};

const pierPoints = (piers: readonly Pier[]): Vec2[] =>
  piers.flatMap((p) => (p.shape.kind === "Area" ? p.shape.polygon : p.shape.points));

export const shore = (t: Terrain, cells: Uint8Array, height: HeightField, piers: readonly Pier[]): THREE.Object3D => {
  const at = (c: number, r: number): number =>
    c >= 0 && r >= 0 && c < t.cols && r < t.rows ? (cells[r * t.cols + c] ?? CELL.Sea) : CELL.Sea;
  const quays = pierPoints(piers);
  const nearQuay = (x: number, y: number): boolean => quays.some(([px, py]) => Math.hypot(px - x, py - y) < QUAY_REACH);
  const m = new THREE.Matrix4();
  const q = new THREE.Quaternion();
  const e = new THREE.Euler();
  const transforms: THREE.Matrix4[] = [];
  const colours: THREE.Color[] = [];
  cells.forEach((v, k) => {
    if (v !== CELL.Sea) return;
    const c = k % t.cols;
    const r = Math.floor(k / t.cols);
    const land = [at(c + 1, r), at(c - 1, r), at(c, r + 1), at(c, r - 1)];
    const shoreline = land.some((n) => n !== CELL.Sea && n !== CELL.Pier && n !== CELL.Sand);
    if (!shoreline || land.includes(CELL.Sand)) return;
    const x0 = t.origin[0] + (c + 0.5) * t.cell;
    const y0 = t.origin[1] + (r + 0.5) * t.cell;
    if (nearQuay(x0, y0)) return;
    const top = height(x0, y0);
    // Two blocks per cell, tumbling from the road edge down into the water.
    [0, 1].forEach((j) => {
      const x = x0 + (hash(k, j * 3) - 0.5) * t.cell;
      const y = y0 + (hash(k, j * 3 + 1) - 0.5) * t.cell;
      const size = 0.55 + hash(k, j * 3 + 2) * 0.7;
      const z = top - 0.4 - j * 0.5 - size * 0.3;
      e.set(hash(k, j + 10) * 0.8, hash(k, j + 11) * Math.PI * 2, hash(k, j + 12) * 0.8);
      transforms.push(m.clone().compose(new THREE.Vector3(x, z, -y), q.setFromEuler(e), new THREE.Vector3(size, size, size)));
      const shade = 0.82 + hash(k, j + 20) * 0.18;
      colours.push(new THREE.Color(0.62 * shade, 0.6 * shade, 0.56 * shade));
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
  return mesh;
};
