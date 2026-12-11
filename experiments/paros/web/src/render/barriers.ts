// Surveyed walls, hedges and kerbs (docs/spawn-area.md): solid in the core like the parked
// vehicles, so they arrive with their tile. Each is cut into the same pieces the core cuts it into
// (at most BARRIER_PIECE metres, top at the ground under the piece's centre plus its height), so
// what you see is what you bump into: a whitewashed wall under a coping, a clipped hedge with a
// paler, narrower top, a limewashed kerb.

import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";
import type { Barrier, BarrierKind, Vec2 } from "../types";
import type { HeightField } from "./terrain";

/** Core's `BARRIER_PIECE` and `BarrierKind::thickness`. */
const PIECE = 6.0;
const THICKNESS: Readonly<Record<BarrierKind, number>> = { Wall: 0.45, Hedge: 1.0, Kerb: 0.25 };
/** How far each piece reaches below the lowest ground under it, so no slope shows a gap. */
const FOOT = 0.3;

export type BarrierMaterials = {
  readonly wall: THREE.Material;
  readonly coping: THREE.Material;
  readonly hedge: THREE.Material;
  readonly hedgeTop: THREE.Material;
  readonly kerb: THREE.Material;
};
type Part = keyof BarrierMaterials;

type Piece = { readonly kind: BarrierKind; readonly a: Vec2; readonly b: Vec2; readonly top: number; readonly bottom: number };

const pieces = (barrier: Barrier, height: HeightField): readonly Piece[] =>
  barrier.points.slice(1).flatMap((z, i) => {
    const a = barrier.points[i] ?? z;
    const n = Math.max(1, Math.ceil(Math.hypot(z[0] - a[0], z[1] - a[1]) / PIECE));
    return Array.from({ length: n }, (_, k): Piece => {
      const at = (t: number): Vec2 => [a[0] + (z[0] - a[0]) * t, a[1] + (z[1] - a[1]) * t];
      const p0 = at(k / n);
      const p1 = at((k + 1) / n);
      const centre: Vec2 = [(p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2];
      return {
        kind: barrier.kind,
        a: p0,
        b: p1,
        top: height(centre[0], centre[1]) + barrier.height,
        bottom: Math.min(height(p0[0], p0[1]), height(p1[0], p1[1])) - FOOT,
      };
    });
  });

/** A box along a piece, `width` across it, from `low` to `high` (three's x, y up, -map y). */
const slab = (p: Piece, width: number, low: number, high: number): THREE.BufferGeometry => {
  const length = Math.hypot(p.b[0] - p.a[0], p.b[1] - p.a[1]);
  const g = new THREE.BoxGeometry(length, Math.max(0.01, high - low), width);
  g.rotateY(Math.atan2(p.b[1] - p.a[1], p.b[0] - p.a[0]));
  g.translate((p.a[0] + p.b[0]) / 2, (low + high) / 2, -(p.a[1] + p.b[1]) / 2);
  return g;
};

const parts = (p: Piece): readonly (readonly [Part, THREE.BufferGeometry])[] => {
  const width = THICKNESS[p.kind];
  switch (p.kind) {
    case "Wall":
      return [
        ["wall", slab(p, width, p.bottom, p.top - 0.07)],
        ["coping", slab(p, width + 0.08, p.top - 0.07, p.top)],
      ];
    case "Hedge":
      return [
        ["hedge", slab(p, width, p.bottom, p.top - 0.22)],
        ["hedgeTop", slab(p, width * 0.82, p.top - 0.3, p.top)],
      ];
    case "Kerb":
      return [["kerb", slab(p, width, p.bottom, p.top)]];
  }
};

/** One tile's barriers as a mesh per material; the caller owns (and disposes) the geometries. */
export const barrierMeshes = (barriers: readonly Barrier[], height: HeightField, materials: BarrierMaterials): readonly THREE.Mesh[] => {
  const all = barriers.flatMap((b) => pieces(b, height)).flatMap(parts);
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
