// Pure: where the player should look next because of dynamite, horns or powder barrels. The HUD draws it as a marker over
// that spot, or at the edge of the screen when the spot is outside the picture (phones).
import { across, type Point, type Scene } from "../types";

const RUBBLE = 6;
const HORN = 17;
const TILE = 8;

export type Guide =
  /** Carrying the charge: this rubble is what it is for. */
  | { readonly kind: "Blast"; readonly at: Point }
  /** Standing at rubble with empty hands: this is what is needed. */
  | { readonly kind: "Fetch"; readonly at: Point }
  /** The fuse burns, `left` from 1 to 0. */
  | { readonly kind: "Run"; readonly at: Point; readonly left: number }
  /** Nobody has been thrown by a horn yet: this is the nearest. */
  | { readonly kind: "Stand"; readonly at: Point }
  /** The box that lights the cord is close by. */
  | { readonly kind: "Push"; readonly at: Point }
  /** The barrel that goes off next, and whether it will hit the player; `left` runs from 1 to 0. */
  | { readonly kind: "Next" | "Flee"; readonly at: Point; readonly left: number };

/** What the blast of a barrel reaches, and a little more to be safe (pixels). */
const REACH = 38;
/** About as far as the picture shows on every screen. */
const NEAR = 72;

const barrels = (s: Scene): Guide | undefined => {
  if (s.powder.kind === "None" || s.powder.cord.kind === "Burnt") return undefined;
  const { plunger, kegs, cord } = s.powder;
  const away = (at: Point): number => Math.abs(across(s, s.player.x, at.x));
  if (cord.kind === "Whole") return away(plunger) < NEAR && Math.abs(plunger.y - s.player.y) < 24 ? { kind: "Push", at: plunger } : undefined;
  const next = kegs[cord.gone];
  if (!next) return undefined;
  // No higher than a player: on the catwalk above or below one is safe.
  const height = s.player.y - next.y;
  const close = away(next) < REACH && height > -32 && height < 9;
  return { kind: close ? "Flee" : "Next", at: next, left: 1 - cord.spark };
};

const tilesOf = (s: Scene, wanted: number): readonly Point[] =>
  s.tiles.flatMap((code, i) => (code === wanted ? [{ x: (i % s.cols) * TILE, y: Math.floor(i / s.cols) * TILE }] : []));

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
  const powder = barrels(s);
  if (powder) return powder;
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
