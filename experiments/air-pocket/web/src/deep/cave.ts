// The parts of a cavern that stay put, built from its tile map: rock, catwalks, bulkheads, belts,
// spikes, and the lava-lit hillside behind them.
import * as T from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Scene } from "../types";
import { COLS, ROWS, clamp, createBatch, loose, mix, noise3, random, rockGeometry, smooth, worldZ, type Batch } from "./kit";
import { lava, type Look, type Molten } from "./look";

const FLOOR = 1;
const WALL = 2;
const BELT_LEFT = 3;
const BELT_RIGHT = 4;
const SPIKES = 5;
const HORN = 17;
const MOLTEN = 18;

/** Half the width of a catwalk, front to back. */
export const HALF_DECK = 0.72;
/** How far the back of the cavern is behind its deepest catwalk. */
const BEHIND = 3.4;

/** What the rest of the 3D view needs to know about where things are. */
export type Plan = {
  readonly tiles: readonly number[];
  /** Columns in a row of `tiles`, and rows. */
  readonly cols: number;
  readonly rows: number;
  readonly at: (col: number, row: number) => number;
  /** Depth of a map row. */
  readonly z: (row: number) => number;
  /** Height of the top of a map row. */
  readonly top: (row: number) => number;
  readonly left: (col: number) => number;
  /** Walls reach one terrace further forward than their row, where someone jumping up past them is. */
  readonly front: (row: number) => number;
  readonly back: number;
};

export const planOf = (s: Scene): Plan => {
  const { cols, rows } = s;
  const at = (col: number, row: number) => (col < 0 || col >= cols || row < 0 || row >= rows ? WALL : (s.tiles[row * cols + col] ?? 0));
  const z = (row: number) => worldZ(s.depths[clamp(row, 0, rows - 1)] ?? 0);
  return {
    tiles: s.tiles,
    cols,
    rows,
    at,
    z,
    top: (row) => ROWS - 1 - row,
    left: (col) => col - COLS / 2,
    front: (row) => Math.min(HALF_DECK + 0.4, z(Math.min(rows - 1, row + 3)) + HALF_DECK + 0.1),
    back: z(1) - BEHIND,
  };
};

export type Run = { readonly row: number; readonly from: number; readonly to: number };

/** Neighbouring tiles of one kind in each row, as [from, to) columns. */
export const runs = (plan: Plan, wanted: (code: number, col: number, row: number) => boolean): readonly Run[] =>
  [...Array(plan.rows).keys()].flatMap((row) =>
    [...Array(plan.cols).keys()].reduce<readonly Run[]>((found, col) => {
      if (!wanted(plan.at(col, row), col, row)) return found;
      const last = found.at(-1);
      return last?.to === col ? [...found.slice(0, -1), { ...last, to: col + 1 }] : [...found, { row, from: col, to: col + 1 }];
    }, []),
  );

// ── Rock ────────────────────────────────────────────────────────────────────

/** Colours rock by where it is: warm by the lava, cold and dark away from it. */
const tint = (g: T.BufferGeometry): T.BufferGeometry => {
  const p = g.getAttribute("position");
  const n = g.getAttribute("normal");
  const colors = new Float32Array(p.count * 3);
  const c = new T.Color();
  for (let i = 0; i < p.count; i += 3) {
    const [x, y, z] = [p.getX(i), p.getY(i), p.getZ(i)];
    const heat = smooth(9, 2, Math.abs(x)) * smooth(9, -1, y) * smooth(1, -3, z);
    const shade = 0.55 + noise3(x * 0.8, y * 0.8, z * 0.8) * 0.75 + Math.max(0, n.getY(i)) * 0.25;
    c.setRGB(mix(0.105, 0.2, heat), mix(0.062, 0.058, heat), mix(0.082, 0.045, heat)).multiplyScalar(shade);
    for (let k = 0; k < 3; k++) c.toArray(colors, (i + k) * 3);
  }
  g.setAttribute("color", new T.BufferAttribute(colors, 3));
  return g;
};

/** The hillside behind the catwalks: steps on either side, a ravine with lava in the middle. */
const hillside = (plan: Plan): T.BufferGeometry => {
  const [front, back] = [-1.15, plan.back];
  const risers = [12, 9, 6, 3].map((row) => plan.z(row) + HALF_DECK + 0.05);
  // Rows of points: close together on the risers, further apart on the treads.
  const lines = [
    front,
    ...risers.flatMap((edge, i) => [...[...Array(9).keys()].map((k) => edge + 0.15 - k * 0.08), ...[0.33, 0.66].map((t) => mix(edge - 0.5, risers[i + 1] ?? back + 2.4, t))]),
    ...[...Array(12).keys()].map((k) => mix(back + 2.4, back, k / 11)),
  ].reverse();
  const across = 120;
  const height = (x: number, z: number): number => {
    const rough = (noise3(x * 0.9, 3, z * 0.9) - 0.5) * 0.9 + (noise3(x * 2.3, 9, z * 2.3) - 0.5) * 0.4;
    // Each terrace: a steep riser, then a tread a little below the catwalk above it.
    const steps = risers.reduce((y, edge) => y + 3 * smooth(edge + 0.15, edge - 0.5, z), -0.95);
    const wall = smooth(back + 2.4, back + 0.4, z) * 12;
    const side = smooth(4.2, 6.8, Math.abs(x + noise3(z, 1, 4) - 0.5));
    return mix(-1.6 + wall * 1.8, steps + wall, side) + rough;
  };
  const g = new T.PlaneGeometry(COLS + 6, 1, across, lines.length - 1);
  const p = g.getAttribute("position");
  for (let i = 0; i < p.count; i++) {
    const [x, z] = [p.getX(i), lines[Math.floor(i / (across + 1))] ?? back];
    const y = height(x, z);
    // Break up the steep parts sideways and in depth too, or they turn into pleats.
    p.setXYZ(i, x + (noise3(x * 2, y * 1.7, 5) - 0.5) * 0.5, y, z + (noise3(x * 1.4, y * 1.4, 8) - 0.5) * 0.7);
  }
  const rough = loose(g);
  rough.deleteAttribute("uv");
  return rough;
};

const stalactites = (plan: Plan): readonly T.BufferGeometry[] => {
  const r = random(77);
  return [...Array(46).keys()].map(() => {
    const [h, w] = [0.5 + r() * r() * 2.6, 0.16 + r() * 0.3];
    const g = loose(new T.ConeGeometry(w, h, 5, 2));
    g.rotateX(Math.PI).translate((r() - 0.5) * 30, 14.15 - h / 2, mix(plan.back + 0.6, plan.z(1) + 1.4, r()));
    g.deleteAttribute("uv");
    return g;
  });
};

const isBorder = (col: number, row: number): boolean => col === 0 || col === COLS - 1 || row === 0 || row === ROWS - 1;

/** Interior walls joined to the side of the cavern are rock; the rest were built. */
export const isRock = (plan: Plan, col: number, row: number): boolean => {
  if (isBorder(col, row)) return true;
  const joined = (step: -1 | 1): boolean => {
    let c = col;
    while (plan.at(c, row) === WALL && c > 0 && c < COLS - 1) c += step;
    return c === 0 || c === COLS - 1;
  };
  return joined(-1) || joined(1);
};

/** The ground: all of the bottom row that is not molten, as [from, to) in units. It goes on past the sides. */
const grounds = (plan: Plan): readonly (readonly [number, number])[] =>
  runs(plan, (code, _, row) => row === ROWS - 1 && code !== MOLTEN).map(({ from, to }) => [plan.left(from) - (from === 0 ? 12 : 0), plan.left(to) + (to === COLS ? 12 : 0)]);

const rocks = (plan: Plan): T.BufferGeometry => {
  const [x0, x1] = [plan.left(0), plan.left(COLS)];
  const sides = [...Array(5).keys()].flatMap((k) => {
    const row = k * 3 + 1; // the three rows of one terrace, and what holds it up
    const [low, high] = [plan.top(row + 2) - 1, plan.top(row)];
    const z: readonly [number, number] = [plan.back, plan.front(row + 1)];
    return [rockGeometry([x0 - 12, x0 + 1], [low, high], z), rockGeometry([x1 - 1, x1 + 12], [low, high], z)];
  });
  const roofs = runs(plan, (code, col, row) => code === WALL && !isBorder(col, row) && isRock(plan, col, row)).map(({ row, from, to }) =>
    rockGeometry([plan.left(from) - 0.2, plan.left(to)], [plan.top(row) - 1, plan.top(row)], [plan.back, plan.front(row)], 0.16));
  return tint(
    mergeGeometries([
      ...sides,
      ...roofs,
      // The ground, up to where the hillside or the lava takes over.
      ...grounds(plan).map((x) => rockGeometry(x, [-1.5, 0], [-1.35, 1.35], 0.2)),
      rockGeometry([x0 - 12, x1 + 12], [14, 22], [plan.back, plan.z(1) + 1.8], 0.5),
      ...stalactites(plan),
      hillside(plan),
    ].map((g) => {
      g.computeVertexNormals();
      return g;
    })),
  );
};

// ── Ironwork ────────────────────────────────────────────────────────────────

export const deck = (b: Batch, look: Look, plan: Plan, { row, from, to }: Run): void => {
  const [x0, x1, y, z] = [plan.left(from), plan.left(to), plan.top(row), plan.z(row)];
  b.box(look.grate, x0, x1, y - 0.07, y, z - HALF_DECK, z + HALF_DECK, 1);
  b.box(look.painted, x0, x1, y - 0.24, y + 0.015, z + HALF_DECK - 0.09, z + HALF_DECK, 1);
  b.box(look.dark, x0, x1, y - 0.26, y, z - HALF_DECK, z - HALF_DECK + 0.09, 1);
  for (let x = x0; x <= x1; x += 1) b.box(look.dark, clamp(x - 0.04, x0, x1 - 0.08), clamp(x + 0.04, x0 + 0.08, x1), y - 0.2, y - 0.07, z - HALF_DECK, z + HALF_DECK, 1);
};

/** A railing along the back, and struts to the rock. */
export const railing = (b: Batch, look: Look, plan: Plan, { row, from, to }: Run): void => {
  const [x0, x1, y] = [plan.left(from) + 0.06, plan.left(to) - 0.06, plan.top(row)];
  const z = plan.z(row) - HALF_DECK + 0.05;
  [0.5, 0.95].forEach((h) => b.bar(look.steel, [x0, y + h, z], [x1, y + h, z], 0.028, 6));
  const posts = Math.max(1, Math.round((x1 - x0) / 1.6));
  [...Array(posts + 1).keys()].forEach((i) => {
    const x = mix(x0, x1, i / posts);
    b.bar(look.steel, [x, y - 0.2, z], [x, y + 0.95, z], 0.035, 6);
    b.bar(look.dark, [x, y - 0.2, z + HALF_DECK * 1.5], [x, y - 1.35, z - 0.35], 0.05, 6);
  });
};

const conveyor = (b: Batch, look: Look, plan: Plan, { row, from, to }: Run): void => {
  const [x0, x1, y, z] = [plan.left(from), plan.left(to), plan.top(row), plan.z(row)];
  [z - HALF_DECK, z + HALF_DECK - 0.08].forEach((side) => b.box(look.steel, x0 + 0.1, x1 - 0.1, y - 0.36, y - 0.05, side, side + 0.08, 1));
  for (let x = x0 + 0.17; x < x1; x += (x1 - x0 - 0.34) / Math.round(x1 - x0))
    b.add(look.dark, new T.CylinderGeometry(0.15, 0.15, HALF_DECK * 2 - 0.2, 12), x, y - 0.2, z, { rx: Math.PI / 2 });
};

const bulkheads = (b: Batch, look: Look, plan: Plan): void =>
  [...Array(COLS).keys()].forEach((col) => {
    const iron = [...Array(ROWS).keys()].filter((row) => plan.at(col, row) === WALL && !isRock(plan, col, row));
    iron.forEach((row) => {
      const [x, y, front] = [plan.left(col), plan.top(row), plan.front(row)];
      b.box(look.plate, x + 0.12, x + 0.88, y - 1, y, plan.back + 1, front - 0.1, 0.5);
      b.box(look.painted, x + 0.06, x + 0.94, y - 1, y, front - 0.12, front, 1);
      if (row % 3 === 0) b.box(look.steel, x, x + 1, y - 0.2, y, plan.back + 1, front + 0.05, 1);
    });
  });

const spikes = (b: Batch, look: Look, plan: Plan): void =>
  runs(plan, (code) => code === SPIKES).forEach(({ row, from, to }) => {
    const metal = look.metal(0xffe14d, 0.3, 0.6);
    metal.emissive = new T.Color(0xff8a10);
    metal.emissiveIntensity = 0.35;
    const r = random(row * 31 + from);
    for (let x = plan.left(from) + 0.17; x < plan.left(to); x += 0.33)
      [-0.42, 0, 0.42].forEach((dz) => {
        const h = 0.55 + r() * 0.35;
        b.add(metal, new T.ConeGeometry(0.13, h, 6), x, plan.top(row) - 1 + h / 2, plan.z(row) + dz, { rx: (r() - 0.5) * 0.3, rz: (r() - 0.5) * 0.3 });
      });
  });

/** Pipes on the rock, to give the eye something to measure depth with. */
const fittings = (b: Batch, look: Look, plan: Plan): void => {
  const pipe = look.metal(0xa85a3a, 0.4, 0.8);
  ([[-14.2, 0.2], [-13.7, 0.13], [13.9, 0.18], [14.35, 0.12]] as const).forEach(([x, r]) => {
    const points: readonly T.Vector3Tuple[] = [15, 12, 9, 6, 3].flatMap((row) => {
      const z = plan.z(row) - 1;
      return [[x, plan.top(row) - 0.3, z], [x, plan.top(row) + 2.2, z]] as T.Vector3Tuple[];
    });
    points.slice(1).forEach((p, i) => {
      const from = points[i];
      if (from) b.bar(pipe, from, p, r, 10);
      b.add(look.steel, new T.SphereGeometry(r * 1.35, 10, 8), ...p);
    });
  });
};

/** The floors of the middle chamber, and how many bays its back wall has between the posts. */
export const CHAMBER_ROWS = [9, 6, 3] as const;
export const BAYS = 5;
/** From side to side between the bulkheads, if there are any. */
export const chamberOf = (plan: Plan): { readonly x0: number; readonly x1: number } | undefined => {
  const cols = runs(plan, (code, col, row) => code === WALL && !isRock(plan, col, row)).map((w) => w.from);
  const [from, to] = [Math.min(...cols), Math.max(...cols)];
  return Number.isFinite(from) && from !== to ? { x0: plan.left(from) + 0.9, x1: plan.left(to) + 0.1 } : undefined;
};

/** The cage around the middle chamber: a back wall of plate, open where the lava shows. */
const chamber = (b: Batch, look: Look, plan: Plan): void => {
  const room = chamberOf(plan);
  if (!room) return;
  const { x0, x1 } = room;
  CHAMBER_ROWS.forEach((row) => {
    const [y, z] = [plan.top(row), plan.z(row) - HALF_DECK - 0.25];
    b.box(look.plate, x0, x1, y - 0.5, y + 0.55, z - 0.14, z, 0.5);
    for (let x = x0; x <= x1 + 0.01; x += (x1 - x0) / BAYS) b.box(look.dark, x - 0.09, x + 0.09, y + 0.5, y + 3, z - 0.12, z, 1);
  });
};

// ── All together ────────────────────────────────────────────────────────────

export type Cave = { readonly update: (tick: number, time: number, heat: number) => void };

export const createCave = (parent: T.Object3D, look: Look, plan: Plan, metal: Molten): Cave => {
  const rock = new T.Mesh(rocks(plan), look.rock);
  rock.castShadow = rock.receiveShadow = true;
  parent.add(rock);

  const b = createBatch();
  const floors = runs(plan, (code, _, row) => code === FLOOR || (code === HORN && row < ROWS - 1));
  floors.forEach((run) => {
    deck(b, look, plan, run);
    railing(b, look, plan, run);
  });
  const belts = ([[BELT_LEFT, -1], [BELT_RIGHT, 1]] as const).map(([code, way]) => {
    const found = runs(plan, (c) => c === code);
    const material = look.belt(way);
    found.forEach((run) => {
      conveyor(b, look, plan, run);
      b.box(material, plan.left(run.from) + 0.04, plan.left(run.to) - 0.04, plan.top(run.row) - 0.08, plan.top(run.row), plan.z(run.row) - HALF_DECK + 0.09, plan.z(run.row) + HALF_DECK - 0.09, 0.5);
    });
    return material;
  });
  bulkheads(b, look, plan);
  chamber(b, look, plan);
  spikes(b, look, plan);
  fittings(b, look, plan);
  // Cart rails along the ground.
  grounds(plan).map(([from, to]) => [Math.max(-15, from), Math.min(15, to)] as const).forEach(([from, to]) => {
    [-0.35, 0.35].forEach((z) => b.box(look.steel, from, to, 0, 0.045, z - 0.035, z + 0.035, 1));
    for (let x = from + 0.2; x < to - 0.3; x += 0.8) b.box(look.wood, x, x + 0.26, -0.02, 0.02, -0.6, 0.6, 1);
  });
  b.build(parent);

  const pool = lava(0.22, [7, 6], "Full", metal);
  const lake = new T.Mesh(new T.PlaneGeometry(13, 1.4 - plan.back).rotateX(-Math.PI / 2), pool);
  lake.position.set(0, -0.62, (plan.back - 1.4) / 2);
  const moat = new T.Mesh(new T.PlaneGeometry(COLS + 40, 26).rotateX(-Math.PI / 2), lava(0.08, [22, 11], "Full", metal));
  moat.position.set(0, -2.6, 14.2);
  const fall = lava(0.9, [3.4, 4], "Soft", metal);
  const falls = ([[0.4, 4.4, 17, 2.5], [-3.1, 1.2, 17, 2.9], [3.7, 1.5, 17, 2.7]] as const).map(([x, w, h, z]) => {
    const mesh = new T.Mesh(new T.PlaneGeometry(w, h), fall);
    mesh.position.set(x, h / 2 - 1, plan.back + z);
    return mesh;
  });
  // Where the ground is open, the lake comes up to the front and runs over the edge.
  const pits = runs(plan, (code) => code === MOLTEN).flatMap(({ from, to }) => {
    const [x, w] = [(plan.left(from) + plan.left(to)) / 2, to - from + 0.3];
    const surface = new T.Mesh(new T.PlaneGeometry(w, 3.1).rotateX(-Math.PI / 2), pool);
    surface.position.set(x, -0.3, -0.1);
    const spill = new T.Mesh(new T.PlaneGeometry(w, 2.6), fall);
    spill.position.set(x, -1.6, 1.44);
    return [surface, spill];
  });
  parent.add(lake, moat, ...falls, ...pits);
  const flowing = [[pool, 0.5], [fall, 0.42], [moat.material, 0.3]] as const;

  return {
    update: (tick, time, heat) => {
      // The belts move exactly as fast as they carry the player.
      belts.forEach(({ map }) => {
        if (map) map.offset.x = -((tick / 8) * 0.5) % 1;
      });
      flowing.forEach(([m, glow]) => {
        const { time: t, power } = m.uniforms;
        if (t) t.value = time;
        if (power) power.value = heat * glow;
      });
    },
  };
};
