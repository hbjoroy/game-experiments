// Pure: where the player should look next because of the dynamite. The HUD draws it as a marker over
// that spot, or at the edge of the screen when the spot is outside the picture (phones).
import type { Point, Scene } from "../types";

const RUBBLE = 6;
const COLS = 32;
const TILE = 8;

export type Guide =
  /** Carrying the charge: this rubble is what it is for. */
  | { readonly kind: "Blast"; readonly at: Point }
  /** Standing at rubble with empty hands: this is what is needed. */
  | { readonly kind: "Fetch"; readonly at: Point }
  /** The fuse burns, `left` from 1 to 0. */
  | { readonly kind: "Run"; readonly at: Point; readonly left: number };

export const guideFor = (s: Scene): Guide | undefined => {
  const p = s.player;
  const lit = s.charges.find((c) => c.kind === "Lit");
  if (lit) return { kind: "Run", at: lit, left: lit.fuse };
  const rubble = s.tiles
    .flatMap((code, i) => (code === RUBBLE ? [{ x: (i % COLS) * TILE, y: Math.floor(i / COLS) * TILE }] : []))
    .sort((a, b) => Math.abs(a.x - p.x) - Math.abs(b.x - p.x) || a.y - b.y)[0];
  if (!rubble) return undefined;
  if (s.charges.some((c) => c.kind === "Carried")) return { kind: "Blast", at: rubble };
  const crate = s.charges.find((c) => c.kind === "Stowed");
  const touching = Math.abs(rubble.x - p.x) <= TILE + 1 && Math.abs(rubble.y - p.y) <= TILE;
  return crate && touching ? { kind: "Fetch", at: crate } : undefined;
};
