// Street furniture of the seafront promenade, from photos north of the ferry quay: square white
// marble bollards along the kerb every few metres and black cast-iron lamp posts with lanterns.
// Visual only: core does not know about them, so you pass through.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Path, Vec2 } from "../types";
import type { HeightField } from "./terrain";

const KERB = 0.1;
const BOLLARD_STEP = 3.2;
const LAMP_STEP = 16;

/** Points every `step` metres along a polyline, `offset` to its left, the first `start` in. */
const along = (points: readonly Vec2[], step: number, offset: number, start: number): Vec2[] => {
  const segments = points.slice(1).reduce<{ readonly a: Vec2; readonly b: Vec2; readonly from: number; readonly len: number }[]>((acc, b, i) => {
    const a = points[i] ?? b;
    const last = acc[acc.length - 1];
    return [...acc, { a, b, from: last ? last.from + last.len : 0, len: Math.hypot(b[0] - a[0], b[1] - a[1]) }];
  }, []);
  const total = segments.reduce((sum, s) => sum + s.len, 0);
  const count = total > start ? Math.floor((total - start) / step) + 1 : 0;
  return Array.from({ length: count }, (_, k) => start + k * step).flatMap((d): Vec2[] => {
    const s = segments.find((seg) => seg.len > 1e-6 && d <= seg.from + seg.len);
    if (!s) return [];
    const t = (d - s.from) / s.len;
    const nx = -(s.b[1] - s.a[1]) / s.len;
    const ny = (s.b[0] - s.a[0]) / s.len;
    return [[s.a[0] + (s.b[0] - s.a[0]) * t + nx * offset, s.a[1] + (s.b[1] - s.a[1]) * t + ny * offset]];
  });
};

const bollard = (): THREE.BufferGeometry => {
  const post = new THREE.BoxGeometry(0.22, 0.62, 0.22).translate(0, 0.31, 0);
  const cap = new THREE.ConeGeometry(0.16, 0.1, 4, 1).rotateY(Math.PI / 4).translate(0, 0.67, 0);
  return mergeGeometries([post.toNonIndexed().deleteAttribute("uv"), cap.toNonIndexed().deleteAttribute("uv")]) ?? post;
};

const lampPost = (): { readonly iron: THREE.BufferGeometry; readonly glass: THREE.BufferGeometry } => {
  const parts = [
    new THREE.CylinderGeometry(0.13, 0.2, 0.55, 8).translate(0, 0.27, 0),
    new THREE.CylinderGeometry(0.05, 0.07, 2.7, 8).translate(0, 1.9, 0),
    new THREE.CylinderGeometry(0.12, 0.06, 0.12, 8).translate(0, 3.3, 0),
    new THREE.ConeGeometry(0.24, 0.22, 6).translate(0, 3.92, 0),
    new THREE.SphereGeometry(0.05, 6, 4).translate(0, 4.07, 0),
  ].map((g) => g.toNonIndexed().deleteAttribute("uv"));
  const iron = mergeGeometries(parts) ?? new THREE.BufferGeometry();
  const glass = new THREE.CylinderGeometry(0.2, 0.14, 0.46, 6).translate(0, 3.6, 0);
  return { iron, glass };
};

const instanced = (geometry: THREE.BufferGeometry, material: THREE.Material, at: readonly THREE.Vector3[]): THREE.InstancedMesh => {
  const mesh = new THREE.InstancedMesh(geometry, material, at.length);
  const m = new THREE.Matrix4();
  at.forEach((p, i) => mesh.setMatrixAt(i, m.makeTranslation(p.x, p.y, p.z)));
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.computeBoundingSphere();
  return mesh;
};

export const seafront = (paths: readonly Path[], height: HeightField): THREE.Group => {
  const group = new THREE.Group();
  const proms = paths.filter((p) => p.promenade !== "None");
  const onKerb = ([x, y]: Vec2): THREE.Vector3 => new THREE.Vector3(x, height(x, y) + KERB, -y);
  const lamps = proms.flatMap((p) => along(p.points, LAMP_STEP, (p.width / 2 + 0.45) * (p.promenade === "Left" ? 1 : -1), LAMP_STEP / 2));
  const bollards = proms
    .flatMap((p) => along(p.points, BOLLARD_STEP, (p.width / 2 + 0.3) * (p.promenade === "Left" ? 1 : -1), 1))
    .filter(([x, y]) => lamps.every(([lx, ly]) => Math.hypot(lx - x, ly - y) > 1.2));
  const post = lampPost();
  group.add(
    instanced(bollard(), new THREE.MeshStandardMaterial({ color: 0xe9e7e1, roughness: 0.6 }), bollards.map(onKerb)),
    instanced(post.iron, new THREE.MeshStandardMaterial({ color: 0x1c1e1f, roughness: 0.45, metalness: 0.6 }), lamps.map(onKerb)),
    instanced(post.glass, new THREE.MeshStandardMaterial({ color: 0xd9d6c8, roughness: 0.15, transparent: true, opacity: 0.75 }), lamps.map(onKerb)),
  );
  return group;
};
