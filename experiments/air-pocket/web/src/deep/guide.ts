// Pure: where the player should look next because of dynamite, horns, powder barrels, moving steps or belts. The HUD draws it as a marker over
// that spot, or at the edge of the screen when the spot is outside the picture (phones).
import { across, type Point, type Scene } from "../types";

const RUBBLE = 6;
const HORN = 17;
const [BELT_LEFT, BELT_RIGHT] = [3, 4];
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
  /** The man engine stands still: this is the step to get on, or to step across to. */
  | { readonly kind: "Ride" | "Cross"; readonly at: Point }
  /** Walking against a belt gets nowhere: this lever turns it round. */
  | { readonly kind: "Turn"; readonly at: Point }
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

/** Which rod of the man engine the player stands on. */
export const rodUnder = ({ player: p, engine }: Scene): "None" | "Left" | "Right" => {
  if (engine.kind === "None" || p.pose === "Air") return "None";
  const at = p.x + 4 - engine.x;
  return at < 0 || at >= 2 * engine.wide ? "None" : at < engine.wide ? "Left" : "Right";
};

/** While the steps stand still, the next one to stand on. */
const riding = (s: Scene): Guide | undefined => {
  const { player: p, engine } = s;
  if (engine.kind === "None" || p.pose === "Air" || (engine.raised > 0 && engine.raised < engine.stroke)) return undefined;
  const { x, wide } = engine;
  const above = (left: number): Point => ({ x: left + wide / 2 - 4, y: p.y + 2 });
  const rod = rodUnder(s);
  if (rod !== "None") return { kind: "Cross", at: above(rod === "Left" ? x + wide : x) };
  const [before, after] = [x - p.x - 8, p.x - x - 2 * wide];
  if (Math.min(Math.abs(before), Math.abs(after)) > 28) return undefined;
  return { kind: "Ride", at: above(before > after ? x : x + wide) };
};

/** Pushing against a belt that is as fast as the player. */
const stuck = (s: Scene): Guide | undefined => {
  const { player: p, works, latch, tiles, cols } = s;
  const lever = s.levers[0];
  if (works !== "Belts" || latch.kind === "Open" || !lever || p.pose !== "Walk") return undefined;
  const under = tiles[Math.floor((p.y + 16) / TILE) * cols + Math.floor((p.x + 4) / TILE)];
  return under === (p.facing === "Right" ? BELT_LEFT : BELT_RIGHT) ? { kind: "Turn", at: lever } : undefined;
};

const tilesOf = (s: Scene, wanted: number): readonly Point[] =>
  s.tiles.flatMap((code, i) => (code === wanted ? [{ x: (i % s.cols) * TILE, y: Math.floor(i / s.cols) * TILE }] : []));

/** What the player has found out: what horns do, and how to ride the man engine. */
export type Known = { readonly horns: "New" | "Known"; readonly engine: "New" | "Known" };

export const guideFor = (s: Scene, known: Known): Guide | undefined => {
  const p = s.player;
  const machine = stuck(s) ?? (known.engine === "New" ? riding(s) : undefined);
  if (machine) return machine;
  if (known.horns === "New") {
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
