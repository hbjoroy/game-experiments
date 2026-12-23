import * as T from "three";
import { light, noise } from "./shapes";

type Spark = { p: T.Vector3; v: T.Vector3; life: number; span: number; size: number };

// A fixed pool of streaks with gravity and one soft bounce. The oldest spark is reused first.
export const sparks = (scene: T.Object3D, ground: number) => {
  const count = 260;
  const rand = noise(4411);
  const streaks = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), light(0xffffff), count);
  streaks.frustumCulled = false;
  streaks.instanceColor = new T.InstancedBufferAttribute(new Float32Array(count * 3), 3);
  scene.add(streaks);
  const pool: Spark[] = Array.from({ length: count }, () => ({
    p: new T.Vector3(),
    v: new T.Vector3(),
    life: 0,
    span: 1,
    size: 1,
  }));
  let next = 0;
  const tint = new T.Color();
  const pose = new T.Object3D();
  const axis = new T.Vector3(0, 0, 1);
  const heading = new T.Vector3();
  return {
    burst: (x: number, z: number, amount: number, speed: number, color: number, heat = 2.2) => {
      tint.setHex(color).multiplyScalar(heat);
      for (let i = 0; i < amount; i++) {
        const s = pool[next];
        if (!s) return;
        const a = rand() * Math.PI * 2,
          out = speed * (0.25 + rand() * 0.75);
        s.p.set(x + Math.cos(a) * 0.2, ground + 0.15, z + Math.sin(a) * 0.2);
        s.v.set(Math.cos(a) * out, speed * (0.35 + rand() * 0.8), Math.sin(a) * out);
        s.span = s.life = 0.35 + rand() * 0.55;
        s.size = 0.6 + rand() * 0.8;
        streaks.setColorAt(next, tint);
        next = (next + 1) % count;
      }
      if (streaks.instanceColor) streaks.instanceColor.needsUpdate = true;
    },
    advance: (dt: number) => {
      pool.forEach((s, i) => {
        s.life = Math.max(0, s.life - dt);
        if (s.life > 0) {
          s.v.y -= 21 * dt;
          s.p.addScaledVector(s.v, dt);
          if (s.p.y < ground && s.v.y < 0) {
            s.p.y = ground;
            s.v.multiplyScalar(0.55).setY(-s.v.y);
          }
        }
        const fade = s.life / s.span;
        pose.position.copy(s.p);
        pose.quaternion.setFromUnitVectors(axis, heading.copy(s.v).normalize());
        pose.scale.set(0.055, 0.055, 0.12 + s.v.length() * 0.045).multiplyScalar(s.size * fade);
        pose.updateMatrix();
        streaks.setMatrixAt(i, pose.matrix);
      });
      streaks.instanceMatrix.needsUpdate = true;
    },
  };
};
