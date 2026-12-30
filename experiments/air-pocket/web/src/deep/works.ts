// The machine hall on top of a mine, and the evening outside it: brick, tall windows, steel and great wheels.
// Heights here are above the bottom of the mine; `createWorks` puts it all on its place.
import * as T from "three";
import { HALF_DECK, runs, type Plan } from "./cave";
import { add, createBatch, loose, mix, paint, random, solid, type Batch } from "./kit";
import type { Look } from "./look";

/** The floor of the hall, its back wall, where the roof begins, how high that is, and how far to each side its walls are. */
export const HALL = { floor: 15, back: -20.5, eaves: 29.4, ridge: 4.2, half: 15.05 } as const;
/** How far to each side of the middle the shaft goes. */
export const SHAFT = 2;
/** How far in something in the shaft is, by its height: along the slope of the terraces. */
export const slant = (y: number): number => (-2 * y) / 3;

// ── Brick ───────────────────────────────────────────────────────────────────

/** Courses of brick, once as colour and once as height. */
const brickMap = (height: boolean) =>
  paint(512, 512, (c) => {
    const r = random(9);
    c.fillStyle = height ? "#202020" : "#3b2a26";
    c.fillRect(0, 0, 512, 512);
    for (let row = 0; row < 32; row++)
      for (let i = -1; i < 9; i++) {
        const [v, w] = [r(), r()];
        const grey = 150 + v * 60;
        c.fillStyle = height ? `rgb(${grey},${grey},${grey})` : `hsl(${10 + v * 9},${48 + v * 14}%,${23 + w * 12}%)`;
        c.fillRect(i * 64 + (row % 2) * 32 + 1.5, row * 16 + 1.5, 61, 13);
      }
  }, !height);

/** Texture coordinates from position, for shapes too big for a batch. */
const papered = (g: T.BufferGeometry, scale: number): T.BufferGeometry => {
  const [uv, p, n] = [g.getAttribute("uv"), g.getAttribute("position"), g.getAttribute("normal")];
  for (let i = 0; i < uv.count; i++) {
    const [side, flat] = [Math.abs(n.getX(i)) > 0.7, Math.abs(n.getY(i)) > 0.7];
    uv.setXY(i, (side ? p.getZ(i) : p.getX(i)) * scale, (flat ? p.getZ(i) : p.getY(i)) * scale);
  }
  return g;
};

type Window = { readonly x: number; readonly half: number; readonly sill: number; readonly spring: number };
const WINDOWS: readonly Window[] = [-12, -6.9, 0, 6.9, 12].map((x) => (x === 0 ? { x, half: 2.1, sill: 16.2, spring: 23.6 } : { x, half: 1.7, sill: 16.2, spring: 25.4 }));

/** The outline of a window with a round top, `wider` all round. */
const outline = <P extends T.Path>(path: P, { x, half, sill, spring }: Window, wider = 0): P => {
  const w = half + wider;
  path.moveTo(x - w, sill - wider);
  path.lineTo(x - w, spring);
  path.absarc(x, spring, w, Math.PI, 0, true);
  path.lineTo(x + w, sill - wider);
  path.closePath();
  return path;
};

const eveningMap = () =>
  paint(8, 256, (c) => {
    const g = c.createLinearGradient(0, 0, 0, 256);
    ([[0, "#5f86c8"], [0.45, "#d8a8a0"], [0.75, "#ffc070"], [1, "#ff9a50"]] as const).forEach(([at, color]) => g.addColorStop(at, color));
    c.fillStyle = g;
    c.fillRect(0, 0, 8, 256);
  });

const walls = (root: T.Object3D, b: Batch, look: Look): void => {
  const brick = look.standard({ map: brickMap(false), bumpMap: brickMap(true), bumpScale: 2, roughness: 0.85 });
  const pale = look.standard({ color: 0xbfae94, roughness: 0.9 });
  const half = HALL.half + 0.9;
  const gable = new T.Shape([new T.Vector2(-half, 14.4), new T.Vector2(half, 14.4), new T.Vector2(half, HALL.eaves), new T.Vector2(0, HALL.eaves + HALL.ridge), new T.Vector2(-half, HALL.eaves)]);
  WINDOWS.forEach((w) => gable.holes.push(outline(new T.Path(), w)));
  solid(root, papered(new T.ExtrudeGeometry(gable, { depth: 0.9, bevelEnabled: false, curveSegments: 20 }), 0.2).translate(0, 0, HALL.back - 0.9), brick);
  [-1, 1].forEach((side) => solid(root, papered(new T.BoxGeometry(0.9, HALL.eaves - 14, 21), 0.2), brick, side * (HALL.half + 0.45), (HALL.eaves + 14) / 2, HALL.back + 10.4));

  const panes = new T.MeshBasicMaterial({ map: eveningMap(), color: new T.Color(1.2, 1.2, 1.2), fog: false });
  const glass = [0xf0b040, 0x2f9a78].map((color) => new T.MeshBasicMaterial({ color, transparent: true, opacity: 0.8, fog: false }));
  WINDOWS.forEach((w) => {
    const frame = outline(new T.Shape(), w, 0.42);
    frame.holes.push(outline(new T.Path(), w));
    b.add(pale, new T.ExtrudeGeometry(frame, { depth: 0.22, bevelEnabled: false, curveSegments: 20 }), 0, 0, HALL.back);
    const [left, right, top] = [w.x - w.half, w.x + w.half, w.spring + w.half];
    add(root, new T.Mesh(new T.PlaneGeometry(w.half * 2, top - w.sill), panes), w.x, (w.sill + top) / 2, HALL.back - 0.86);
    for (let x = left + 0.7; x < right - 0.1; x += 0.7) b.box(look.dark, x - 0.045, x + 0.045, w.sill, top, HALL.back - 0.5, HALL.back - 0.4);
    for (let y = w.sill + 1; y < top; y += 1) b.box(look.dark, left, right, y - 0.035, y + 0.035, HALL.back - 0.5, HALL.back - 0.4);
    // A fan of green and gold glass at the top.
    glass.forEach((material, k) =>
      [...Array(9).keys()].filter((i) => i % 2 === k).forEach((i) => {
        const angle = ((i + 0.5) / 9) * Math.PI;
        add(root, new T.Mesh(new T.CircleGeometry(w.half * 0.98, 3, angle - 0.16, 0.32), material), w.x, w.spring, HALL.back - 0.6);
      }));
  });
};

// ── Floor, posts and roof ───────────────────────────────────────────────────

const floorMap = () =>
  paint(256, 256, (c) => {
    for (let i = 0; i < 8; i++)
      for (let j = 0; j < 8; j++) {
        c.fillStyle = (i + j) % 2 === 0 ? "#3c3f46" : "#7c6048";
        c.fillRect(i * 32, j * 32, 32, 32);
        c.strokeStyle = "#1c1a18";
        c.lineWidth = 2;
        c.strokeRect(i * 32, j * 32, 32, 32);
      }
  });

/** The floor the hall stands on, which is also the roof of the mine. `front`: how far out it comes. */
const flooring = (b: Batch, look: Look, front: number): void => {
  const tiles = look.standard({ map: floorMap(), roughness: 0.4, metalness: 0.1 });
  const { floor: y, back, half } = HALL;
  b.box(tiles, -SHAFT, SHAFT, y - 0.6, y, back, slant(y) - 3.4, 0.35);
  ([[-half, -SHAFT], [SHAFT, half]] as const).forEach(([x0, x1]) => {
    b.box(tiles, x0, x1, y - 0.6, y, back, front, 0.35);
    b.box(look.painted, x0, x1, y - 0.28, y + 0.015, front, front + 0.08);
    b.box(look.steel, x0, x1, y - 0.98, y - 0.28, front - 0.3, front + 0.04);
    for (let x = x0 + 0.4; x < x1; x += 0.8) b.add(look.steel, new T.SphereGeometry(0.07, 6, 5), x, y - 0.62, front + 0.05);
    // Mind the shaft.
    const edge = x0 === -half ? x1 : x0;
    b.box(look.hazard, Math.min(edge, edge - Math.sign(edge) * -0.3), Math.max(edge, edge + Math.sign(edge) * 0.3), y - 0.01, y + 0.02, slant(y) - 1.4, front + 0.03);
  });
};

const steelwork = (root: T.Object3D, b: Batch, look: Look, plan: Plan, base: number): void => {
  const { floor, eaves, ridge, back, half } = HALL;
  // Columns along the back wall.
  [-half + 0.4, -9.4, -4.3, 4.3, 9.4, half - 0.4].forEach((x) => {
    const z = back + 0.6;
    b.box(look.steel, x - 0.24, x + 0.24, floor, eaves + 0.4, z - 0.09, z + 0.09);
    [-0.29, 0.29].forEach((dx) => b.box(look.steel, x + dx - 0.05, x + dx + 0.05, floor, eaves + 0.4, z - 0.3, z + 0.3));
  });
  // Posts under the catwalks.
  runs(plan, (code, _, row) => row < 12 && (code === 1 || (code >= 8 && code <= 15))).forEach(({ row, from, to }) => {
    const [y, z] = [plan.top(row) - base, plan.z(row) - HALF_DECK + 0.05];
    const posts = Math.max(1, Math.round((to - from) / 6));
    [...Array(posts + 1).keys()].forEach((i) => {
      const x = mix(plan.left(from) + 0.12, plan.left(to) - 0.12, i / posts);
      b.box(look.dark, x - 0.09, x + 0.09, floor, y - 0.1, z - 0.09, z + 0.09);
      b.bar(look.dark, [x, y - 1.1, z], [x, y - 0.15, z + HALF_DECK * 1.6], 0.05, 6);
    });
  });
  // Trusses, and the roof on them.
  [-19, -14.5, -10, -5.5].forEach((z) => {
    [-1, 1].forEach((side) => {
      const at = (t: number, up: number): T.Vector3Tuple => [side * half * t, eaves + up * ridge, z];
      b.bar(look.steel, at(1, 0), at(0, 1), 0.16);
      b.bar(look.steel, at(0.5, 0), at(0.5, 0.5), 0.08);
      b.bar(look.steel, at(0.5, 0), at(0, 1), 0.08);
      b.bar(look.steel, at(0.75, 0.25), at(0.5, 0), 0.07);
    });
    b.bar(look.steel, [-half, eaves, z], [half, eaves, z], 0.13);
  });
  const slates = look.standard({ color: 0x2e3238, roughness: 0.6 });
  const lean = Math.atan2(ridge, half + 0.9);
  [-1, 1].forEach((side) => {
    const roof = solid(root, new T.BoxGeometry((half + 1.6) / Math.cos(lean), 0.3, 21.5), slates, side * ((half + 1.6) / 2), eaves + ridge / 2 + 0.2, back + 10.4);
    roof.rotation.z = -side * lean;
  });
};

// ── Wheels ──────────────────────────────────────────────────────────────────

/** A spoked wheel around its own middle. */
const wheel = (parent: T.Object3D, rim: T.Material, trim: T.Material, [x, y, z]: T.Vector3Tuple, r: number): T.Group => {
  const root = add(parent, new T.Group(), x, y, z);
  const b = createBatch();
  const hub = (radius: number, deep: number) => new T.CylinderGeometry(radius, radius, deep, 20);
  b.add(rim, new T.TorusGeometry(r, r * 0.062, 10, 56), 0, 0, 0);
  b.add(trim, new T.TorusGeometry(r * 0.93, r * 0.02, 8, 56), 0, 0, 0);
  b.add(rim, hub(r * 0.13, 1), 0, 0, 0, { rx: Math.PI / 2 });
  b.add(trim, hub(r * 0.07, 1.2), 0, 0, 0, { rx: Math.PI / 2 });
  [...Array(8).keys()].forEach((i) => {
    const angle = (i / 8) * Math.PI * 2;
    b.add(rim, new T.CylinderGeometry(r * 0.028, r * 0.045, r * 0.9, 8), -Math.sin(angle) * r * 0.5, Math.cos(angle) * r * 0.5, 0, { rz: angle });
  });
  b.build(root);
  return root;
};

// ── Outside ─────────────────────────────────────────────────────────────────

const skyMap = () =>
  paint(16, 512, (c) => {
    const g = c.createLinearGradient(0, 0, 0, 512);
    ([[0, "#0d1530"], [0.45, "#33406e"], [0.72, "#b06a62"], [0.88, "#f0a050"], [1, "#ffcf80"]] as const).forEach(([at, color]) => g.addColorStop(at, color));
    c.fillStyle = g;
    c.fillRect(0, 0, 16, 512);
  });

/** Works, chimneys and pit towers against the evening sky. */
const town = (root: T.Object3D): void => {
  const flat = new T.MeshBasicMaterial({ color: 0x3a2a40, fog: false });
  const b = createBatch();
  const [ground, z] = [13, -45];
  const block = (x: number, w: number, h: number): void => b.box(flat, x - w / 2, x + w / 2, ground, ground + h, z - 1, z + 1);
  const chimney = (x: number, h: number): void => b.add(flat, new T.CylinderGeometry(0.55, 1, h, 10), x, ground + h / 2, z);
  const sheds = (x: number, n: number, h: number): void => {
    block(x + n * 1.5, n * 3, h);
    const roof = new T.Shape([new T.Vector2(0, 0), new T.Vector2(3, 0), new T.Vector2(0, 1.8)]);
    [...Array(n).keys()].forEach((i) => b.add(flat, new T.ExtrudeGeometry(roof, { depth: 1, bevelEnabled: false }), x + i * 3, ground + h, z));
  };
  const gasometer = (x: number, r: number, h: number): void => {
    b.add(flat, new T.CylinderGeometry(r, r, h, 24), x, ground + h / 2, z - 1);
    b.add(flat, new T.SphereGeometry(r, 20, 8, 0, Math.PI * 2, 0, Math.PI / 2).scale(1, 0.3, 1), x, ground + h, z - 1);
  };
  const tower = (x: number, h: number): void =>
    [-1, 1].forEach((side) => {
      const leg = (t: number): T.Vector3Tuple => [x + side * mix(2.4, 0.7, t), ground + h * t, z];
      const other = (t: number): T.Vector3Tuple => [x - side * mix(2.4, 0.7, t), ground + h * t, z];
      b.bar(flat, leg(0), leg(1), 0.2, 5);
      [0, 1, 2, 3].forEach((i) => b.bar(flat, leg(i / 4), other((i + 1) / 4), 0.1, 4));
      b.add(flat, new T.TorusGeometry(1.1, 0.16, 6, 24), x + side * 1.2, ground + h + 0.8, z);
    });
  sheds(-47, 4, 5);
  ([[-33, 15], [-30, 12], [41, 14]] as const).forEach(([x, h]) => chimney(x, h));
  tower(-54, 15);
  tower(47, 17);
  block(-29, 7, 6);
  block(41, 5, 5);
  gasometer(33, 4.5, 10);
  sheds(51, 4, 4);
  b.build(root);
  add(root, new T.Mesh(new T.PlaneGeometry(340, 90), new T.MeshBasicMaterial({ map: skyMap(), fog: false })), 0, 52, -60);
};

/** The tower over the shaft that the ropes of the lift run from. */
const headframe = (root: T.Object3D, look: Look): readonly T.Group[] => {
  const red = look.metal(0x6a3428, 0.6, 0.6);
  const b = createBatch();
  const [foot, top, z] = [31, 36.5, -8];
  [-2.2, 2.2].forEach((dz) =>
    [-1, 1].forEach((side) => {
      const leg = (t: number): T.Vector3Tuple => [side * mix(5.2, 1.5, t), mix(foot, top, t), z + dz];
      const other = (t: number): T.Vector3Tuple => [-side * mix(5.2, 1.5, t), mix(foot, top, t), z + dz];
      b.bar(red, leg(0), leg(1), 0.24, 6);
      [0, 1, 2, 3, 4].forEach((i) => {
        b.bar(red, leg(i / 5), other((i + 1) / 5), 0.09, 5);
        if (side === 1) b.bar(red, leg((i + 1) / 5), other((i + 1) / 5), 0.1, 5);
      });
    }));
  b.box(red, -3.4, 3.4, top - 0.2, top + 0.2, z - 2.6, z + 2.6);
  [-1, 1].forEach((side) => b.bar(look.dark, [side * 2.4, 37.9, z + 0.1], [side * 1.2, 30, z + 0.1], 0.05, 5));
  b.build(root);
  const paintwork = look.standard({ color: 0x7a2c20, roughness: 0.5, metalness: 0.3 });
  return [-2.4, 2.4].map((x) => wheel(root, paintwork, look.metal(0xf0b848, 0.25, 0.95), [x, 38.2, z + 1.4], 1.6));
};

// ── All together ────────────────────────────────────────────────────────────

/** `base`: the bottom of the mine. The wheels turn with the man engine: `phase` goes from 0 to 1 and back. */
export const createWorks = (parent: T.Object3D, look: Look, plan: Plan, base: number) => {
  const root = add(parent, new T.Group(), 0, base, 0);
  const b = createBatch();
  walls(root, b, look);
  flooring(b, look, plan.front(12));
  steelwork(root, b, look, plan, base);
  const green = look.standard({ color: 0x14523e, roughness: 0.35, metalness: 0.3 });
  const gold = look.metal(0xf0b848, 0.25, 0.95);
  // The winding engine: its cylinder, and the rod to the great wheel.
  b.add(green, new T.CylinderGeometry(0.75, 0.75, 3.2, 20), 4.6, 16.5, -17.9, { rz: Math.PI / 2 });
  [3.1, 6.1].forEach((x) => b.add(gold, new T.CylinderGeometry(0.86, 0.86, 0.2, 20), x, 16.5, -17.9, { rz: Math.PI / 2 }));
  b.bar(look.steel, [6.1, 16.5, -17.7], [9.6, 18.4, -17.7], 0.13);
  b.build(root);
  const wheels = [wheel(root, green, gold, [9.6, 20.6, -18.6], 4.9), wheel(root, green, gold, [-9.8, 19.2, -18.8], 3.4)];
  const pulleys = headframe(root, look);
  town(root);
  return {
    update: (turns: number): void => {
      wheels.forEach((w, i) => (w.rotation.z = (i === 0 ? -1 : 1.4) * turns * Math.PI * 2));
      pulleys.forEach((w, i) => (w.rotation.z = (i === 0 ? 1 : -1) * turns * Math.PI * 5));
    },
  };
};
export type Works = ReturnType<typeof createWorks>;
