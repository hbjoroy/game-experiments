// Parikia's streets, modelled on Commons photos of the town (see README "Street reference"):
// - old-town lanes, steps and squares: grey slate flags with wide whitewashed lime joints;
// - side streets: patched concrete; through roads: sun-bleached asphalt with faded white lines;
// - main roads in town: raised pavements of the same flags behind a concrete kerb;
// - steps: real treads, their nosings whitewashed.
// Surface textures are CC0 photo scans (Poly Haven), processed by assets/scripts/make_textures.py.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Path, PathSurface, Vec2 } from "../types";
import { SCANS, type Scan, scanTexture as texture } from "./scans";
import type { HeightField } from "./terrain";
import { marbleSlabs, tactile } from "./textures";

/** Pavement height above the road. Kept low: the rules stand you on the terrain, not on kerbs. */
const KERB = 0.1;
const SIDEWALK = 1.6;
const KERB_TOP = 0.16;
const TREAD = 0.42;

/** Metres per texture repeat, matching each scan's real size. */
const TILE: Readonly<Record<PathSurface, number>> = { Flagstone: 5.0, Asphalt: 4.0, Concrete: 2.0, Earth: 2.0 };

/** Draw order at junctions: narrower, finer paving sits on top of roads. */
const LIFT: Readonly<Record<PathSurface, number>> = { Earth: 0.02, Asphalt: 0.03, Concrete: 0.04, Flagstone: 0.05 };

// --- materials ----------------------------------------------------------------------------------

const scanned = (scan: Scan, opts: THREE.MeshStandardMaterialParameters, order: number): THREE.MeshStandardMaterial =>
  new THREE.MeshStandardMaterial({
    map: texture(scan.diff, true),
    normalMap: texture(scan.nor, false),
    roughnessMap: texture(scan.rough, false),
    normalScale: new THREE.Vector2(0.8, 0.8),
    polygonOffset: true,
    polygonOffsetFactor: -order,
    polygonOffsetUnits: -order,
    ...opts,
  });

/** Faded white edge lines and a dashed centre line, drawn in the shader from `uv1` (x: 0..1
 * across the road, y: metres along it). */
const withLines = (material: THREE.MeshStandardMaterial, width: number): THREE.MeshStandardMaterial => {
  const lined = material.clone();
  lined.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nattribute vec2 uv1;\nvarying vec2 vRoad;")
      .replace("#include <begin_vertex>", "#include <begin_vertex>\nvRoad = uv1;");
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", `#include <common>\nvarying vec2 vRoad;\nconst float ROAD_WIDTH = ${width.toFixed(2)};`)
      .replace(
        "#include <map_fragment>",
        `#include <map_fragment>
  float across = vRoad.x * ROAD_WIDTH;
  float edge = step(abs(across - 0.35), 0.06) + step(abs(across - (ROAD_WIDTH - 0.35)), 0.06);
  float centre = step(abs(across - ROAD_WIDTH * 0.5), 0.06) * step(fract(vRoad.y / 6.0), 0.5);
  // Worn paint: broken up by the asphalt's own grain.
  float paint = clamp(edge + centre, 0.0, 1.0) * smoothstep(0.25, 0.55, diffuseColor.g + 0.25);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.78), paint * 0.7);`,
      );
  };
  lined.customProgramCacheKey = () => `lined-${width.toFixed(2)}`;
  return lined;
};

// --- geometry -----------------------------------------------------------------------------------

/** Offset a polyline sideways (left is positive), mitred at the joints. */
const offsetLine = (points: readonly Vec2[], offset: number): Vec2[] =>
  points.map((p, i) => {
    const a = points[Math.max(0, i - 1)] ?? p;
    const b = points[Math.min(points.length - 1, i + 1)] ?? p;
    const prev = i > 0 ? norm(p[0] - a[0], p[1] - a[1]) : norm(b[0] - p[0], b[1] - p[1]);
    const next = i < points.length - 1 ? norm(b[0] - p[0], b[1] - p[1]) : prev;
    const tx = prev[0] + next[0];
    const ty = prev[1] + next[1];
    const t = norm(tx, ty);
    const n: Vec2 = [-t[1], t[0]];
    // Lengthen the offset at bends so the strip keeps its width, but cap sharp corners.
    const cos = Math.max(0.5, n[0] * -prev[1] + n[1] * prev[0]);
    return [p[0] + (n[0] * offset) / cos, p[1] + (n[1] * offset) / cos];
  });

const norm = (x: number, y: number): Vec2 => {
  const l = Math.hypot(x, y) || 1;
  return [x / l, y / l];
};

/** Cumulative distance along a polyline. */
const chainage = (points: readonly Vec2[]): number[] =>
  points.reduce<number[]>((acc, p, i) => {
    const q = points[i - 1];
    return [...acc, q ? (acc[i - 1] ?? 0) + Math.hypot(p[0] - q[0], p[1] - q[1]) : 0];
  }, []);

/** Subdivide so no segment is longer than `step`: the strip then follows the slope. */
const densify = (points: readonly Vec2[], step: number): Vec2[] =>
  points.flatMap((p, i) => {
    const q = points[i + 1];
    if (!q) return [p];
    const n = Math.max(1, Math.ceil(Math.hypot(q[0] - p[0], q[1] - p[1]) / step));
    return Array.from({ length: n }, (_, k): Vec2 => [p[0] + ((q[0] - p[0]) * k) / n, p[1] + ((q[1] - p[1]) * k) / n]);
  });

/** Extend both ends a little so strips overlap at junctions instead of leaving gaps. */
const extend = (points: readonly Vec2[], by: number): Vec2[] => {
  const first = points[0];
  const second = points[1];
  const last = points[points.length - 1];
  const before = points[points.length - 2];
  if (!first || !second || !last || !before) return [...points];
  const s = norm(first[0] - second[0], first[1] - second[1]);
  const e = norm(last[0] - before[0], last[1] - before[1]);
  return [[first[0] + s[0] * by, first[1] + s[1] * by], ...points.slice(1, -1), [last[0] + e[0] * by, last[1] + e[1] * by]];
};

/**
 * A strip between two offsets of a centre line, draped over the ground at `z(x, y)`.
 * `uv`: metres across / along divided by the tile size, so the paving runs with the street.
 * `uv1`: 0..1 across, metres along (for painted lines).
 */
const strip = (centre: readonly Vec2[], left: number, right: number, tile: number, z: (x: number, y: number) => number): THREE.BufferGeometry => {
  const l = offsetLine(centre, left);
  const r = offsetLine(centre, right);
  const along = chainage(centre);
  const width = left - right;
  const positions: number[] = [];
  const uvs: number[] = [];
  const uv1s: number[] = [];
  const indices: number[] = [];
  centre.forEach((_, i) => {
    const pl = l[i] ?? [0, 0];
    const pr = r[i] ?? [0, 0];
    const s = along[i] ?? 0;
    positions.push(pl[0], z(pl[0], pl[1]), -pl[1], pr[0], z(pr[0], pr[1]), -pr[1]);
    uvs.push(0, s / tile, width / tile, s / tile);
    uv1s.push(0, s, 1, s);
    if (i > 0) {
      const k = i * 2;
      indices.push(k - 2, k - 1, k + 1, k - 2, k + 1, k);
    }
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  g.setAttribute("uv1", new THREE.Float32BufferAttribute(uv1s, 2));
  g.setIndex(indices);
  g.computeVertexNormals();
  return g;
};

/** A vertical face along an offset line, from `bottom(x, y)` up to `top(x, y)`, facing `side`. */
const face = (centre: readonly Vec2[], offset: number, bottom: (x: number, y: number) => number, top: (x: number, y: number) => number): THREE.BufferGeometry => {
  const line = offsetLine(centre, offset);
  const along = chainage(centre);
  const positions = line.flatMap(([x, y]) => [x, bottom(x, y), -y, x, top(x, y), -y]);
  const uvs = line.flatMap((_, i) => [(along[i] ?? 0) / 2, 0, (along[i] ?? 0) / 2, 0.15]);
  // Wind the quads so they face away from the centre line.
  const outward = offset < 0;
  const indices = line.slice(1).flatMap((_, j) => {
    const k = (j + 1) * 2;
    return outward ? [k - 2, k, k + 1, k - 2, k + 1, k - 1] : [k - 2, k + 1, k, k - 2, k - 1, k + 1];
  });
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  g.setAttribute("uv", new THREE.Float32BufferAttribute(uvs, 2));
  g.setIndex(indices);
  g.computeVertexNormals();
  return g;
};

/** Raised pavements with a kerb on the requested sides of a road. */
/** The seafront promenade along the sea side of a road: kerb, a tactile strip and a band of marble
 * slabs (photos north of the ferry quay); beyond it the flagged town ground runs on to the quay. */
const PROMENADE = { tactile: 0.6, slabs: 1.8 } as const;

const promenade = (p: Path, centre: readonly Vec2[], height: HeightField): { readonly kerb: THREE.BufferGeometry[]; readonly tactile: THREE.BufferGeometry[]; readonly slabs: THREE.BufferGeometry[] } => {
  if (p.promenade === "None") return { kerb: [], tactile: [], slabs: [] };
  const sign = p.promenade === "Left" ? 1 : -1;
  const half = p.width / 2;
  const road = (x: number, y: number): number => height(x, y) + LIFT[p.surface];
  const raised = (x: number, y: number): number => height(x, y) + KERB;
  // strip(centre, left, right): left must be the larger offset.
  const band = (from: number, to: number, tile: number, z: (x: number, y: number) => number): THREE.BufferGeometry =>
    sign > 0 ? strip(centre, to * sign, from * sign, tile, z) : strip(centre, from * sign, to * sign, tile, z);
  const k = half + KERB_TOP;
  const t = k + PROMENADE.tactile;
  return {
    kerb: [band(half, k, 1, (x, y) => raised(x, y) + 0.01), face(centre, half * sign, road, raised)],
    tactile: [band(k, t, PROMENADE.tactile, (x, y) => raised(x, y) + 0.01)],
    slabs: [band(t, t + PROMENADE.slabs, PROMENADE.slabs, (x, y) => raised(x, y) + 0.01)],
  };
};

const pavements = (p: Path, centre: readonly Vec2[], height: HeightField): { readonly walk: THREE.BufferGeometry[]; readonly kerb: THREE.BufferGeometry[] } => {
  const half = p.width / 2;
  const road = (x: number, y: number): number => height(x, y) + LIFT[p.surface];
  const raised = (x: number, y: number): number => height(x, y) + KERB;
  const sides = { None: [], Left: [1], Right: [-1], Both: [1, -1] }[p.sidewalk];
  return sides.reduce<{ walk: THREE.BufferGeometry[]; kerb: THREE.BufferGeometry[] }>(
    (acc, sign) => {
      const inner = half * sign;
      const kerbOuter = (half + KERB_TOP) * sign;
      const outer = (half + KERB_TOP + SIDEWALK) * sign;
      const [l0, r0] = sign > 0 ? [kerbOuter, inner] : [inner, kerbOuter];
      const [l1, r1] = sign > 0 ? [outer, kerbOuter] : [kerbOuter, outer];
      return {
        walk: [...acc.walk, strip(centre, l1, r1, TILE.Flagstone, raised)],
        kerb: [...acc.kerb, strip(centre, l0, r0, 1, (x, y) => raised(x, y) + 0.01), face(centre, inner, road, raised)],
      };
    },
    { walk: [], kerb: [] },
  );
};

/** Stairs: treads stepping with the ground, each riser and nosing whitewashed. */
const stairs = (p: Path, height: HeightField): { readonly treads: THREE.BufferGeometry[]; readonly risers: THREE.BufferGeometry[] } => {
  const centre = densify(p.points, TREAD);
  const half = p.width / 2;
  const levels = centre.map(([x, y]) => height(x, y) + 0.04);
  const pieces = centre.slice(1).map((b, i) => {
    const a = centre[i] ?? b;
    // Each tread is flat at the height of its higher end; the riser covers the step down.
    const top = Math.max(levels[i] ?? 0, levels[i + 1] ?? 0);
    const tread = strip([a, b], half, -half, TILE.Flagstone, () => top);
    const downhill = (levels[i] ?? 0) < (levels[i + 1] ?? 0) ? a : b;
    const low = Math.min(levels[i] ?? 0, levels[i + 1] ?? 0);
    const rise = top - low;
    return { tread, rise, downhill, a, b, top, low };
  });
  const risers = pieces.flatMap(({ rise, downhill, a, b, top, low }) => {
    if (rise <= 0.02) return [];
    // A whitewashed band along the nosing, and the vertical riser below it.
    const dir = downhill === a ? norm(a[0] - b[0], a[1] - b[1]) : norm(b[0] - a[0], b[1] - a[1]);
    const edge: Vec2 = downhill;
    const back: Vec2 = [edge[0] - dir[0] * 0.08, edge[1] - dir[1] * 0.08];
    const nosing = strip([back, edge], half, -half, 1, () => top + 0.006);
    const n: Vec2 = [-dir[1] * half, dir[0] * half];
    const quad = new THREE.BufferGeometry();
    quad.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(
        [
          [edge[0] + n[0], low, -(edge[1] + n[1])],
          [edge[0] - n[0], low, -(edge[1] - n[1])],
          [edge[0] - n[0], top, -(edge[1] - n[1])],
          [edge[0] + n[0], top, -(edge[1] + n[1])],
        ].flat(),
        3,
      ),
    );
    quad.setAttribute("uv", new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
    quad.setIndex([0, 1, 2, 0, 2, 3, 0, 2, 1, 0, 3, 2]);
    quad.computeVertexNormals();
    return [nosing, quad];
  });
  return { treads: pieces.map((s) => s.tread), risers };
};

// --- assembly -----------------------------------------------------------------------------------

export const streets = (paths: readonly Path[], height: HeightField): THREE.Group => {
  const group = new THREE.Group();
  const lane = scanned(SCANS.lane, { roughness: 1, color: 0xf2f2f2 }, 3);
  const asphalt = scanned(SCANS.asphalt, { roughness: 1, color: 0xd8d8d6 }, 1);
  const concrete = scanned(SCANS.concrete, { roughness: 1, color: 0xe4e0d8 }, 2);
  // Earth tracks take the lots' dirt scan: they used to borrow the concrete scan, whose dark brown
  // made concrete lanes look like earth (make_textures.py now greys the concrete).
  const earth = scanned(SCANS.dirt, { roughness: 1, color: 0xd6c4a4 }, 1);
  // Kerbs in Parikia are usually limewashed, like the steps' nosings.
  const kerb = new THREE.MeshStandardMaterial({ color: 0xe9e7e0, roughness: 0.95, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 });
  const lime = new THREE.MeshStandardMaterial({ color: 0xf1efe8, roughness: 0.95, polygonOffset: true, polygonOffsetFactor: -5, polygonOffsetUnits: -5 });
  const material: Readonly<Record<PathSurface, THREE.MeshStandardMaterial>> = { Flagstone: lane, Asphalt: asphalt, Concrete: concrete, Earth: earth };

  const add = (geometries: readonly THREE.BufferGeometry[], m: THREE.Material): void => {
    // Only the lined roads read `uv1`; mixed sets (strips + vertical faces) drop it so they merge.
    const uniform = geometries.every((g) => g.hasAttribute("uv1"));
    const parts = uniform ? geometries : geometries.map((g) => (g.hasAttribute("uv1") ? g.deleteAttribute("uv1") : g));
    const merged = parts.length > 0 ? mergeGeometries([...parts]) : null;
    if (!merged) return;
    const mesh = new THREE.Mesh(merged, m);
    mesh.receiveShadow = true;
    group.add(mesh);
  };

  const flat = paths.filter((p) => p.kind !== "Steps");
  const centreOf = (p: Path): Vec2[] => densify(extend(p.points, p.width * 0.4), 2);
  (["Asphalt", "Concrete", "Earth", "Flagstone"] as const).forEach((surface) => {
    const subset = flat.filter((p) => p.surface === surface && p.markings === "None");
    add(
      subset.map((p) => strip(centreOf(p), p.width / 2, -p.width / 2, TILE[surface], (x, y) => height(x, y) + LIFT[surface])),
      material[surface],
    );
  });
  // Lined roads: one material per width, so the shader knows where the lines go.
  const lined = flat.filter((p) => p.markings === "Lines");
  [...new Set(lined.map((p) => p.width))].forEach((w) => {
    const subset = lined.filter((p) => p.width === w);
    const base = material[subset[0]?.surface ?? "Asphalt"];
    add(
      subset.map((p) => strip(centreOf(p), w / 2, -w / 2, TILE[p.surface], (x, y) => height(x, y) + LIFT[p.surface])),
      withLines(base, w),
    );
  });
  const sides = flat.map((p) => pavements(p, centreOf(p), height));
  const proms = flat.map((p) => promenade(p, centreOf(p), height));
  add(sides.flatMap((s) => s.walk), lane);
  add([...sides.flatMap((s) => s.kerb), ...proms.flatMap((s) => s.kerb)], kerb);
  add(proms.flatMap((s) => s.tactile), new THREE.MeshStandardMaterial({ map: tactile(), roughness: 0.9, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }));
  add(proms.flatMap((s) => s.slabs), new THREE.MeshStandardMaterial({ map: marbleSlabs(), roughness: 0.55, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 }));
  const steps = paths.filter((p) => p.kind === "Steps").map((p) => stairs(p, height));
  add(steps.flatMap((s) => s.treads), lane);
  add(steps.flatMap((s) => s.risers), lime);
  return group;
};
