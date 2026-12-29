// Particles: a pool of glowing or solid bits with gravity, and embers that drift up by themselves.
import * as T from "three";
import { random } from "./kit";

type Bit = {
  readonly at: T.Vector3;
  readonly v: T.Vector3;
  life: number;
  span: number;
  size: number;
  weight: number;
  kind: "Streak" | "Chunk";
};

export type Burst = {
  readonly count: number;
  readonly speed: number;
  readonly color: number;
  /** Brightness; above 1 glows. */
  readonly heat?: number;
  readonly size?: number;
  readonly weight?: number;
  readonly life?: number;
  readonly kind?: Bit["kind"];
  /** How far from the point they start. */
  readonly spread?: number;
};

export const createSparks = (parent: T.Object3D) => {
  const count = 420;
  const r = random(4411);
  const mesh = new T.InstancedMesh(new T.BoxGeometry(1, 1, 1), new T.MeshBasicMaterial({ color: 0xffffff }), count);
  mesh.frustumCulled = false;
  mesh.instanceColor = new T.InstancedBufferAttribute(new Float32Array(count * 3), 3);
  parent.add(mesh);
  const bits: readonly Bit[] = [...Array(count)].map(() => ({ at: new T.Vector3(), v: new T.Vector3(), life: 0, span: 1, size: 1, weight: 1, kind: "Streak" }));
  let next = 0;
  const [pose, tint, axis, heading] = [new T.Object3D(), new T.Color(), new T.Vector3(0, 0, 1), new T.Vector3()];
  return {
    burst: ({ x, y, z }: T.Vector3Like, o: Burst): void => {
      const { heat = 3, size = 1, weight = 1, life = 0.7, kind = "Streak", spread = 0.15 } = o;
      for (let i = 0; i < o.count; i++) {
        const bit = bits[next];
        if (!bit) return;
        const [a, up, push] = [r() * Math.PI * 2, r() * 2 - 0.75, o.speed * (0.3 + r() * 0.7)];
        const flat = Math.sqrt(Math.max(0, 1 - Math.min(1, up * up)));
        bit.v.set(Math.cos(a) * flat, up, Math.sin(a) * flat).multiplyScalar(push);
        bit.at.set(x + (r() - 0.5) * 2 * spread, y + (r() - 0.5) * 2 * spread, z + (r() - 0.5) * 2 * spread);
        bit.span = bit.life = life * (0.5 + r());
        Object.assign(bit, { size: size * (0.6 + r() * 0.8), weight, kind });
        mesh.setColorAt(next, tint.setHex(o.color).multiplyScalar(heat * (0.7 + r() * 0.5)));
        next = (next + 1) % count;
      }
      if (mesh.instanceColor) mesh.instanceColor.needsUpdate = true;
    },
    /** `place`: where something at `x` is seen, for caverns that go round. */
    update: (dt: number, place: (x: number) => number): void => {
      bits.forEach((bit, i) => {
        bit.life = Math.max(0, bit.life - dt);
        if (bit.life > 0) {
          bit.v.y -= 15 * bit.weight * dt;
          bit.v.multiplyScalar(1 - 1.1 * dt);
          bit.at.addScaledVector(bit.v, dt);
        }
        const fade = Math.min(1, (bit.life / bit.span) * 1.6) * bit.size;
        pose.position.set(place(bit.at.x), bit.at.y, bit.at.z);
        if (bit.kind === "Chunk") {
          pose.rotation.set(bit.at.x * 3, bit.at.y * 2, bit.at.z * 3);
          pose.scale.setScalar(0.17 * fade);
        } else {
          if (bit.v.lengthSq() > 0.0001) pose.quaternion.setFromUnitVectors(axis, heading.copy(bit.v).normalize());
          pose.scale.set(0.045, 0.045, 0.06 + bit.v.length() * 0.035).multiplyScalar(fade);
        }
        pose.updateMatrix();
        mesh.setMatrixAt(i, pose.matrix);
      });
      mesh.instanceMatrix.needsUpdate = true;
    },
  };
};
export type Sparks = ReturnType<typeof createSparks>;

/** Embers rising from the lava. They live entirely on the graphics card. */
export const createEmbers = (parent: T.Object3D, back: number) => {
  const count = 260;
  const r = random(99);
  const g = new T.BufferGeometry();
  g.setAttribute("position", new T.BufferAttribute(Float32Array.from([...Array(count)].flatMap(() => [(r() - 0.5) * 30 * (0.35 + r() * 0.65), r(), back + 1 + r() * (3 - back)])), 3));
  g.setAttribute("seed", new T.BufferAttribute(Float32Array.from([...Array(count)].map(() => r())), 1));
  const material = new T.ShaderMaterial({
    uniforms: { time: { value: 0 }, size: { value: 1 }, power: { value: 1 } },
    transparent: true,
    depthWrite: false,
    blending: T.AdditiveBlending,
    vertexShader: `attribute float seed; uniform float time, size; varying float glow;
      void main() {
        float t = fract(position.y + time * (0.035 + seed * 0.05));
        vec3 p = vec3(position.x + sin(time * (0.4 + seed) + seed * 40.0) * 0.7, t * 17.0 - 1.0, position.z + cos(time * 0.5 + seed * 30.0) * 0.4);
        glow = smoothstep(0.0, 0.08, t) * smoothstep(1.0, 0.35, t) * (0.55 + 0.45 * sin(time * 6.0 * seed + seed * 50.0));
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
        gl_PointSize = size * (0.5 + seed);
      }`,
    fragmentShader: `uniform float power; varying float glow;
      void main() { float d = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vec3(3.0, 1.0, 0.22) * power, glow * smoothstep(1.0, 0.1, d));
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  const points = new T.Points(g, material);
  points.frustumCulled = false;
  parent.add(points);
  return {
    /** `unit` is how many pixels one tile covers. */
    update: (time: number, unit: number, power: number): void => {
      const { time: t, size, power: p } = material.uniforms;
      if (t) t.value = time;
      if (size) size.value = unit * 0.13;
      if (p) p.value = power;
    },
  };
};
