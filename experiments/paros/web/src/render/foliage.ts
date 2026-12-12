// Leaf-card textures for the Blender trees, drawn once on a canvas: transparent except for the
// needles, leaves or leaflets, so a card shows ragged foliage with sky between. Colours are
// close to neutral and bright; the tree's instance colour tints them per species and per tree.

import * as THREE from "three";

const SIZE = 256;

/** A seeded generator, so every visit draws the same foliage. */
const rng = (seed: number): (() => number) => {
  const state = { s: seed >>> 0 };
  return () => {
    state.s = (Math.imul(state.s ^ (state.s >>> 15), 0x2c1b3c6d) + 0x9e3779b9) >>> 0;
    return state.s / 4294967296;
  };
};

const canvas = (draw: (ctx: CanvasRenderingContext2D, rand: () => number) => void, seed: number): THREE.CanvasTexture => {
  const c = document.createElement("canvas");
  c.width = SIZE;
  c.height = SIZE;
  const ctx = c.getContext("2d");
  if (!ctx) throw new Error("2D canvas unavailable");
  ctx.lineCap = "round";
  draw(ctx, rng(seed));
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  // glTF UVs put v = 0 at the image's top.
  t.flipY = false;
  t.anisotropy = 4;
  return t;
};

const grey = (rand: () => number, lo: number, hi: number, warm = 0): string => {
  const v = Math.round(lo + rand() * (hi - lo));
  return `rgb(${v + warm},${v + warm / 2},${v - warm})`;
};

/** Pine: tufts of long needles radiating from twig tips, with the twigs showing. */
const needles = (ctx: CanvasRenderingContext2D, rand: () => number): void => {
  Array.from({ length: 34 }, () => {
    const a = rand() * Math.PI * 2;
    const r = Math.sqrt(rand()) * SIZE * 0.36;
    return [SIZE / 2 + Math.cos(a) * r, SIZE / 2 + Math.sin(a) * r] as const;
  }).forEach(([x, y]) => {
    ctx.strokeStyle = "rgb(92,70,52)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(SIZE / 2 + (x - SIZE / 2) * 0.5, SIZE / 2 + (y - SIZE / 2) * 0.5);
    ctx.lineTo(x, y);
    ctx.stroke();
    Array.from({ length: 30 }).forEach(() => {
      const a = rand() * Math.PI * 2;
      const l = 10 + rand() * 22;
      ctx.strokeStyle = grey(rand, 120, 215);
      ctx.lineWidth = 1.4;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l);
      ctx.stroke();
    });
  });
};

/** Olive: twigs with narrow lance-shaped leaves, dark above and silvery beneath. */
const leaves = (ctx: CanvasRenderingContext2D, rand: () => number): void => {
  Array.from({ length: 14 }).forEach(() => {
    const a = rand() * Math.PI * 2;
    const x0 = SIZE / 2 + (rand() - 0.5) * 40;
    const y0 = SIZE / 2 + (rand() - 0.5) * 40;
    const len = 70 + rand() * 50;
    ctx.strokeStyle = "rgb(95,85,70)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x0 + Math.cos(a) * len, y0 + Math.sin(a) * len);
    ctx.stroke();
    Array.from({ length: 16 }).forEach((_, i) => {
      const t = (i + 1) / 17;
      const side = i % 2 === 0 ? 1 : -1;
      const la = a + side * (0.5 + rand() * 0.5);
      const x = x0 + Math.cos(a) * len * t;
      const y = y0 + Math.sin(a) * len * t;
      ctx.save();
      ctx.translate(x + Math.cos(la) * 8, y + Math.sin(la) * 8);
      ctx.rotate(la);
      ctx.fillStyle = rand() < 0.35 ? grey(rand, 200, 235) : grey(rand, 125, 175);
      ctx.beginPath();
      ctx.ellipse(0, 0, 9 + rand() * 3, 2.4, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    });
  });
};

/** Tamarisk: drooping feathery sprays of tiny scale leaves, very fine and airy. */
const sprays = (ctx: CanvasRenderingContext2D, rand: () => number): void => {
  Array.from({ length: 40 }).forEach(() => {
    const x0 = 20 + rand() * (SIZE - 40);
    const y0 = 10 + rand() * SIZE * 0.4;
    const sway = (rand() - 0.5) * 60;
    const len = 90 + rand() * 90;
    const points = Array.from({ length: 13 }, (_, i) => {
      const t = i / 12;
      return [x0 + sway * t * t, y0 + len * t] as const;
    });
    points.forEach(([x, y], i) => {
      Array.from({ length: 5 }).forEach(() => {
        const a = Math.PI / 2 + (rand() - 0.5) * 2.4;
        const l = 4 + rand() * 9 * (1 - i / 14);
        ctx.strokeStyle = grey(rand, 150, 215);
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l);
        ctx.stroke();
      });
    });
  });
};

/** Date palm frond: u across, v from the base (top of the image) to the tip. A yellowish
 * midrib with stiff leaflets angled towards the tip, longest a third of the way along. */
const leaflets = (ctx: CanvasRenderingContext2D, rand: () => number): void => {
  const mid = SIZE / 2;
  Array.from({ length: 64 }).forEach((_, i) => {
    const y = 6 + i * ((SIZE - 10) / 64);
    const t = y / SIZE;
    const reach = (SIZE / 2 - 4) * Math.sin(Math.PI * Math.min(1, t * 1.15 + 0.08)) * (0.85 + rand() * 0.15);
    [-1, 1].forEach((side) => {
      ctx.strokeStyle = grey(rand, 130, 200, 6);
      ctx.lineWidth = 3 - t * 1.5;
      ctx.beginPath();
      ctx.moveTo(mid, y);
      ctx.lineTo(mid + side * reach, y + reach * (0.5 + rand() * 0.15));
      ctx.stroke();
    });
  });
  ctx.strokeStyle = "rgb(190,170,110)";
  ctx.lineWidth = 6;
  ctx.beginPath();
  ctx.moveTo(mid, 0);
  ctx.lineTo(mid, SIZE);
  ctx.stroke();
};

/** Broadleaf shade tree: dense twigs of broad, rounded leaves (ficus or plane-like), overlapping
 * in a mat with only small gaps, light and dark sides mixed. */
const broadLeaves = (ctx: CanvasRenderingContext2D, rand: () => number): void => {
  Array.from({ length: 10 }).forEach(() => {
    const a = rand() * Math.PI * 2;
    const x0 = SIZE / 2 + (rand() - 0.5) * 60;
    const y0 = SIZE / 2 + (rand() - 0.5) * 60;
    const len = 80 + rand() * 40;
    ctx.strokeStyle = "rgb(90,76,60)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x0, y0);
    ctx.lineTo(x0 + Math.cos(a) * len, y0 + Math.sin(a) * len);
    ctx.stroke();
    Array.from({ length: 9 }).forEach((_, i) => {
      const t = (i + 1) / 10;
      const la = a + (i % 2 === 0 ? 1 : -1) * (0.6 + rand() * 0.6);
      const x = x0 + Math.cos(a) * len * t;
      const y = y0 + Math.sin(a) * len * t;
      ctx.save();
      ctx.translate(x + Math.cos(la) * 14, y + Math.sin(la) * 14);
      ctx.rotate(la);
      ctx.fillStyle = rand() < 0.25 ? grey(rand, 175, 215) : grey(rand, 95, 150);
      ctx.beginPath();
      ctx.ellipse(0, 0, 15 + rand() * 5, 9 + rand() * 3, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    });
  });
};

/** Norfolk Island pine: flat sprays of stiff, curved, closely set branchlets with short awl-shaped
 * needles all along them, dense enough that a tier reads as a dark green shelf. */
const araucariaSprays = (ctx: CanvasRenderingContext2D, rand: () => number): void => {
  Array.from({ length: 9 }).forEach((_, b) => {
    const y0 = 16 + b * ((SIZE - 32) / 8) + (rand() - 0.5) * 8;
    const bow = (rand() - 0.5) * 30;
    const points = Array.from({ length: 17 }, (_, i) => {
      const t = i / 16;
      return [10 + t * (SIZE - 20), y0 + bow * Math.sin(Math.PI * t)] as const;
    });
    ctx.strokeStyle = grey(rand, 120, 160, 4);
    ctx.lineWidth = 3;
    ctx.beginPath();
    points.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y)));
    ctx.stroke();
    points.forEach(([x, y]) => {
      Array.from({ length: 14 }).forEach(() => {
        const a = (rand() < 0.5 ? -1 : 1) * (0.5 + rand() * 0.9);
        const l = 10 + rand() * 12;
        ctx.strokeStyle = grey(rand, 120, 215);
        ctx.lineWidth = 3;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(x + Math.cos(a) * l * 0.5, y + Math.sin(a) * l);
        ctx.stroke();
      });
    });
  });
};

export type Foliage = {
  readonly Pine: THREE.Texture;
  readonly Olive: THREE.Texture;
  readonly Tamarisk: THREE.Texture;
  readonly Palm: THREE.Texture;
  readonly Broadleaf: THREE.Texture;
  readonly Araucaria: THREE.Texture;
};

export const foliage = (): Foliage => ({
  Pine: canvas(needles, 11),
  Olive: canvas(leaves, 23),
  Tamarisk: canvas(sprays, 37),
  Palm: canvas(leaflets, 41),
  Broadleaf: canvas(broadLeaves, 53),
  Araucaria: canvas(araucariaSprays, 67),
});
