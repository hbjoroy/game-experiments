// The hall a round cavern stands in: malachite pillars, copper arches and chandeliers round a frozen lake, and
// snow coming down. It is round already, so it does not go through the bend; it turns as a whole.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { RADIUS } from "./bend";
import { add, loose, noise3, random } from "./kit";
import type { Look } from "./look";

const BAYS = 14;
/** From the middle of the tower to the pillars. */
const OUT = 31;
const LAKE = -3.4;

/** One pillar with the arch to the next, and a chandelier in it. Straight ahead of the middle, at z = OUT. */
const bay = () => {
  const half = Math.PI / BAYS;
  const pillar = (g: T.BufferGeometry, y: number): T.BufferGeometry => loose(g).translate(0, LAKE + y, OUT);
  const arch = (g: T.BufferGeometry, y: number): T.BufferGeometry => loose(g).translate(0, 13.9 + y, OUT * Math.cos(half)).rotateY(half);
  const tiers = [0, 1] as const;
  return {
    stone: pillar(new T.CylinderGeometry(1.5, 1.7, 17, 10, 1, true), 8.5),
    copper: mergeGeometries([
      ...([[0.5, 2.3], [17, 2.3], [16.3, 1.9]] as const).map(([y, w]) => pillar(new T.CylinderGeometry(w, w, 0.7, 10), y)),
      arch(new T.TorusGeometry(Math.sin(half) * OUT, 0.55, 6, 22, Math.PI), 0),
      ...tiers.map((k) => arch(new T.TorusGeometry(1.5 - k * 0.7, 0.09, 5, 22).rotateX(Math.PI / 2), k * 0.9 - 1)),
      arch(new T.CylinderGeometry(0.05, 0.05, 6, 5), 2.6),
    ]),
    bulbs: mergeGeometries(tiers.flatMap((k) => {
      const [count, r] = [10 - k * 4, 1.5 - k * 0.7];
      return [...Array(count).keys()].map((i) => arch(new T.SphereGeometry(0.17, 6, 5).translate(Math.cos((i / count) * Math.PI * 2) * r, 0, Math.sin((i / count) * Math.PI * 2) * r), k * 0.9 - 0.75));
    })),
    /** Where the chandelier hangs. */
    light: new T.Vector3(Math.sin(half) * OUT * Math.cos(half), 13.4, Math.cos(half) * OUT * Math.cos(half)),
  };
};

const snow = () => {
  const r = random(3);
  const g = new T.BufferGeometry();
  const flakes = [...Array(1300)].flatMap(() => {
    const [angle, out] = [r() * Math.PI * 2, 11.6 + r() * r() * 15];
    return [Math.sin(angle) * out, r(), Math.cos(angle) * out];
  });
  g.setAttribute("position", new T.BufferAttribute(Float32Array.from(flakes), 3));
  const uniforms = { time: { value: 0 }, size: { value: 1 } };
  const material = new T.ShaderMaterial({
    uniforms,
    transparent: true,
    depthWrite: false,
    vertexShader: `uniform float time, size; varying float shown;
      void main() {
        float s = fract(sin(position.x * 91.7) * 43758.5);
        float t = fract(position.y - time * (0.03 + s * 0.03));
        vec4 at = modelViewMatrix * vec4(position.x + sin(time * (0.5 + s) + s * 40.0) * 0.6, t * 24.0 - 3.4, position.z + cos(time * 0.6 + s * 30.0) * 0.5, 1.0);
        gl_Position = projectionMatrix * at;
        gl_PointSize = size * (0.45 + s);
        shown = smoothstep(0.0, 0.05, t) * (0.5 + 0.5 * s);
      }`,
    fragmentShader: `varying float shown;
      void main() { float d = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vec3(0.85, 0.97, 1.0), shown * smoothstep(1.0, 0.2, d) * 0.8);
        #include <tonemapping_fragment>
        #include <colorspace_fragment>
      }`,
  });
  return { points: new T.Points(g, material), uniforms };
};

export const createHall = (parent: T.Object3D, look: Look) => {
  const root = add(parent, new T.Group(), 0, 0, -RADIUS);
  // What turns with the tower.
  const turning = add(root, new T.Group());
  const rock = new T.CylinderGeometry(43, 43, 56, 72, 16, true);
  const p = rock.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)];
    const n = 1 + (noise3(x * 0.16, y * 0.2, z * 0.16) - 0.5) * 0.3;
    p.setXYZ(i, x * n, y, z * n);
  }
  add(turning, new T.Mesh(rock, look.standard({ color: 0x12352f, roughness: 0.85, flatShading: true, side: T.BackSide })), 0, 14);
  const r = random(3);
  const floes = [...Array(70)].map(() => {
    const [angle, out, size] = [r() * Math.PI * 2, 18 + r() * 19, 0.5 + r() * 1.5];
    return new T.IcosahedronGeometry(size, 0).scale(1, 0.5 + r() * 0.9, 1).rotateY(r() * 6).translate(Math.sin(angle) * out, LAKE, Math.cos(angle) * out);
  });
  add(turning, new T.Mesh(mergeGeometries(floes), look.standard({ color: 0x62a8bc, roughness: 0.65, metalness: 0.1, flatShading: true, emissive: 0x0c3a48, emissiveIntensity: 0.6 })));
  add(root, new T.Mesh(new T.CircleGeometry(44, 64).rotateX(-Math.PI / 2), look.standard({ color: 0x1c5e6c, roughness: 0.12, metalness: 0.55 })), 0, LAKE);

  const { stone, copper, bulbs, light } = bay();
  const marble = look.standard({ map: look.malachite(), roughness: 0.22, metalness: 0.05, color: 0xb8d8cc });
  const bays = ([[stone, marble], [copper, look.metal(0xd8834a, 0.3, 0.95)], [bulbs, look.light(0xffd080, 5)]] as const).map(([shape, material]) => {
    const mesh = add(root, new T.InstancedMesh(shape, material, BAYS));
    mesh.frustumCulled = false;
    return mesh;
  });
  const glow = look.halo(0xffa850, 0.5);
  const halos = [...Array(BAYS)].map(() => {
    const halo = add(root, new T.Sprite(glow));
    halo.scale.setScalar(9);
    return halo;
  });
  const { points, uniforms } = snow();
  points.frustumCulled = false;
  turning.add(points);

  const place = new T.Matrix4();
  return {
    root,
    /** `unit` is how many pixels one tile covers, `x` what is in front. It comes up from below as `risen` goes from 0
     *  to 1, because there is nothing under the ground in the flat picture. */
    update: (time: number, unit: number, x: number, risen: number): void => {
      const turn = x / RADIUS;
      root.position.set(x, (risen - 1) * 14, -RADIUS);
      turning.rotation.y = -turn;
      uniforms.time.value = time;
      uniforms.size.value = unit * 0.17;
      // Only the far side: the near one would be in the way.
      const seen = [...Array(BAYS).keys()].map((i) => (i / BAYS) * Math.PI * 2 - turn).filter((angle) => Math.cos(angle) < 0.12 && Math.cos(angle + (2 * Math.PI) / BAYS) < 0.2);
      seen.forEach((angle, i) => {
        place.makeRotationY(angle);
        bays.forEach((mesh) => mesh.setMatrixAt(i, place));
        halos[i]?.position.copy(light).applyMatrix4(place);
      });
      bays.forEach((mesh) => {
        mesh.count = seen.length;
        mesh.instanceMatrix.needsUpdate = true;
      });
      halos.forEach((halo, i) => (halo.visible = i < seen.length));
    },
  };
};
export type Hall = ReturnType<typeof createHall>;
