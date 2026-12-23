import * as T from "three";
import { glow, group, light, mesh, shadow, sphere } from "./shapes";
import type { Storm } from "./types";

const maxArms = 8;
const joints = 15;

// Tentacles are flat ribbons from the core to the tips that the rules report. The bend in the
// middle stays small, so the drawn arm covers the line that breaks a wire.
const tentacles = (parent: T.Object3D) => {
  const verts = maxArms * joints * 2;
  const position = new T.BufferAttribute(new Float32Array(verts * 3), 3);
  const color = new T.BufferAttribute(new Float32Array(verts * 3), 3);
  const index: number[] = [];
  for (let a = 0; a < maxArms; a++)
    for (let j = 0; j < joints - 1; j++) {
      const i = (a * joints + j) * 2;
      index.push(i, i + 1, i + 2, i + 1, i + 3, i + 2);
    }
  const geometry = new T.BufferGeometry();
  geometry.setAttribute("position", position);
  geometry.setAttribute("color", color);
  geometry.setIndex(index);
  const ribbon = mesh(
    parent,
    geometry,
    new T.MeshBasicMaterial({
      vertexColors: true,
      transparent: true,
      blending: T.AdditiveBlending,
      depthWrite: false,
      side: T.DoubleSide,
    }),
    0,
    0,
    0,
  );
  ribbon.frustumCulled = false;
  const paint = (body: Storm, t: number, base: number, gain: number, fade: number) => {
    body.arms.slice(0, maxArms).forEach((tip, a) => {
      const vx = tip[0] - body.pos[0],
        vz = tip[1] - body.pos[1];
      const length = Math.hypot(vx, vz) || 1;
      const nx = -vz / length,
        nz = vx / length;
      for (let j = 0; j < joints; j++) {
        const u = j / (joints - 1);
        const hump = Math.sin(u * Math.PI);
        // Curled arms trail behind the spin. Flared arms snap nearly straight.
        const bend =
          hump * (0.34 * (1 - body.flare) + 0.13 * Math.sin(u * 7 - t * 8 + a * 1.9)) +
          hump * 0.07 * Math.sin(t * 47 + a * 5 + j * 2.6);
        const x = vx * u + nx * bend,
          z = vz * u + nz * bend;
        const y = hump * 0.22 * Math.sin(u * 5 - t * 5 + a) - u * 0.12;
        const w = (base * (1 - u) ** 0.8 + base * 0.13) * (0.85 + 0.25 * Math.sin(t * 19 + a * 3 + j));
        const i = (a * joints + j) * 2;
        position.setXYZ(i, x + nx * w, y, z + nz * w);
        position.setXYZ(i + 1, x - nx * w, y, z - nz * w);
        const hot = gain * (1 + 0.35 * Math.sin(u * 9 - t * 16 + a * 2));
        // The tips turn white hot as they fan out.
        const heat = fade * hot * (0.5 + body.flare * u * 1.1);
        for (const k of [i, i + 1])
          color.setXYZ(k, hot * (1.1 - u * 0.3), 0.05 * hot + heat * 0.3, 0.26 * hot + heat * 0.38);
      }
    });
    geometry.setDrawRange(0, Math.min(body.arms.length, maxArms) * (joints - 1) * 6);
    position.needsUpdate = true;
    color.needsUpdate = true;
  };
  return { ribbon, paint };
};

export const plasma = (scene: T.Scene, large: boolean) => {
  const orb = group(scene);
  const heart = group(orb);
  shadow(heart, -0.17, -0.7, 0.17, 3.8, 3.4);
  const hot = light(large ? 0xff1466 : 0xfe5937);
  hot.color.multiplyScalar(1.7);
  const white = light(0xffe3ec);
  white.color.multiplyScalar(1.6);
  const center = group(heart);
  mesh(center, new T.IcosahedronGeometry(0.58, 1), hot, 0, 0, 0);
  mesh(
    center,
    new T.IcosahedronGeometry(0.61, 0),
    new T.MeshBasicMaterial({ color: 0xffc7c5, wireframe: true }),
    0,
    0,
    0,
  );
  sphere(center, white, 0, 0.249, 0.152, 0.375);
  const flare = glow(heart, large ? 0xff005f : 0xff3e07, 0, 0.34, 0, 5, 0.8);
  const halo = glow(heart, 0xff87ad, 0, 0.48, 0.3, 2.01, 1);
  for (const angle of [0, Math.PI / 2, -1.18])
    mesh(center, new T.TorusGeometry(0.799, 0.033, 6, 32), hot, 0, 0, 0).rotation.x = angle;
  if (!large) heart.scale.setScalar(0.72);
  const size = large ? 1 : 0.72;
  const aura = tentacles(orb);
  const nerve = tentacles(orb);
  const tips = new T.InstancedMesh(new T.OctahedronGeometry(0.1), white, maxArms * 3);
  tips.frustumCulled = false;
  orb.add(tips);
  const matrix = new T.Matrix4();
  // `life` runs from 1 to 0 while a storm collapses at the end of a deck.
  const update = (body: Storm, t: number, life: number) => {
    orb.scale.setScalar(Math.max(0.001, life < 1 ? life * (1 + 1.6 * Math.sin(life * Math.PI)) : 1));
    center.rotation.set(t * 1.4, t * 4, t * 3);
    center.scale.setScalar(1 + body.flare * 0.2 + 0.05 * Math.sin(t * 13));
    flare.material.opacity = 0.5 + Math.sin(t * 14) * 0.13 + body.flare * 0.3;
    halo.material.opacity = 0.7 + Math.sin(t * 17) * 0.2;
    aura.paint(body, t, 0.33 * size, 0.42, 0.2);
    nerve.paint(body, t, 0.1 * size, 2, 1);
    // Three embers dance on every tip. They mark the exact reach of the arm.
    tips.count = 0;
    body.arms.slice(0, maxArms).forEach((tip, a) => {
      for (let i = 0; i < 3; i++) {
        const p = (t * 1.6 + i / 3 + a * 0.37) % 1;
        const s = (1 - p) * (0.55 + body.flare * 0.75) * size;
        matrix.makeScale(s, s, s);
        const angle = a * 4 + i * 2.1 + Math.floor(t * 1.6 + i / 3 + a * 0.37) * 1.7;
        tips.setMatrixAt(
          tips.count++,
          matrix.setPosition(
            tip[0] - body.pos[0] + Math.cos(angle) * p * 0.42,
            p * 0.5 - 0.1,
            tip[1] - body.pos[1] + Math.sin(angle) * p * 0.42,
          ),
        );
      }
    });
    tips.instanceMatrix.needsUpdate = true;
  };
  return { orb, update };
};
