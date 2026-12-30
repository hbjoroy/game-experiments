// The coal mine under the machine hall: a hillside of dark rock with seams of coal, cut open in front like a doll's
// house, with timber, lamps and the belts that carry the coal out. Heights are above the bottom of the mine.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Scene } from "../types";
import { HALF_DECK, deck, railing, runs, type Plan, type Run } from "./cave";
import { add, createBatch, loose, mix, noise3, random, smooth, type Batch } from "./kit";
import type { Look } from "./look";
import { HALL, SHAFT, slant } from "./works";

const [FLOOR, WALL, BELT_LEFT, BELT_RIGHT] = [1, 2, 3, 4];
const isBelt = (code: number): boolean => code === BELT_LEFT || code === BELT_RIGHT;

/** Where the lamps hang: x and the height of the floor they are over. */
const LAMPS = [[-9, 0], [-4.4, 3], [4.4, 0], [10, 0], [-14.2, 3], [4.4, 6], [10, 6], [-9, 9], [-4.4, 9], [14.2, 9], [4.4, 12], [-14.2, 12]] as const;
const POSTS = [-14.2, -9, -4.4, 4.4, 10, 14.2] as const;
/** How far behind a terrace its timber stands. */
const timberZ = (y: number): number => slant(y) - HALF_DECK - 0.1;
const lampAt = ([x, y]: (typeof LAMPS)[number]): T.Vector3 => new T.Vector3(x, y + 2.1, timberZ(y) + 0.3);

// ── Rock ────────────────────────────────────────────────────────────────────

/** How high the seams of coal are at the middle of the mine. */
const SEAMS = [2.1, 4.6, 8.1, 11.4] as const;

/** Layers of rock, the seams between them, and the light of the lamps on it: with this many of them, that has to be
 *  painted on. */
const strata = (g: T.BufferGeometry, dim: number): T.BufferGeometry => {
  const [p, n] = [g.getAttribute("position"), g.getAttribute("normal")];
  const lamps = LAMPS.map(lampAt);
  const colors = new Float32Array(p.count * 3);
  const [c, at, face, way] = [new T.Color(), new T.Vector3(), new T.Vector3(), new T.Vector3()];
  for (let i = 0; i < p.count; i += 3) {
    // Two triangles make a block, which is all of one kind: otherwise the seams have teeth like a saw.
    const block = i - (i % 6);
    at.set(0, 0, 0);
    for (let k = 0; k < 6; k++) at.add(way.fromBufferAttribute(p, block + k));
    at.multiplyScalar(1 / 6);
    face.fromBufferAttribute(n, i);
    const { x, y, z } = at;
    const height = y + x * 0.05 + (noise3(x * 0.1, 1, z * 0.1) - 0.5) * 1.6;
    const band = noise3(3, height * 0.9, 7);
    const lit = lamps.reduce((sum, lamp) => {
      const d = way.copy(lamp).sub(at).length();
      return d > 6 ? sum : sum + (Math.max(0, way.dot(face) / d) * 0.8 + 0.2) / (0.5 + d * d * 0.55);
    }, 0);
    if (SEAMS.some((seam) => Math.abs(height - seam) < 0.36)) c.setRGB(0.004, 0.005, 0.008);
    else c.setRGB(mix(0.05, 0.125, band), mix(0.06, 0.118, band), mix(0.085, 0.118, band));
    c.multiplyScalar((0.6 + noise3(x * 0.9, y * 0.9 + (i % 6) * 0.05, z) * 0.7 + Math.max(0, face.y) * 0.2) * dim);
    c.setRGB(c.r * (1 + lit * 7), c.g * (1 + lit * 4.2), c.b * (1 + lit * 1.8));
    for (let k = 0; k < 3; k++) c.toArray(colors, (i + k) * 3);
  }
  g.setAttribute("color", new T.BufferAttribute(colors, 3));
  return g;
};

/** Make a smooth surface into rough rock. */
const rough = (shape: T.BufferGeometry, bumps: number, dim = 1): T.BufferGeometry => {
  const g = loose(shape);
  g.deleteAttribute("uv");
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)];
    p.setXYZ(i, x + (noise3(x * 1.2, y * 1.2, z + 3) - 0.5) * bumps, y + (noise3(x, y + 9, z) - 0.5) * bumps, z + (noise3(x * 1.1, y * 1.1, z + 20) - 0.5) * bumps * 2.2);
  }
  g.computeVertexNormals();
  return strata(g, dim);
};

/** The hillside behind the terraces, deeper where the shaft is. */
const hillside = (): T.BufferGeometry => {
  const [across, down] = [96, 60];
  const g = new T.PlaneGeometry(2 * HALL.half + 1.6, 1, across, down);
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const [x, y] = [p.getX(i), mix(14.7, -0.4, Math.floor(i / (across + 1)) / down)];
    const shaft = smooth(SHAFT + 0.7, SHAFT + 0.1, Math.abs(x)) * 2.4;
    p.setXYZ(i, x, y, slant(Math.max(0, y)) - 1.6 - shaft);
  }
  return g;
};

const rocks = (plan: Plan, base: number): T.BufferGeometry => {
  const { half, floor } = HALL;
  const edge = half + 0.15;
  const roofs = runs(plan, (code, col, row) => code === WALL && row > 12 && row < plan.rows - 1 && col > 0 && col < plan.cols - 1).map(({ row, from, to }) => {
    const [x0, x1, y, front] = [plan.left(from), plan.left(to) + 0.4, plan.top(row) - base, plan.front(row)];
    const deep = front - slant(y) + 1.8;
    // Level on top: people walk there.
    return rough(new T.BoxGeometry(x1 - x0, 0.96, deep, Math.round((x1 - x0) * 2), 2, 6).translate((x0 + x1) / 2, y - 0.5, front - deep / 2), 0.07, 1.25);
  });
  return mergeGeometries([
    rough(hillside(), 0.4),
    rough(new T.BoxGeometry(2 * edge, 2, 3.4, 50, 3, 6).translate(0, -1.02, 0), 0.1, 0.8),
    ...roofs,
    // What the mine is cut out of. The pieces have the same corners where they meet, or the sky shines through.
    ...[-1, 1].flatMap((side) => [
      rough(new T.PlaneGeometry(60, floor + 4, 48, 26).translate(side * (edge + 30), floor / 2 - 2, 1.4), 0.3, 0.8),
      rough(new T.PlaneGeometry(18, floor + 4, 20, 26).rotateY((-side * Math.PI) / 2).translate(side * edge, floor / 2 - 2, -7.6), 0.3),
      rough(new T.PlaneGeometry(60, 48, 48, 16).rotateX(-Math.PI / 2).translate(side * (edge + 30), floor, -22.6), 0.3, 0.9),
    ]),
    rough(new T.PlaneGeometry(120, 12, 60, 10).translate(0, -7.9, 1.5), 0.3, 0.6),
  ]);
};

// ── Timber and lamps ────────────────────────────────────────────────────────

const timber = (root: T.Object3D, b: Batch, look: Look): void => {
  const wood = look.standard({ color: 0x6a4630, map: look.steel.map, roughness: 0.9 });
  POSTS.forEach((x) =>
    [0, 3, 6, 9, 12].forEach((y) => {
      const z = timberZ(y);
      b.bar(wood, [x, y - 0.2, z], [x, y + 2.7, z], 0.17, 9);
      b.box(wood, x - 0.9, x + 0.9, y + 2.4, y + 2.7, z - 0.2, z + 0.2);
    }));
  // Guides on both sides of the shaft.
  [-1, 1].forEach((side) => b.bar(look.steel, [side * (SHAFT + 0.12), 0, slant(0) - 1], [side * (SHAFT + 0.12), 14.4, slant(14.4) - 1], 0.09, 6));
  const halo = look.halo(0xffc070, 0.55);
  LAMPS.map(lampAt).forEach(({ x, y, z }) => {
    b.add(look.lamp, new T.SphereGeometry(0.12, 10, 8), x, y, z);
    b.add(look.dark, new T.ConeGeometry(0.24, 0.16, 12), x, y + 0.16, z);
    b.bar(look.dark, [x, y + 0.2, z], [x, y + 0.5, z - 0.2], 0.025, 5);
    add(root, new T.Sprite(halo), x, y, z + 0.1).scale.setScalar(2.1);
  });
};

// ── Belts ───────────────────────────────────────────────────────────────────

/** Lumps of coal on every tile of a belt. */
const LUMPS = 2.4;
/** Behind this share of the belt, so that they are not in anyone's way. */
const LANE = 0.42;

const coalOf = (look: Look): T.MeshStandardMaterial => look.standard({ color: 0x14161c, roughness: 0.18, metalness: 0.45, flatShading: true, envMapIntensity: 2.4 });

/** A belt with coal on it. It can turn round while it runs. */
const belt = (root: T.Object3D, b: Batch, look: Look, plan: Plan, { row, from, to }: Run, base: number) => {
  const [x0, x1, y, z] = [plan.left(from), plan.left(to), plan.top(row) - base, plan.z(row)];
  const long = x1 - x0;
  [z - HALF_DECK, z + HALF_DECK - 0.08].forEach((side) => b.box(look.painted, x0, x1, y - 0.42, y - 0.06, side, side + 0.08));
  for (let x = x0 + 0.2; x < x1; x += 1) b.add(look.dark, new T.CylinderGeometry(0.17, 0.17, 1.3, 10), x, y - 0.24, z, { rx: Math.PI / 2 });
  for (let x = x0 + 0.5; x < x1; x += 3) b.bar(look.dark, [x, y - 0.3, z - 0.4], [x, y - 2.8, z - 0.9], 0.07, 6);
  const surface = look.belt(1);
  const strip = add(root, new T.Mesh(new T.PlaneGeometry(long - 0.08, 2 * HALF_DECK - 0.18).rotateX(-Math.PI / 2), surface), (x0 + x1) / 2, y - 0.005, z);
  strip.receiveShadow = true;
  const uv = strip.geometry.getAttribute("uv");
  for (let i = 0; i < uv.count; i++) uv.setX(i, uv.getX(i) * long * 0.5);

  const r = random(row * 7 + from);
  const lumps = [...Array(Math.round(long * LUMPS)).keys()].map((i, _, all) => ({
    at: ((i + r() * 0.8) / all.length) * long,
    size: 0.09 + r() * 0.15,
    z: z - 0.18 - r() * LANE,
    turn: [r() * 6, r() * 6] as const,
  }));
  const heap = new T.InstancedMesh(new T.IcosahedronGeometry(1, 0), coalOf(look), lumps.length);
  heap.castShadow = heap.receiveShadow = true;
  heap.frustumCulled = false;
  root.add(heap);
  const pose = new T.Object3D();
  return {
    index: row * plan.cols + from,
    /** `way`: 1 to the right. `moved`: how far to the right it has carried things so far. */
    run: (way: -1 | 1, moved: number): void => {
      const map = surface.map;
      if (map) {
        map.repeat.x = way;
        map.offset.x = (-0.5 * way * moved) % 1;
      }
      lumps.forEach(({ at, size, z: deep, turn }, i) => {
        const x = (((at + moved) % long) + long) % long;
        // They come out of a chute at one end, and drop off at the other.
        pose.position.set(x0 + x, y + size * 0.55, deep);
        pose.scale.setScalar(size * smooth(0.05, 0.5, Math.min(x, long - x)) + 0.0001);
        pose.rotation.set(turn[0], turn[1], 0);
        pose.updateMatrix();
        heap.setMatrixAt(i, pose.matrix);
      });
      heap.instanceMatrix.needsUpdate = true;
    },
  };
};

/** Coal that has dropped off the belts, and along the ground. */
const spills = (b: Batch, look: Look): void => {
  const coal = coalOf(look);
  const r = random(4);
  const lump = (x: number, y: number, z: number, size: number): void => b.add(coal, new T.IcosahedronGeometry(size, 0), x, y, z, { rx: r() * 6, ry: r() * 6 });
  ([[-3.1, 0], [5.4, 3]] as const).forEach(([x, y]) =>
    [...Array(46).keys()].forEach(() => {
      const [angle, away] = [r() * Math.PI * 2, r() * r() * 1.8];
      lump(x + Math.cos(angle) * away * 0.5, y + Math.max(0.1, 1.1 - away * 0.8) * (0.3 + r() * 0.6), slant(y) - 1.15 + Math.sin(angle) * 0.25, 0.1 + r() * 0.2);
    }));
  [...Array(60).keys()].forEach(() => lump(-14.5 + r() * 29, 0.03, -1.15 - r() * 0.25, 0.07 + r() * 0.16));
};

// ── All together ────────────────────────────────────────────────────────────

/** `base`: the bottom of the mine. */
export const createMine = (parent: T.Object3D, look: Look, plan: Plan, base: number) => {
  const root = add(parent, new T.Group(), 0, base, 0);
  const stone = look.standard({ vertexColors: true, flatShading: true, roughness: 0.6, metalness: 0.12 });
  const rock = add(root, new T.Mesh(rocks(plan, base), stone));
  rock.castShadow = rock.receiveShadow = true;
  // The catwalks know their own height.
  const iron = createBatch();
  runs(plan, (code) => code === FLOOR).forEach((run) => {
    deck(iron, look, plan, run);
    railing(iron, look, plan, run);
  });
  runs(plan, isBelt).forEach((run) => railing(iron, look, plan, run));
  iron.build(parent);
  const b = createBatch();
  timber(root, b, look);
  spills(b, look);
  const belts = runs(plan, isBelt).map((run) => belt(root, b, look, plan, run, base));
  // Rails along the ground.
  [-0.35, 0.35].forEach((z) => b.box(look.steel, -HALL.half, HALL.half, 0, 0.045, z - 0.035, z + 0.035));
  for (let x = -14.8; x < 14.6; x += 0.8) b.box(look.wood, x, x + 0.26, -0.02, 0.02, -0.6, 0.6);
  b.build(root);

  let [last, moved] = [0, 0];
  return {
    update: ({ tick, tiles }: Scene): void => {
      const ticks = Math.min(6, Math.max(0, tick - last));
      last = tick;
      const wayOf = (index: number): -1 | 1 => (tiles[index] === BELT_LEFT ? -1 : 1);
      // All of them turn at once, so one of them can count for all; those that run the other way count backwards.
      const first = belts[0];
      if (first) moved += (wayOf(first.index) * ticks) / 8;
      belts.forEach(({ index, run }) => {
        const way = wayOf(index);
        run(way, first && way !== wayOf(first.index) ? -moved : moved);
      });
    },
  };
};
export type Mine = ReturnType<typeof createMine>;
