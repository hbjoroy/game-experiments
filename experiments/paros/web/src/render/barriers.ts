// Walls, hedges and kerbs (surveyed ones from docs/spawn-area.md and the yard walls the converter
// draws round private yards): solid in the core like the parked vehicles, so they arrive with their
// tile. Core cuts each into pieces of at most BARRIER_PIECE (2 m) whose tops follow the ground at
// their centres; here each barrier is one continuous body sampled every metre or so, so its top
// follows the ground smoothly instead of in steps (it never differs from the core's pieces by more
// than the slope over a metre). A wall is whitewashed under a coping; a hedge is a dark, irregular,
// rounded mass of foliage with a lighter, sunlit crown; a kerb is limewashed.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Barrier, BarrierKind, Vec2 } from "../types";
import type { HeightField } from "./terrain";

/** Core's `BarrierKind::thickness`. */
const THICKNESS: Readonly<Record<BarrierKind, number>> = {
  Wall: 0.45,
  Hedge: 1.0,
  Kerb: 0.25,
};
/** How far each body reaches below the ground under it, so no slope shows a gap. */
const FOOT = 0.3;
/** Longest step between two sampled cross-sections, metres. */
const STEP = 1.0;
const COPING = 0.07;

export type BarrierMaterials = {
  readonly wall: THREE.Material;
  readonly coping: THREE.Material;
  /** Vertex-coloured foliage. */
  readonly hedge: THREE.Material;
  readonly kerb: THREE.Material;
};
type Part = keyof BarrierMaterials;

/** A cross-section of a barrier: where it is, which way is across (left of travel), its ground,
 * and how far along the barrier it is. */
type Station = {
  readonly p: Vec2;
  readonly across: Vec2;
  readonly ground: number;
  readonly along: number;
};

/** A cross-section's outline as (offset across, height above the ground) pairs, and a shade per
 * point (1 = the material's own colour). */
type Profile = readonly (readonly [number, number, number])[];

const hash = (n: number, salt: number): number => {
  const h = Math.sin(n * 12.9898 + salt * 78.233) * 43758.5453;
  return h - Math.floor(h);
};

const unit = (x: number, y: number): Vec2 => {
  const n = Math.hypot(x, y) || 1;
  return [x / n, y / n];
};

/** Cross-sections every STEP metres or less along the barrier, with mitred directions at corners. */
const stations = (points: readonly Vec2[], height: HeightField): readonly Station[] => {
  const segments = points.slice(1).map((b, i) => {
    const a = points[i] ?? b;
    return {
      a,
      b,
      dir: unit(b[0] - a[0], b[1] - a[1]),
      length: Math.hypot(b[0] - a[0], b[1] - a[1]),
    };
  });
  const starts = segments.reduce<readonly number[]>((acc, s) => [...acc, (acc[acc.length - 1] ?? 0) + s.length], [0]);
  return segments.flatMap((s, i) => {
    const n = Math.max(1, Math.ceil(s.length / STEP));
    const last = i === segments.length - 1;
    return Array.from({ length: last ? n + 1 : n }, (_, k): Station => {
      const t = k / n;
      const p: Vec2 = [s.a[0] + (s.b[0] - s.a[0]) * t, s.a[1] + (s.b[1] - s.a[1]) * t];
      // At a corner (k = 0 of a later segment) the section bisects the two directions.
      const prev = k === 0 && i > 0 ? segments[i - 1] : undefined;
      const dir = prev ? unit(prev.dir[0] + s.dir[0], prev.dir[1] + s.dir[1]) : s.dir;
      const mitre = prev ? 1 / Math.max(0.5, dir[0] * s.dir[0] + dir[1] * s.dir[1]) : 1;
      return {
        p,
        across: [-dir[1] * mitre, dir[0] * mitre],
        ground: height(p[0], p[1]),
        along: (starts[i] ?? 0) + s.length * t,
      };
    });
  });
};

/** One body along the stations: each profile point becomes a line along the barrier, joined into
 * quads, with both ends closed. three's x = map x, y = up, z = -map y. */
const body = (st: readonly Station[], profile: (s: Station, k: number) => Profile, flat: boolean): THREE.BufferGeometry => {
  const sections = st.map((s, k) => profile(s, k));
  const width = sections[0]?.length ?? 0;
  const vertex = (s: Station, [off, z, shade]: readonly [number, number, number]): readonly number[] => [
    s.p[0] + s.across[0] * off,
    s.ground + z,
    -(s.p[1] + s.across[1] * off),
    shade,
  ];
  const verts = st.flatMap((s, k) => (sections[k] ?? []).map((q) => vertex(s, q)));
  const uvs = st.flatMap((s, k) => (sections[k] ?? []).map(([off, z]) => [s.along / 2, (z + off) / 2]));
  const quads = st.slice(1).flatMap((_, k) =>
    Array.from({ length: width - 1 }, (__, j) => {
      const a = k * width + j;
      const b = a + 1;
      const c = a + width;
      const d = c + 1;
      return [a, c, b, b, c, d];
    }).flat(),
  );
  // End caps: a fan over each end's outline (the outlines are convex enough for that).
  const lastRow = (st.length - 1) * width;
  const caps = Array.from({ length: Math.max(0, width - 2) }, (_, j) => [
    0,
    j + 2,
    j + 1,
    lastRow,
    lastRow + j + 1,
    lastRow + j + 2,
  ]).flat();
  const g = new THREE.BufferGeometry();
  g.setAttribute(
    "position",
    new THREE.Float32BufferAttribute(
      verts.flatMap((v) => v.slice(0, 3)),
      3,
    ),
  );
  g.setAttribute(
    "color",
    new THREE.Float32BufferAttribute(
      verts.flatMap((v) => [v[3] ?? 1, v[3] ?? 1, v[3] ?? 1]),
      3,
    ),
  );
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs.flat(), 2));
  g.setIndex([...quads, ...caps]);
  const out = flat ? g.toNonIndexed() : g;
  if (flat) g.dispose();
  out.computeVertexNormals();
  return out;
};

/** A box-like section `w` wide from `low` to `high` above the ground (flat shaded). */
const slab =
  (w: number, low: (s: Station) => number, high: number): ((s: Station) => Profile) =>
  (s) => [
    [-w / 2, low(s), 1],
    [-w / 2, high, 1],
    [w / 2, high, 1],
    [w / 2, low(s), 1],
  ];

/** The ground under the whole section is not flat across: reach below its lowest point. */
const foot = (height: HeightField, w: number) => (s: Station) => {
  const side = (k: number): number => height(s.p[0] + s.across[0] * k, s.p[1] + s.across[1] * k);
  return Math.min(side(-w / 2), side(w / 2), s.ground) - s.ground - FOOT;
};

/** A hedge's section: a rounded mass that bulges and dips irregularly along its length, darker
 * low down and inside, lighter where its crown takes the sun. */
const hedgeProfile =
  (b: Barrier, height: HeightField) =>
  (s: Station): Profile => {
    const seed = Math.round(s.along * 3) + b.id.length * 131 + Math.round((b.points[0]?.[0] ?? 0) * 7);
    const jitter = (salt: number, amount: number): number => (hash(seed, salt) - 0.5) * 2 * amount;
    const w = THICKNESS.Hedge / 2;
    const h = b.height;
    const low = foot(height, THICKNESS.Hedge)(s);
    // Wider at shoulder height than at the foot, as clipped shrubs are; a lumpy, rounded crown.
    return [
      [-w * 0.85, low, 0.55],
      [-w * 0.92 + jitter(1, 0.06), h * 0.35, 0.65],
      [-w * 1.02 + jitter(2, 0.08), h * 0.7 + jitter(3, 0.1), 0.8],
      [-w * 0.7 + jitter(4, 0.08), h - 0.12 + jitter(5, 0.1), 0.95],
      [jitter(6, 0.1), h + jitter(7, 0.12), 1.1],
      [w * 0.7 + jitter(8, 0.08), h - 0.12 + jitter(9, 0.1), 0.95],
      [w * 1.02 + jitter(10, 0.08), h * 0.7 + jitter(11, 0.1), 0.8],
      [w * 0.92 + jitter(12, 0.06), h * 0.35, 0.65],
      [w * 0.85, low, 0.55],
    ];
  };

const parts = (b: Barrier, height: HeightField): readonly (readonly [Part, THREE.BufferGeometry])[] => {
  const st = stations(b.points, height);
  if (st.length < 2) return [];
  const w = THICKNESS[b.kind];
  switch (b.kind) {
    case "Wall":
      return [
        ["wall", body(st, slab(w, foot(height, w), b.height - COPING), true)],
        [
          "coping",
          body(
            st,
            slab(w + 0.08, () => b.height - COPING, b.height),
            true,
          ),
        ],
      ];
    case "Hedge":
      return [["hedge", body(st, hedgeProfile(b, height), false)]];
    case "Kerb":
      return [["kerb", body(st, slab(w, foot(height, w), b.height), true)]];
  }
};

/** One tile's barriers as a mesh per material; the caller owns (and disposes) the geometries. */
export const barrierMeshes = (barriers: readonly Barrier[], height: HeightField, materials: BarrierMaterials): readonly THREE.Mesh[] => {
  const all = barriers.flatMap((b) => parts(b, height));
  return (Object.keys(materials) as Part[]).flatMap((part) => {
    const mine = all.filter(([name]) => name === part).map(([, g]) => g);
    const merged = mine.length > 0 ? mergeGeometries([...mine]) : null;
    mine.forEach((g) => g.dispose());
    if (!merged) return [];
    const mesh = new THREE.Mesh(merged, materials[part]);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return [mesh];
  });
};
