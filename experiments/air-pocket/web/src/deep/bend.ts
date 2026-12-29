// How a round cavern gets round. Everything is built, lit and shadowed flat, as a strip as long as the tower
// is round, and only the last step on the graphics card rolls it up. So the light behaves as in the other
// caverns, and the strip can be seen rolling up. The other caverns go through the same step with nothing to
// roll, which keeps one set of shaders for all.
import * as T from "three";
import { clamp, mix, noise3 } from "./kit-math";

/** The strip's length: once round the tower, in tiles. */
export const LAP = 64;
/** Of the tower at the front of the ground floor. */
export const RADIUS = LAP / (2 * Math.PI);

/** The x that stays in front, and how curved the strip is (1 / radius, 0 for flat). */
const centre = { value: 0 };
const curve = { value: 0 };

export const setBend = (x: number, rolled: number): void => {
  centre.value = x;
  curve.value = rolled / RADIUS;
};

/** The copy of `x` nearest to what is in front: going once round changes nothing. */
export const nearest = (x: number, to: number): number => x + LAP * Math.round((to - x) / LAP);

/** Where the graphics card puts a point of the strip. */
export const rolled = ({ x, y, z }: T.Vector3Like): T.Vector3 => {
  if (curve.value < 0.0001) return new T.Vector3(x, y, z);
  const [angle, r] = [(x - centre.value) * curve.value, 1 / curve.value + z];
  return new T.Vector3(centre.value + Math.sin(angle) * r, y, Math.cos(angle) * r - 1 / curve.value);
};

/** Noise that is the same again after once round, for surfaces without a seam. */
export const roundNoise = (x: number, y: number, z: number, size: number, seed: number): number => {
  const [angle, r] = [x / RADIUS, RADIUS + z];
  return noise3(Math.sin(angle) * r * size + seed, y * size - seed, Math.cos(angle) * r * size + 2 * seed);
};

// ── On the graphics card ────────────────────────────────────────────────────

const DECLARE = `
uniform float bendX, bendK;
vec3 bent(vec3 p) {
  if (bendK < 0.0001) return p;
  float a = (p.x - bendX) * bendK, r = 1.0 / bendK + p.z;
  return vec3(bendX + sin(a) * r, p.y, cos(a) * r - 1.0 / bendK);
}
`;
/** `mvPosition` stays flat, because the light is worked out from it. */
const PLACE = `
vec4 flatPlace = vec4(transformed, 1.0);
#ifdef USE_INSTANCING
  flatPlace = instanceMatrix * flatPlace;
#endif
vec4 bentPlace = viewMatrix * vec4(bent((modelMatrix * flatPlace).xyz), 1.0);
gl_Position = projectionMatrix * bentPlace;
`;
const FOG = `
#ifdef USE_FOG
  vFogDepth = -bentPlace.z;
#endif
`;
const SPRITE_PLACE = "vec4 mvPosition = modelViewMatrix[ 3 ];";

const swap = (shader: string, from: string, to: string): string => {
  if (!shader.includes(from)) throw new Error(`three.js changed: no "${from}" to bend`);
  return shader.replace(from, to);
};
/** One function for all materials: three.js shares the finished shaders between them because of that. */
const patch = (shader: T.WebGLProgramParametersWithUniforms): void => {
  Object.assign(shader.uniforms, { bendX: centre, bendK: curve });
  const declared = swap(shader.vertexShader, "#include <common>", `#include <common>\n${DECLARE}`);
  shader.vertexShader = declared.includes(SPRITE_PLACE)
    ? swap(declared, SPRITE_PLACE, "vec4 mvPosition = viewMatrix * vec4(bent(modelMatrix[ 3 ].xyz), 1.0);")
    : swap(swap(declared, "#include <project_vertex>", `#include <project_vertex>\n${PLACE}`), "#include <fog_vertex>", FOG);
};

/** Have everything below `root` go through the bend. Shaders of our own (lava, embers) are left alone. */
export const bendable = (root: T.Object3D): void =>
  root.traverse((o) => {
    if (!(o instanceof T.Mesh || o instanceof T.Sprite)) return;
    const material = o.material as T.Material | T.Material[];
    (Array.isArray(material) ? material : [material]).forEach((m) => {
      if (m instanceof T.ShaderMaterial || m.onBeforeCompile === patch) return;
      m.onBeforeCompile = patch;
      m.needsUpdate = true;
    });
  });

// ── Shapes that can be rolled up ────────────────────────────────────────────

const SECTORS = 8;
/** Cut a long still shape into sectors, so that each can be where it is nearest, or left out when it is behind the
 *  tower. Each comes back with its middle at x = 0, and where that middle belongs. */
export const sectors = (long: T.BufferGeometry): readonly { readonly x: number; readonly shape: T.BufferGeometry }[] => {
  const g = long.index ? long.toNonIndexed() : long;
  const width = LAP / SECTORS;
  const p = g.getAttribute("position");
  const corners = [...Array(SECTORS)].map((): number[] => []);
  for (let i = 0; i < p.count; i += 3) {
    const middle = (p.getX(i) + p.getX(i + 1) + p.getX(i + 2)) / 3;
    corners[((Math.floor(middle / width) % SECTORS) + SECTORS) % SECTORS]?.push(i, i + 1, i + 2);
  }
  return corners.flatMap((mine, k) => {
    if (mine.length === 0) return [];
    const x = (k + 0.5) * width;
    const shape = new T.BufferGeometry();
    Object.entries(g.attributes).forEach(([name, all]) => {
      const size = all.itemSize;
      const values = new Float32Array(mine.length * size);
      mine.forEach((from, i) => {
        for (let q = 0; q < size; q++) values[i * size + q] = all.getComponent(from, q);
        // Parts of a sector may have been built on the far side of the strip's end.
        if (name === "position") values[i * size] = nearest(values[i * size] ?? 0, x) - x;
      });
      shape.setAttribute(name, new T.BufferAttribute(values, size));
    });
    return [{ x, shape }];
  });
};

/** Add a long still shape to a round cavern. */
export const addRound = (parent: T.Object3D, long: T.BufferGeometry, material: T.Material, shadow: "Shadow" | "NoShadow" = "Shadow"): void =>
  sectors(long).forEach(({ x, shape }) => {
    const mesh = new T.Mesh(shape, material);
    mesh.position.x = x;
    mesh.castShadow = shadow === "Shadow";
    mesh.receiveShadow = true;
    parent.add(mesh);
  });

/** Further round than this and it is behind the tower (tiles). */
const HORIZON = 21;

/** Keeps everything in a round cavern where it is nearest to what is in front, and hides what is behind. */
export const createTurntable = (root: T.Object3D) => {
  const parts = [...root.children].map((part) => {
    const holder = new T.Group();
    root.add(holder);
    holder.add(part);
    // Lights stay on: with fewer of them, every shader would have to be made anew.
    const lights: T.Object3D[] = [];
    part.traverse((o) => {
      o.frustumCulled = false;
      if (o instanceof T.Light) lights.push(o);
    });
    return { holder, part, always: lights.length > 0 };
  });
  return {
    turn: (x: number, up: number): void => {
      const far = mix(LAP, HORIZON, clamp(up * 4 - 3, 0, 1));
      parts.forEach(({ holder, part, always }) => {
        part.position.x = nearest(part.position.x, x);
        holder.visible = always || Math.abs(part.position.x - x) < far;
      });
    },
  };
};
export type Turntable = ReturnType<typeof createTurntable>;
