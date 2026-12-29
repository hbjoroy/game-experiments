// The still parts of a round cavern: a pillar of malachite with carved windows, rings of catwalks with painted
// borders, icicles, and rails round its foot. Built as a flat strip; bend.ts rolls it up.
import * as T from "three";
import { TessellateModifier } from "three/examples/jsm/modifiers/TessellateModifier.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import { HALF_DECK, deck, railing, runs, type Plan } from "./cave";
import { LAP, addRound, roundNoise } from "./bend";
import { add, clamp, createBatch, loose, paint, random, rockGeometry, solid } from "./kit";
import type { Look } from "./look";

/** Edges short enough to follow the curve. It stops by itself once they are: the limit is only a safeguard. */
const fine = (g: T.BufferGeometry): T.BufferGeometry => new TessellateModifier(1.3, 20).modify(g);
const START = -LAP / 4;

// ── Paint ───────────────────────────────────────────────────────────────────

/** Painted wood: red berries and gold leaves on black, with a scalloped lower edge. */
const flowers = (): T.CanvasTexture =>
  paint(512, 128, (c) => {
    c.fillStyle = "#140a08";
    c.fillRect(0, 0, 512, 92);
    const dot = (x: number, y: number, r: number, color: string): void => {
      c.fillStyle = color;
      c.beginPath();
      c.arc(x, y, r, 0, 7);
      c.fill();
    };
    const leaf = (x: number, y: number, angle: number, color: string): void => {
      c.save();
      c.translate(x, y);
      c.rotate(angle);
      c.fillStyle = color;
      c.beginPath();
      c.ellipse(15, 0, 15, 6, 0, 0, 7);
      c.fill();
      c.restore();
    };
    for (let i = 0; i < 8; i++) dot(32 + i * 64, 90, 31, "#140a08");
    c.fillStyle = "#d9a03a";
    c.fillRect(0, 0, 512, 9);
    c.strokeStyle = "#e0aa40";
    c.lineWidth = 5;
    c.beginPath();
    for (let x = 0; x <= 512; x += 4) c.lineTo(x, 50 + Math.sin((x / 128) * Math.PI * 2) * 17);
    c.stroke();
    for (let x = 0; x < 512; x += 128) {
      ([[32, 66, -0.9], [32, 66, -2.3], [96, 34, 0.9], [96, 34, 2.3]] as const).forEach(([dx, y, angle]) => leaf(x + dx, y, angle, "#e8b84c"));
      ([[60, 0.5], [124, -0.5]] as const).forEach(([dx, angle]) => leaf(x + dx, 50, angle, "#4a8a3a"));
      ([[32, 30], [96, 74]] as const).forEach(([dx, y]) => {
        ([[0, 0], [-13, 7], [13, 7], [0, 15]] as const).forEach(([px, py]) => dot(x + dx + px, y + py - 6, 8.5, "#d8281c"));
        dot(x + dx - 3, y - 9, 2.5, "#ffb060");
      });
    }
    for (let i = 0; i < 8; i++) dot(32 + i * 64, 108, 5, "#e0aa40");
  });

/** A window with a carved frame, as on a log house: once as it looks, once as it glows. */
const windowMap = (glow: boolean): T.CanvasTexture =>
  paint(256, 384, (c) => {
    const [white, blue] = ["#e8f2f0", "#2a78b8"];
    const box = (color: string, x: number, y: number, w: number, h: number): void => {
      c.fillStyle = color;
      c.fillRect(x, y, w, h);
    };
    const shape = (color: string, points: readonly (readonly [number, number])[]): void => {
      c.fillStyle = color;
      c.beginPath();
      points.forEach(([x, y]) => c.lineTo(x, y));
      c.fill();
    };
    const dot = (color: string, x: number, y: number, r: number): void => {
      c.fillStyle = color;
      c.beginPath();
      c.arc(x, y, r, 0, 7);
      c.fill();
    };
    if (glow) {
      box("#101418", 0, 0, 256, 384);
      ([[62, 124, 54], [133, 124, 54], [62, 187, 123], [133, 187, 123]] as const).forEach(([x, y, h]) => box("#ffb050", x, y, 61, h));
      return;
    }
    shape(white, [[18, 104], [128, 14], [238, 104]]);
    for (let i = 0; i < 7; i++) dot(white, 26 + i * 34, 104, 14);
    box(white, 30, 100, 196, 232);
    shape(blue, [[56, 92], [128, 34], [200, 92]]);
    dot(white, 128, 72, 15);
    for (let i = 0; i < 8; i++) dot(white, 128 + Math.cos(i * 0.785) * 17, 72 + Math.sin(i * 0.785) * 17, 5);
    for (let y = 124; y < 330; y += 26) [44, 212].forEach((x) => shape("#c8402c", [[x, y - 10], [x + 8, y], [x, y + 10], [x - 8, y]]));
    for (let i = 0; i < 8; i++) dot(white, 30 + i * 28, 336, 15);
    box(blue, 20, 322, 216, 9);
    const light = c.createRadialGradient(128, 200, 5, 128, 210, 110);
    light.addColorStop(0, "#fff0c0");
    light.addColorStop(1, "#f09a38");
    c.fillStyle = light;
    c.fillRect(62, 124, 132, 186);
    box(white, 123, 124, 10, 186);
    box(white, 62, 178, 132, 9);
  });

// ── Stone ───────────────────────────────────────────────────────────────────

/** The surface of the pillar: it steps back with every ring of catwalks, and is never quite even. */
const wallZ = (x: number, y: number): number =>
  -1.05 - clamp(y, 0, 12) / 6 - (roundNoise(x, y, 0, 0.42, 40) - 0.5) * 1.1 - (roundNoise(x, y, 0, 1.3, 47) - 0.5) * 0.35;
/** Below the rails, down to the ice of the lake. */
const footZ = (x: number, y: number): number => 0.9 - (roundNoise(x, y, 0, 0.7, 9) - 0.5) * 0.8;

const surface = (y0: number, y1: number, z: (x: number, y: number) => number): T.BufferGeometry => {
  const g = new T.PlaneGeometry(LAP, y1 - y0, 224, Math.round((y1 - y0) * 3)).translate(START + LAP / 2, (y0 + y1) / 2, 0);
  const [p, uv] = [g.getAttribute("position"), g.getAttribute("uv")];
  for (let i = 0; i < p.count; i++) {
    p.setZ(i, z(p.getX(i), p.getY(i)));
    uv.setXY(i, p.getX(i) / 16, p.getY(i) / 16);
  }
  g.computeVertexNormals();
  return g;
};

const stone = (parent: T.Object3D, look: Look): void => {
  const skin = look.standard({ map: look.malachite(), roughness: 0.6, metalness: 0.05, envMapIntensity: 0.3 });
  addRound(parent, surface(-0.4, 19, wallZ), skin);
  addRound(parent, surface(-4, -1.3, footZ), skin);
  const ledge = rockGeometry([START, START + LAP], [-1.5, 0], [-1.6, 1.35], 0.2, (x, y, z, seed) => roundNoise(x, y, z, 1.3, seed));
  addRound(parent, ledge, look.standard({ color: 0x24443c, roughness: 0.9, flatShading: true }));
};

// ── Things on it ────────────────────────────────────────────────────────────

/** Rails for the ore cart, all the way round. */
const rails = (look: Look) => {
  const b = createBatch();
  for (let i = 0; i < LAP; i++) [-0.35, 0.35].forEach((z) => b.box(look.steel, START + i, START + i + 1, 0, 0.06, z - 0.04, z + 0.04, 1));
  for (let i = 0; i < LAP / 0.8; i++) b.box(look.wood, START + 0.2 + i * 0.8, START + 0.46 + i * 0.8, -0.02, 0.02, -0.6, 0.6, 1);
  return b;
};

const catwalks = (parent: T.Object3D, look: Look, plan: Plan): void => {
  const b = rails(look);
  const floors = runs(plan, (code, _, row) => code === 1 && row < 15);
  floors.forEach((run) => {
    deck(b, look, plan, run);
    railing(b, look, plan, run);
  });
  b.merged().forEach(([material, g]) => addRound(parent, fine(g), material));
  // Their painted borders hang in front.
  const map = flowers();
  const borders = floors.map(({ row, from, to }) => {
    const g = new T.PlaneGeometry(to - from, 0.62, to - from, 1).translate((plan.left(from) + plan.left(to)) / 2, plan.top(row) - 0.3, plan.z(row) + HALF_DECK + 0.025);
    const [p, uv] = [g.getAttribute("position"), g.getAttribute("uv")];
    for (let i = 0; i < p.count; i++) uv.setX(i, p.getX(i) / 2.5);
    return g;
  });
  addRound(parent, mergeGeometries(borders), look.standard({ map, roughness: 0.35, alphaTest: 0.5, side: T.DoubleSide, emissive: 0xffffff, emissiveMap: map, emissiveIntensity: 0.35 }));
};

/** Column and height of the windows, clear of everything there is to pick up. */
const WINDOWS = [
  [9, 1.55], [24, 1.5], [41.6, 1.55], [49.8, 1.5], [62, 1.6],
  [15.5, 4.5], [30.6, 4.5], [44.3, 4.5], [57.6, 4.6],
  [20.5, 7.6], [34.8, 7.7], [47.4, 7.6], [57.4, 7.6],
  [0, 10.5], [27.4, 10.5], [40.8, 10.6], [52.8, 10.5],
] as const;

const windows = (parent: T.Object3D, look: Look, plan: Plan): void => {
  const pane = look.standard({ map: windowMap(false), alphaTest: 0.5, color: 0xa8b0b0, roughness: 0.8, emissive: 0xffffff, emissiveMap: windowMap(true), emissiveIntensity: 0.62, side: T.DoubleSide });
  const glow = look.halo(0xffa040, 0.1);
  WINDOWS.forEach(([col, y]) => {
    const x = plan.left(col);
    // In front of the most forward bit of stone behind it.
    const z = Math.max(...[-0.6, 0, 0.6].flatMap((dx) => [-0.7, 0, 0.7].map((dy) => wallZ(x + dx, y + dy)))) + 0.06;
    const root = add(parent, new T.Group(), x, y, z);
    solid(root, new T.BoxGeometry(1.24, 1.5, 0.1), look.wood, 0, -0.12, -0.03);
    solid(root, new T.PlaneGeometry(1.6, 2.4), pane, 0, 0, 0.04);
    add(root, new T.Sprite(glow), 0, -0.1, 0.3).scale.setScalar(3.4);
  });
};

/** Under the top of the shaft, and from the ledge over the lake. */
const icicles = (parent: T.Object3D, look: Look): void => {
  const r = random(5);
  const spikes = [...Array(200)].map(() => {
    const [x, y, h] = [START + r() * LAP, r() < 0.66 ? 15.2 : -1.35, 0.3 + r() * r() * 1.6];
    return loose(new T.ConeGeometry(0.05 + h * 0.06, h, 5, 1, true).rotateX(Math.PI).translate(x, y - h / 2, y < 0 ? 1.15 : wallZ(x, 14) + 0.6 + r() * 0.5));
  });
  addRound(parent, mergeGeometries(spikes), look.standard({ color: 0xbfeeff, roughness: 0.08, metalness: 0.1, transparent: true, opacity: 0.75, emissive: 0x2a88a0, emissiveIntensity: 0.35 }), "NoShadow");
};

export const createTower = (parent: T.Object3D, look: Look, plan: Plan): void => {
  stone(parent, look);
  catwalks(parent, look, plan);
  windows(parent, look, plan);
  icicles(parent, look);
};
