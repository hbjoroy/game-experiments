// The surveyed quay lines (`seawalls`, water on the right of each), as the rules read them
// (crates/core/src/shore.rs `Shore::side`, osm_to_world.py `shore_side`): within SHORE_SNAP of a
// line the line, not the 2 m raster, decides land or water. The ground mesh uses it to end the
// land exactly on the quay line instead of in a 2 m staircase.

import type { Vec2 } from "../types";

/** The reach of a quay line over the raster: `SHORE_SNAP` in core and the converter. */
export const SHORE_SNAP = 3.0;

export type ShoreHit = {
  readonly side: "Water" | "Land";
  readonly distance: number;
  /** The nearest point on the line. */
  readonly closest: Vec2;
};

export type Shoreline = (p: Vec2) => ShoreHit | null;

type Segment = { readonly line: readonly Vec2[]; readonly k: number };

const BUCKET = 16;

export const shoreline = (quays: readonly (readonly Vec2[])[]): Shoreline => {
  // Segments by 16 m bucket, grown by the reach, in file order (so ties resolve as in core).
  const buckets = new Map<string, Segment[]>();
  quays.forEach((line) =>
    line.slice(1).forEach((b, i) => {
      const a = line[i] ?? b;
      const [x0, x1] = [Math.min(a[0], b[0]) - SHORE_SNAP, Math.max(a[0], b[0]) + SHORE_SNAP];
      const [y0, y1] = [Math.min(a[1], b[1]) - SHORE_SNAP, Math.max(a[1], b[1]) + SHORE_SNAP];
      for (let bx = Math.floor(x0 / BUCKET); bx <= Math.floor(x1 / BUCKET); bx++) {
        for (let by = Math.floor(y0 / BUCKET); by <= Math.floor(y1 / BUCKET); by++) {
          const key = `${bx},${by}`;
          buckets.set(key, [...(buckets.get(key) ?? []), { line, k: i }]);
        }
      }
    }),
  );
  type Candidate = { readonly distance: number; readonly hit: ShoreHit | null };
  const candidate = ({ line, k }: Segment, p: Vec2): Candidate | null => {
    const a = line[k];
    const b = line[k + 1];
    if (!a || !b) return null;
    const [dx, dy] = [b[0] - a[0], b[1] - a[1]];
    const len2 = dx * dx + dy * dy;
    if (len2 < 1e-9) return null;
    const t = Math.min(1, Math.max(0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len2));
    const closest: Vec2 = [a[0] + dx * t, a[1] + dy * t];
    const distance = Math.hypot(p[0] - closest[0], p[1] - closest[1]);
    if (distance > SHORE_SNAP) return null;
    const side = (water: boolean): "Water" | "Land" => (water ? "Water" : "Land");
    if (t > 0 && t < 1) return { distance, hit: { side: side(dx * (p[1] - a[1]) - dy * (p[0] - a[0]) < 0), distance, closest } };
    const v = t <= 0 ? k : k + 1;
    const before = line[v - 1];
    const corner = line[v];
    const after = line[v + 1];
    // The open end of a line: beyond it the line says nothing.
    if (!before || !corner || !after) return { distance, hit: null };
    const right = (u: Vec2): Vec2 => {
      const n = Math.hypot(u[0], u[1]) || 1;
      return [u[1] / n, -u[0] / n];
    };
    const n1 = right([corner[0] - before[0], corner[1] - before[1]]);
    const n2 = right([after[0] - corner[0], after[1] - corner[1]]);
    const water = (p[0] - corner[0]) * (n1[0] + n2[0]) + (p[1] - corner[1]) * (n1[1] + n2[1]) > 0;
    return { distance, hit: { side: side(water), distance, closest } };
  };
  return (p) =>
    (buckets.get(`${Math.floor(p[0] / BUCKET)},${Math.floor(p[1] / BUCKET)}`) ?? []).reduce<Candidate | null>((best, s) => {
      const c = candidate(s, p);
      return c && (!best || c.distance < best.distance - 1e-6) ? c : best;
    }, null)?.hit ?? null;
};
