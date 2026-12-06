// Procedural, tileable textures drawn on canvases: no image assets to license or download.
// Every generator is deterministic (seeded hash noise), so the town looks the same each visit.

import * as THREE from "three";

type Rgb = readonly [number, number, number];

// --- noise ---------------------------------------------------------------------------------

const hash = (x: number, y: number, seed: number): number => {
  const h = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453123;
  return h - Math.floor(h);
};

const smooth = (t: number): number => t * t * (3 - 2 * t);

/** Random lattice values for one (period, seed), computed once: the noise inner loop is hot. */
const lattices = new Map<string, Float32Array>();
const lattice = (period: number, seed: number): Float32Array => {
  const key = `${period}:${seed}`;
  const cached = lattices.get(key);
  if (cached) return cached;
  const table = Float32Array.from({ length: period * period }, (_, k) => hash(k % period, Math.floor(k / period), seed));
  lattices.set(key, table);
  return table;
};

/** Periodic value noise in [0, 1): tiles every `period` lattice cells. */
const valueNoise = (x: number, y: number, period: number, seed: number): number => {
  const table = lattice(period, seed);
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const fx = smooth(x - xi);
  const fy = smooth(y - yi);
  const x0 = ((xi % period) + period) % period;
  const y0 = ((yi % period) + period) % period;
  const x1 = (x0 + 1) % period;
  const y1 = (y0 + 1) % period;
  const a = table[y0 * period + x0] ?? 0;
  const b = table[y0 * period + x1] ?? 0;
  const c = table[y1 * period + x0] ?? 0;
  const d = table[y1 * period + x1] ?? 0;
  return a + (b - a) * fx + (c - a) * fy + (a - b - c + d) * fx * fy;
};

/** Fractal noise, tileable over a texture of `size` pixels. */
const fbm = (px: number, py: number, size: number, baseCells: number, octaves: number, seed: number): number => {
  // Hot loop (runs per pixel): plain accumulation instead of array combinators.
  let sum = 0;
  for (let o = 0; o < octaves; o++) {
    const cells = baseCells * 2 ** o;
    sum += valueNoise((px / size) * cells, (py / size) * cells, cells, seed + o) / 2 ** o;
  }
  return sum / (2 - 2 ** (1 - octaves));
};

// --- canvas helpers ------------------------------------------------------------------------

const paint = (size: number, pixel: (x: number, y: number) => Rgb): HTMLCanvasElement => {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("2D canvas unavailable");
  const img = ctx.createImageData(size, size);
  for (let y = 0; y < size; y++) {
    for (let x = 0; x < size; x++) {
      const [r, g, b] = pixel(x, y);
      const i = (y * size + x) * 4;
      img.data[i] = r;
      img.data[i + 1] = g;
      img.data[i + 2] = b;
      img.data[i + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  return canvas;
};

/** Evaluate a scalar field once per pixel so colour and bump maps can share it. */
const field = (size: number, f: (x: number, y: number) => number): ((x: number, y: number) => number) => {
  const values = new Float32Array(size * size);
  for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) values[y * size + x] = f(x, y);
  return (x, y) => values[(((y % size) + size) % size) * size + (((x % size) + size) % size)] ?? 0;
};

const toTexture = (canvas: HTMLCanvasElement, colour: boolean): THREE.CanvasTexture => {
  const t = new THREE.CanvasTexture(canvas);
  t.wrapS = THREE.RepeatWrapping;
  t.wrapT = THREE.RepeatWrapping;
  t.anisotropy = 8;
  t.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  return t;
};

const mix = (a: Rgb, b: Rgb, t: number): Rgb => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const shade = (c: Rgb, k: number): Rgb => [c[0] * k, c[1] * k, c[2] * k];
const grey = (v: number): Rgb => [v, v, v];

export type Surface = { readonly map: THREE.Texture; readonly bump: THREE.Texture };

// --- whitewashed lime plaster --------------------------------------------------------------

export const plaster = (tint: Rgb = [246, 244, 238]): Surface => {
  const size = 512;
  const height = field(size, (x, y) => fbm(x, y, size, 6, 5, 3) * 0.6 + fbm(x, y, size, 40, 2, 9) * 0.4);
  const map = paint(size, (x, y) => {
    const h = height(x, y);
    const stain = Math.max(0, fbm(x, y, size, 3, 3, 21) - 0.62) * 1.6;
    return shade(mix(tint, [214, 206, 190], stain), 0.92 + h * 0.08);
  });
  const bump = paint(size, (x, y) => grey(height(x, y) * 255));
  return { map: toTexture(map, true), bump: toTexture(bump, false) };
};

// --- castle masonry: irregular courses of marble and stone ----------------------------------

export const masonry = (): Surface => {
  const size = 512;
  const rows = 8;
  const cell = (x: number, y: number): { readonly edge: number; readonly id: number } => {
    const row = Math.floor((y / size) * rows);
    const v = ((y / size) * rows) % 1;
    const offset = hash(row, 0, 5) * size;
    const cols = 4 + Math.floor(hash(row, 1, 5) * 3);
    const u = ((((x + offset) % size) / size) * cols) % 1;
    const col = Math.floor(((((x + offset) % size) / size) * cols));
    const edge = Math.min(u, 1 - u, (v * cols) / rows * 2, ((1 - v) * cols) / rows * 2);
    return { edge, id: hash(row, col, 11) };
  };
  const map = paint(size, (x, y) => {
    const { edge, id } = cell(x, y);
    const base: Rgb = id > 0.75 ? [228, 224, 214] : mix([168, 146, 118], [196, 178, 150], id);
    const n = fbm(x, y, size, 16, 4, 2);
    return edge < 0.03 ? [120, 108, 92] : shade(base, 0.85 + n * 0.25);
  });
  const bump = paint(size, (x, y) => {
    const { edge } = cell(x, y);
    return grey(Math.min(1, edge * 12) * 200 + fbm(x, y, size, 24, 3, 4) * 55);
  });
  return { map: toTexture(map, true), bump: toTexture(bump, false) };
};

// --- Cycladic paving: dark flagstones with whitewashed joints ------------------------------

type PavingStyle = {
  readonly grid: number;
  readonly stoneA: Rgb;
  readonly stoneB: Rgb;
  readonly joint: Rgb;
  readonly jointWidth: number;
};

/** Parikia's streets: dark slate flagstones outlined in whitewash. */
export const CYCLADIC: PavingStyle = { grid: 7, stoneA: [92, 98, 100], stoneB: [140, 136, 124], joint: [238, 236, 228], jointWidth: 0.07 };
/** Squares and open ground: pale limestone slabs with grey joints. */
export const LIMESTONE: PavingStyle = { grid: 5, stoneA: [196, 188, 170], stoneB: [222, 214, 196], joint: [150, 146, 136], jointWidth: 0.035 };

export const paving = (style: PavingStyle = CYCLADIC): Surface => {
  const size = 512;
  const grid = style.grid;
  const point = (i: number, j: number): readonly [number, number] => {
    const wi = ((i % grid) + grid) % grid;
    const wj = ((j % grid) + grid) % grid;
    return [(i + 0.15 + hash(wi, wj, 1) * 0.7) / grid, (j + 0.15 + hash(wi, wj, 2) * 0.7) / grid];
  };
  // Worley noise: distance to nearest and second-nearest feature point, plus the nearest cell id.
  // Hot loop (runs per pixel): plain loops, no allocation.
  const worley = (x: number, y: number): { readonly f1: number; readonly f2: number; readonly id: number } => {
    const u = x / size;
    const v = y / size;
    const ci = Math.floor(u * grid);
    const cj = Math.floor(v * grid);
    let f1 = Infinity;
    let f2 = Infinity;
    let id = 0;
    for (let di = -1; di <= 1; di++) {
      for (let dj = -1; dj <= 1; dj++) {
        const [px, py] = point(ci + di, cj + dj);
        const d = Math.hypot(px - u, py - v) * grid;
        if (d < f1) {
          f2 = f1;
          f1 = d;
          id = hash((((ci + di) % grid) + grid) % grid, (((cj + dj) % grid) + grid) % grid, 7);
        } else if (d < f2) {
          f2 = d;
        }
      }
    }
    return { f1, f2, id };
  };
  const cells = Array.from({ length: size * size }, (_, k) => worley(k % size, Math.floor(k / size)));
  const at = (x: number, y: number): { readonly f1: number; readonly f2: number; readonly id: number } =>
    cells[y * size + x] ?? { f1: 0, f2: 1, id: 0 };
  const map = paint(size, (x, y) => {
    const { f1, f2, id } = at(x, y);
    const joint = f2 - f1;
    const n = fbm(x, y, size, 20, 4, 6);
    const stone: Rgb = mix(style.stoneA, style.stoneB, id);
    if (joint < style.jointWidth) return shade(style.joint, 0.9 + n * 0.1);
    return shade(stone, 0.8 + n * 0.35 - f1 * 0.08);
  });
  const bump = paint(size, (x, y) => {
    const { f1, f2 } = at(x, y);
    const joint = f2 - f1;
    return grey(Math.min(1, joint * 6) * 180 + fbm(x, y, size, 30, 3, 8) * 60 - f1 * 20);
  });
  return { map: toTexture(map, true), bump: toTexture(bump, false) };
};

// --- asphalt -------------------------------------------------------

export const asphalt = (): Surface => {
  const size = 256;
  const h = (x: number, y: number): number => fbm(x, y, size, 32, 3, 51) * 0.5 + hash(x, y, 2) * 0.5;
  const map = paint(size, (x, y) => grey(62 + h(x, y) * 34));
  const bump = paint(size, (x, y) => grey(h(x, y) * 255));
  return { map: toTexture(map, true), bump: toTexture(bump, false) };
};

// --- painted wooden shutters (vertical slats), tinted per instance -------------------------

export const shutters = (): THREE.Texture => {
  const size = 128;
  const canvas = paint(size, (x, y) => {
    const slat = (x % 16) / 16;
    const groove = slat < 0.1 ? 0.6 : 1;
    const frame = x < 8 || x > size - 9 || y < 8 || y > size - 9 || Math.abs(y - size / 2) < 3 ? 0.85 : 1;
    const grain = 0.88 + fbm(x, y * 0.2, size, 8, 3, 13) * 0.12;
    return grey(255 * groove * frame * grain);
  });
  return toTexture(canvas, true);
};

// --- water normals for three's Water shader ------------------------------------------------

export const waterNormals = (): THREE.Texture => {
  const size = 256;
  const height = field(size, (x, y) => fbm(x, y, size, 4, 5, 77));
  const canvas = paint(size, (x, y) => {
    const s = 3.0;
    const dx = (height(x + 1, y) - height(x - 1, y)) * s;
    const dy = (height(x, y + 1) - height(x, y - 1)) * s;
    const len = Math.hypot(dx, dy, 1);
    return [((-dx / len) * 0.5 + 0.5) * 255, ((-dy / len) * 0.5 + 0.5) * 255, ((1 / len) * 0.5 + 0.5) * 255];
  });
  return toTexture(canvas, false);
};

// --- natural ground: land cover beyond the town ----------------------------------------------

/** Stony dry earth, the base under scrub, pines and grass. Its height doubles as their shared bump. */
const earthHeight = (size: number): ((x: number, y: number) => number) =>
  field(size, (x, y) => {
    const pebbles = Math.max(0, fbm(x, y, size, 48, 2, 31) - 0.55) * 2.2;
    return fbm(x, y, size, 6, 4, 33) * 0.5 + pebbles * 0.5;
  });

const natural = (size: number, pixel: (x: number, y: number, h: number) => Rgb): Surface => {
  const height = earthHeight(size);
  const map = paint(size, (x, y) => pixel(x, y, height(x, y)));
  const bump = paint(size, (x, y) => grey(height(x, y) * 255));
  return { map: toTexture(map, true), bump: toTexture(bump, false) };
};

/** Phrygana: pale stony earth with grey-green tufts of thyme and sage. */
export const scrub = (): Surface =>
  natural(256, (x, y, h) => {
    const tufts = Math.max(0, fbm(x, y, 256, 14, 3, 41) - 0.52) * 3.2;
    const earth = mix([176, 158, 126], [204, 190, 160], h);
    return shade(mix(earth, [104, 112, 78], Math.min(1, tufts)), 0.86 + fbm(x, y, 256, 30, 2, 43) * 0.2);
  });

/** Mediterranean grass by midsummer: more straw than green, greener in patches. */
export const grass = (): Surface =>
  natural(256, (x, y, h) => {
    const green = fbm(x, y, 256, 5, 3, 51);
    const blades = hash(x, y, 53) * 0.25;
    const base = mix([176, 162, 98], [108, 128, 62], Math.min(1, green * 1.3));
    return shade(base, 0.78 + blades + h * 0.12);
  });

/** Fine beach sand with faint ripples. */
export const sand = (): Surface =>
  natural(256, (x, y, h) => {
    const ripple = Math.sin((y / 256) * Math.PI * 2 * 14 + fbm(x, y, 256, 4, 2, 61) * 6) * 0.04;
    return shade([226, 208, 168], 0.92 + ripple + hash(x, y, 63) * 0.08 - h * 0.06);
  });

/** Pine-grove floor: rust-brown needles over dark earth. */
export const needles = (): Surface =>
  natural(256, (x, y, h) => {
    const litter = fbm(x, y, 256, 24, 3, 71);
    return shade(mix([104, 90, 70], [148, 120, 86], litter), 0.8 + h * 0.2 + hash(x, y, 73) * 0.12);
  });
