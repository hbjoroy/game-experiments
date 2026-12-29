// Small pure helpers shared by the 3D view and the modern sound. No three.js in here: the sound is
// part of the main bundle.

export const clamp = (v: number, lo: number, hi: number): number => Math.min(hi, Math.max(lo, v));
export const mix = (a: number, b: number, t: number): number => a + (b - a) * t;
export const smooth = (lo: number, hi: number, v: number): number => {
  const t = clamp((v - lo) / (hi - lo), 0, 1);
  return t * t * (3 - 2 * t);
};
/** Frame-rate independent easing towards a target; `rate` is per second. */
export const ease = (from: number, to: number, rate: number, dt: number): number => mix(to, from, Math.exp(-rate * dt));

/** Repeatable randomness: scenery looks the same on every visit. */
export const random = (seed: number): (() => number) => {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
};

const lattice = (x: number, y: number, z: number): number => {
  const n = Math.sin(x * 127.1 + y * 311.7 + z * 74.7) * 43758.5453;
  return n - Math.floor(n);
};
/** Smooth value noise in [0, 1). */
export const noise3 = (x: number, y: number, z: number): number => {
  const [ix, iy, iz] = [Math.floor(x), Math.floor(y), Math.floor(z)];
  const s = (v: number) => v * v * (3 - 2 * v);
  const [fx, fy, fz] = [s(x - ix), s(y - iy), s(z - iz)];
  const at = (dx: number, dy: number, dz: number) => lattice(ix + dx, iy + dy, iz + dz);
  const edge = (dy: number, dz: number) => mix(at(0, dy, dz), at(1, dy, dz), fx);
  return mix(mix(edge(0, 0), edge(1, 0), fy), mix(edge(0, 1), edge(1, 1), fy), fz);
};
