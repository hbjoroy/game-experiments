// Pure: where the player should look next because of dynamite or horns. The HUD draws it as a marker over
// that spot, or at the edge of the screen when the spot is outside the picture (phones).
import type { Point, Scene } from "../types";

const RUBBLE = 6;
const HORN = 17;
const COLS = 32;
const TILE = 8;

export type Guide =
  /** Carrying the charge: this rubble is what it is for. */
  | { readonly kind: "Blast"; readonly at: Point }
  /** Standing at rubble with empty hands: this is what is needed. */
  | { readonly kind: "Fetch"; readonly at: Point }
  /** The fuse burns, `left` from 1 to 0. */
  | { readonly kind: "Run"; readonly at: Point; readonly left: number }
  /** Nobody has been thrown by a horn yet: this is the nearest. */
  | { readonly kind: "Stand"; readonly at: Point };

const tilesOf = (s: Scene, wanted: number): readonly Point[] =>
  s.tiles.flatMap((code, i) => (code === wanted ? [{ x: (i % COLS) * TILE, y: Math.floor(i / COLS) * TILE }] : []));

/** `thrown`: whether the player has found out what they do. */
export const guideFor = (s: Scene, thrown: "New" | "Known"): Guide | undefined => {
  const p = s.player;
  if (thrown === "New") {
    // The left tile of each horn on the player's level. The marker goes between its two tiles.
    const horns = tilesOf(s, HORN);
    const horn = horns
      .filter((h) => Math.abs(h.y - p.y - 16) < TILE && !horns.some((o) => o.y === h.y && o.x === h.x - TILE))
      .sort((a, b) => Math.abs(a.x - p.x) - Math.abs(b.x - p.x))[0];
    if (horn) return { kind: "Stand", at: { x: horn.x + TILE / 2, y: horn.y - TILE } };
  }
  const lit = s.charges.find((c) => c.kind === "Lit");
  if (lit) return { kind: "Run", at: lit, left: lit.fuse };
  const rubble = [...tilesOf(s, RUBBLE)]
    .sort((a, b) => Math.abs(a.x - p.x) - Math.abs(b.x - p.x) || a.y - b.y)[0];
  if (!rubble) return undefined;
  if (s.charges.some((c) => c.kind === "Carried")) return { kind: "Blast", at: rubble };
  const crate = s.charges.find((c) => c.kind === "Stowed");
  const touching = Math.abs(rubble.x - p.x) <= TILE + 1 && Math.abs(rubble.y - p.y) <= TILE;
  return crate && touching ? { kind: "Fetch", at: crate } : undefined;
};
