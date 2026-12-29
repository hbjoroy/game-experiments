// Canvas 2D renderer: draws a core `View` at the native 256×192 resolution.
// Mutation is confined to the canvas; everything is derived from the view each frame.

import type { MusicLevel } from "./audio";
import { border, drawDecor } from "./decor";
import { drawText, textWidth } from "./font";
import {
  CART,
  CART_PALETTE,
  CRYSTAL,
  DRILLBOT,
  DRILLBOT_PALETTE,
  DYNAMITE,
  DYNAMITE_PALETTE,
  ICE,
  ICE_PALETTE,
  KEG,
  KEG_PALETTE,
  LAMPMOTH,
  LAMPMOTH_PALETTE,
  LEVER,
  MINER,
  MINER_PALETTE,
  PLUNGER,
  PLUNGER_PALETTE,
  ROCKLING,
  ROCKLING_PALETTE,
  RUBBLE,
  RUBBLE_PALETTE,
  SPIKES,
  drawSprite,
  type Sprite,
} from "./sprites";
import { across, assertNever, scrollOf, type Hammer, type Point, type Scene, type Theme, type View } from "./types";

export const SCREEN_W = 256;
export const SCREEN_H = 192;
const TILE = 8;
const PLAY_H = 128;

type Colors = {
  readonly bg: string;
  readonly floor: string;
  readonly floorDark: string;
  readonly wall: string;
  readonly mortar: string;
  readonly crumble: string;
  readonly belt: string;
  readonly beltDark: string;
  readonly hazard: string;
  readonly accent: string;
  readonly band: string;
};

const THEMES: Readonly<Record<Theme, Colors>> = {
  Amber: {
    bg: "#120c06", floor: "#e0a84a", floorDark: "#8a5a20", wall: "#7a3e1d", mortar: "#3a1c0c",
    crumble: "#c98a3a", belt: "#b8c0c8", beltDark: "#4a5058", hazard: "#ff5a5a", accent: "#ffd23f", band: "#8a5a20",
  },
  Moss: {
    bg: "#07120b", floor: "#7fcf5f", floorDark: "#3c7a32", wall: "#2e5a44", mortar: "#12281c",
    crumble: "#a8c870", belt: "#c8d0b8", beltDark: "#4a5a40", hazard: "#ff4fa0", accent: "#9effa0", band: "#2e5a44",
  },
  Ember: {
    bg: "#140605", floor: "#ff8a3d", floorDark: "#9a3a12", wall: "#6a1c14", mortar: "#2a0806",
    crumble: "#ffb36b", belt: "#d0c0b8", beltDark: "#5a3a30", hazard: "#ffe14d", accent: "#ff5a3d", band: "#6a1c14",
  },
  Brass: {
    bg: "#050814", floor: "#e0a040", floorDark: "#7a4c18", wall: "#3a3a66", mortar: "#14142c",
    crumble: "#d0a060", belt: "#b8bcd0", beltDark: "#3a3e5a", hazard: "#ff7a3d", accent: "#ffc04a", band: "#3a3a66",
  },
  Malachite: {
    bg: "#04100e", floor: "#e08a48", floorDark: "#7a4020", wall: "#2a7a60", mortar: "#0e3a2e",
    crumble: "#b87a4a", belt: "#b8d0c8", beltDark: "#2e4a44", hazard: "#ff5a30", accent: "#7dffd0", band: "#1c5a48",
  },
  Brick: {
    bg: "#0a0a10", floor: "#4f98f0", floorDark: "#27508a", wall: "#6e3426", mortar: "#2c1410",
    crumble: "#a8804e", belt: "#b0b8c4", beltDark: "#3a424e", hazard: "#ff6a30", accent: "#ffc62e", band: "#24503e",
  },
};

const CRYSTAL_COLORS = ["#7dfcff", "#ff7dfc", "#fff17d", "#7dff9a"] as const;
const WHITE = "#ffffff";
const DIM = "#8a8f99";

// ── Tiles ───────────────────────────────────────────────────────────────────

const rect = (ctx: CanvasRenderingContext2D, color: string, x: number, y: number, w: number, h: number): void => {
  ctx.fillStyle = color;
  ctx.fillRect(x, y, w, h);
};

/** Deterministic per-pixel noise in [0, 1) for crumble holes. */
const noise = (x: number, y: number): number => (((x * 73856093) ^ (y * 19349663)) >>> 0) % 1000 / 1000;

const range = (n: number): readonly number[] => [...Array(n).keys()];

/** `home` is where the tile is on the map, for patterns that must stay put when the cavern turns. */
const drawTile = (ctx: CanvasRenderingContext2D, code: number, x: number, y: number, home: number, c: Colors, { tick, breath }: Scene): void => {
  switch (code) {
    case 0:
      return;
    case 1: // floor: a thin plank
      rect(ctx, c.floor, x, y, TILE, 2);
      rect(ctx, c.floorDark, x, y + 2, TILE, 2);
      return;
    case 2: {
      // wall: bricks
      rect(ctx, c.wall, x, y, TILE, TILE);
      rect(ctx, c.mortar, x, y + 3, TILE, 1);
      rect(ctx, c.mortar, x, y + 7, TILE, 1);
      rect(ctx, c.mortar, x + ((y / TILE) % 2 === 0 ? 2 : 6), y, 1, 3);
      rect(ctx, c.mortar, x + ((y / TILE) % 2 === 0 ? 6 : 2), y + 4, 1, 3);
      return;
    }
    case 3:
    case 4: {
      // conveyor: moving stripes
      const dir = code === 3 ? -1 : 1;
      const shift = Math.floor(tick / 3) * dir;
      rect(ctx, c.beltDark, x, y, TILE, 4);
      [...Array(TILE).keys()]
        .filter((px) => (((x + px - shift) % 4) + 4) % 4 < 2)
        .forEach((px) => {
          rect(ctx, c.belt, x + px, y, 1, 1);
          rect(ctx, c.belt, x + TILE - 1 - px, y + 3, 1, 1);
        });
      rect(ctx, c.belt, x, y + 1, TILE, 2);
      return;
    }
    case 5:
      drawSprite(ctx, SPIKES, { h: c.hazard }, x, y);
      return;
    case 6:
      drawSprite(ctx, RUBBLE, RUBBLE_PALETTE, x, y);
      return;
    case 7: // gate: a striped door
      rect(ctx, c.beltDark, x + 1, y, 6, TILE);
      [0, 4].forEach((dy) => rect(ctx, c.accent, x + 2, y + dy, 4, 2));
      return;
    case 16: // the same gate, drawn up
      rect(ctx, c.beltDark, x + 1, y, 1, TILE);
      rect(ctx, c.beltDark, x + 6, y, 1, TILE);
      return;
    case 17: {
      // horn: a bell set into the floor
      const [rim, deep] = [breath.kind === "Blow" ? WHITE : breath.kind === "Swell" && breath.done > 0.5 ? c.accent : c.floor, "#1a0e04"];
      rect(ctx, rim, x, y, TILE, 2);
      rect(ctx, deep, x, y + 2, TILE, 1);
      rect(ctx, c.floorDark, x + 1, y + 3, TILE - 2, 3);
      if (breath.kind === "Blow") [1, 4, 6].forEach((dx, i) => rect(ctx, "#ffe6b0", x + dx, y - 6 - breath.done * 34 - i * 5, 1, 5));
      return;
    }
    case 18: {
      // molten metal: a slow, bright surface
      rect(ctx, "#a85a10", x, y, TILE, TILE);
      range(TILE).forEach((px) => rect(ctx, "#ffd060", x + px, y + 1 + Math.round(Math.sin((x + px) * 0.4 + tick * 0.06)), 1, 2));
      return;
    }
    case 19:
      drawSprite(ctx, ICE, ICE_PALETTE, x, y);
      return;
    case 20: // cylinder of a steam hammer
      rect(ctx, "#1a644c", x, y, TILE, TILE);
      rect(ctx, "#2f8a6a", x + (home % 16 === 8 ? 2 : 6), y, 1, TILE);
      return;
    default: {
      if (code >= 8 && code <= 15) {
        // Crumbling floor sinks: its rows slide down one pixel per stage, emptying from the top.
        const stage = code - 8;
        rect(ctx, c.crumble, x, y + stage, TILE, Math.max(0, 2 - Math.max(0, stage - 6)));
        if (stage < 6) rect(ctx, c.floorDark, x, y + stage + 2, TILE, Math.min(2, 6 - stage));
        [...Array(TILE).keys()]
          .filter((px) => noise(home + px, y) < 0.25)
          .forEach((px) => rect(ctx, c.bg, x + px, y + stage, 1, 1));
      }
    }
  }
};

// ── Actors ──────────────────────────────────────────────────────────────────

const drawPlayer = (ctx: CanvasRenderingContext2D, p: Scene["player"]): void => {
  const sprite: Sprite =
    p.pose === "Air" ? MINER.air : p.pose === "Walk" ? (Math.floor(p.x / 4) % 2 === 0 ? MINER.walkA : MINER.walkB) : MINER.stand;
  drawSprite(ctx, sprite, MINER_PALETTE, p.x, p.y, p.facing === "Left");
};

const drawGuardian = (ctx: CanvasRenderingContext2D, g: Scene["guardians"][number], tick: number): void => {
  const frame = Math.floor(tick / 8) % 2;
  const mirror = g.facing === "Left";
  switch (g.look) {
    case "Rockling":
      drawSprite(ctx, ROCKLING[frame] ?? ROCKLING[0], ROCKLING_PALETTE, g.x, g.y, mirror);
      return;
    case "Drillbot":
      drawSprite(ctx, DRILLBOT[Math.floor(tick / 4) % 2] ?? DRILLBOT[0], DRILLBOT_PALETTE, g.x, g.y, mirror);
      return;
    case "Lampmoth":
      drawSprite(ctx, LAMPMOTH[Math.floor(tick / 5) % 2] ?? LAMPMOTH[0], LAMPMOTH_PALETTE, g.x, g.y);
      return;
    case "Cart":
      drawSprite(ctx, CART[Math.floor(tick / 6) % 2] ?? CART[0], CART_PALETTE, g.x, g.y);
      return;
    default:
      assertNever(g.look);
  }
};

const drawExit = (ctx: CanvasRenderingContext2D, exit: Scene["exit"], c: Colors, tick: number): void => {
  const open = exit.lock === "Open";
  const lit = open && Math.floor(tick / 6) % 2 === 0;
  const frame = open ? (lit ? WHITE : c.accent) : DIM;
  rect(ctx, open ? "#1d2a3a" : "#15181d", exit.x, exit.y, 16, 16);
  [0, 5, 10, 15].forEach((bx) => rect(ctx, frame, exit.x + bx, exit.y + 2, 1, 14));
  rect(ctx, frame, exit.x, exit.y, 16, 2);
  rect(ctx, frame, exit.x, exit.y + 8, 16, 1);
  rect(ctx, open ? c.accent : "#444", exit.x + 6, exit.y - 0, 4, 1);
};

/** Levers and dynamite. A lit charge flashes faster as the fuse burns down. */
const drawDevices = (ctx: CanvasRenderingContext2D, s: Scene): void => {
  const open = s.latch.kind === "Open";
  s.levers.forEach((p) => drawSprite(ctx, LEVER, { r: open ? "#59ffa8" : "#ff3b30", s: "#d8d8d8", g: "#6a6a72" }, p.x, p.y, open));
  s.charges.forEach((charge) => {
    if (charge.kind === "Carried") drawSprite(ctx, DYNAMITE, DYNAMITE_PALETTE, s.player.x, s.player.y + 5);
    else if (charge.kind === "Stowed" || Math.floor(s.tick / (charge.fuse < 0.4 ? 3 : 7)) % 2 === 0) drawSprite(ctx, DYNAMITE, DYNAMITE_PALETTE, charge.x, charge.y);
  });
};

/** Powder barrels. The next one to go off flickers, faster and faster. */
const drawPowder = (ctx: CanvasRenderingContext2D, { powder, tick }: Scene): void => {
  if (powder.kind === "None") return;
  const { plunger, kegs, cord } = powder;
  drawSprite(ctx, PLUNGER[cord.kind === "Whole" ? 0 : 1], PLUNGER_PALETTE, plunger.x, plunger.y);
  const gone = cord.kind === "Whole" ? 0 : cord.kind === "Burnt" ? kegs.length : cord.gone;
  kegs.slice(gone).forEach((keg, i) => {
    drawSprite(ctx, KEG, KEG_PALETTE, keg.x, keg.y);
    if (cord.kind !== "Burning" || i > 0) return;
    rect(ctx, tick % 4 < 2 ? WHITE : "#ffb020", keg.x + 3, keg.y - 2, 2, 2);
    // How far it will reach.
    if (Math.floor(tick / (cord.spark > 0.6 ? 3 : 6)) % 2 === 0) [-26, 32].forEach((dx) => rect(ctx, "#ff3018", keg.x + dx, keg.y + 7, 2, 2));
  });
};

/** A bucket on two cables from a rail. */
const drawCrane = (ctx: CanvasRenderingContext2D, crane: Scene["crane"], c: Colors): void => {
  if (crane.kind === "None") return;
  const { x, y, min, max } = crane;
  rect(ctx, c.beltDark, min - 4, y - 32, max - min + 32, 2);
  rect(ctx, c.belt, x + 9, y - 32, 6, 3);
  [2, 21].forEach((dx) => rect(ctx, c.belt, x + dx, y - 29, 1, 29));
  rect(ctx, c.belt, x + 2, y - 30, 20, 1);
  rect(ctx, c.accent, x, y, 24, 2);
  range(4).forEach((i) => rect(ctx, c.beltDark, x + 1 + i, y + 2 + i, 22 - 2 * i, 1));
};

/** The steps of the man engine. An arrow on each shows where it goes next: gold for up, blue for down. */
const drawEngine = (ctx: CanvasRenderingContext2D, engine: Scene["engine"], c: Colors): void => {
  if (engine.kind === "None") return;
  const { x, top, bottom, wide, stroke, raised, left } = engine;
  const rods = [
    { at: x, up: raised, way: left },
    { at: x + wide, up: stroke - raised, way: left === "Up" ? "Down" : "Up" },
  ] as const;
  rods.forEach(({ at, up, way }) => {
    rect(ctx, "#5a3a22", at + 7, top - 8, 2, bottom - top + 8);
    range((bottom - top) / stroke).forEach((k) => {
      const y = Math.round(bottom - k * stroke - up);
      rect(ctx, "#a8703c", at + 1, y, wide - 2, 2);
      rect(ctx, c.floorDark, at + 1, y + 2, wide - 2, 1);
      const color = way === "Up" ? c.accent : "#4fb4ff";
      range(3).forEach((i) => rect(ctx, color, at + 7 - i, y + (way === "Up" ? 4 + i : 6 - i), 2 + 2 * i, 1));
    });
  });
};

/** The head of a steam hammer. The floor glows before it falls. */
const drawHammer = (ctx: CanvasRenderingContext2D, { x, y, lift, blow }: Hammer, c: Colors, tick: number): void => {
  const hot = blow.kind === "Fall" || blow.kind === "Down" || (blow.kind === "Warn" && Math.floor(tick / 4) % 2 === 0);
  if (hot) rect(ctx, "#ff3018", x, y, 16, 3);
  rect(ctx, c.beltDark, x + 7, y - 28, 2, 18 - lift);
  rect(ctx, c.belt, x, y - lift - 10, 16, 8);
  rect(ctx, c.beltDark, x, y - lift - 4, 16, 1);
  range(4).forEach((i) => rect(ctx, i % 2 === 0 ? c.accent : "#1a1510", x + i * 4, y - lift - 2, 4, 2));
};

// ── Screens ─────────────────────────────────────────────────────────────────

const drawHud = (ctx: CanvasRenderingContext2D, s: Scene, c: Colors, hiScore: number, sound: string): void => {
  rect(ctx, "#000", 0, PLAY_H, SCREEN_W, SCREEN_H - PLAY_H);
  rect(ctx, c.band, 0, PLAY_H, SCREEN_W, 9);
  const title = `${s.level + 1}/${s.levelCount}  ${s.name}`;
  const side = Math.floor((SCREEN_W - textWidth(title)) / 2) - 8;
  [4, SCREEN_W - 4 - side].forEach((x) => border(ctx, s.culture, x, PLAY_H + 1, side, c.mortar));
  drawText(ctx, title, SCREEN_W / 2, PLAY_H + 2, WHITE, { align: "center" });

  const frac = s.airMax > 0 ? s.air / s.airMax : 0;
  drawText(ctx, "AIR", 6, PLAY_H + 14, WHITE);
  rect(ctx, "#2a2a2a", 22, PLAY_H + 14, 228, 5);
  rect(ctx, frac < 0.2 ? "#ff4040" : frac < 0.5 ? "#ffb040" : "#40e0ff", 22, PLAY_H + 14, Math.round(228 * frac), 5);

  drawText(ctx, `SCORE ${String(s.score).padStart(6, "0")}`, 6, PLAY_H + 26, WHITE);
  drawText(ctx, `HI ${String(Math.max(hiScore, s.score)).padStart(6, "0")}`, SCREEN_W - 6, PLAY_H + 26, WHITE, {
    align: "right",
  });
  [...Array(Math.max(0, s.lives - 1)).keys()].forEach((i) => drawSprite(ctx, MINER.stand, MINER_PALETTE, 6 + i * 12, PLAY_H + 38));
  const charge = s.charges.find((c) => c.kind !== "Stowed");
  if (s.powder.kind === "Laid" && s.powder.cord.kind !== "Burnt")
    drawText(ctx, s.powder.cord.kind === "Whole" ? "PUSH THE BOX TO SET OFF THE BARRELS" : "KEEP AWAY FROM THE BARRELS!", SCREEN_W / 2, PLAY_H + 42, "#ffd23f", { align: "center" });
  if (s.engine.kind === "Running") drawText(ctx, "STEP ACROSS EACH TIME THE STEPS STOP", SCREEN_W / 2, PLAY_H + 42, "#ffd23f", { align: "center" });
  if (charge) drawText(ctx, charge.kind === "Lit" ? "FUSE LIT: RUN!" : "DYNAMITE: WALK INTO THE RUBBLE", SCREEN_W / 2, PLAY_H + 42, "#ffd23f", { align: "center" });
  drawText(ctx, sound, SCREEN_W - 6, SCREEN_H - 8, DIM, { align: "right" });
};

/** A round cavern is wider than the screen: everything where it is while the player is in the middle. */
const centred = (s: Scene): Scene => {
  if (s.space.kind !== "Round") return s;
  const at = <P extends Point>(p: P): P => ({ ...p, x: (SCREEN_W - TILE) / 2 + across(s, s.player.x, p.x) });
  return {
    ...s,
    items: s.items.map(at),
    exit: at(s.exit),
    guardians: s.guardians.map(at),
    levers: s.levers.map(at),
    charges: s.charges.map((c) => (c.kind === "Carried" ? c : at(c))),
    powder: s.powder.kind === "None" ? s.powder : { ...s.powder, plunger: at(s.powder.plunger), kegs: s.powder.kegs.map(at) },
    player: at(s.player),
  };
};

const drawScene = (ctx: CanvasRenderingContext2D, turned: Scene): void => {
  const c = THEMES[turned.theme];
  const s = centred(turned);
  const column = (col: number): number => (s.space.kind === "Round" ? (SCREEN_W - TILE) / 2 + across(turned, turned.player.x, col * TILE) : col * TILE);
  rect(ctx, c.bg, 0, 0, SCREEN_W, PLAY_H);
  // A tall cavern scrolls behind the score panel, which is drawn afterwards.
  ctx.save();
  ctx.translate(0, -scrollOf(turned));
  drawDecor(ctx, s.culture, s.tick);
  s.tiles.forEach((code, i) => {
    const x = column(i % s.cols);
    if (x > -TILE && x < SCREEN_W) drawTile(ctx, code, x, Math.floor(i / s.cols) * TILE, (i % s.cols) * TILE, c, s);
  });
  drawCrane(ctx, s.crane, c);
  drawEngine(ctx, s.engine, c);
  s.hammers.forEach((h) => drawHammer(ctx, h, c, s.tick));
  drawExit(ctx, s.exit, c, s.tick);
  s.items.forEach((item, i) => {
    const color = CRYSTAL_COLORS[(Math.floor(s.tick / 8) + i) % CRYSTAL_COLORS.length] ?? WHITE;
    drawSprite(ctx, CRYSTAL, { c: color, C: WHITE }, item.x, item.y);
  });
  drawDevices(ctx, s);
  drawPowder(ctx, s);
  s.guardians.forEach((g) => drawGuardian(ctx, g, s.tick));
  drawPlayer(ctx, s.player);
  ctx.restore();
};

const panel = (ctx: CanvasRenderingContext2D, lines: readonly (readonly [string, string])[], y: number): void => {
  const h = lines.length * 9 + 8;
  rect(ctx, "rgba(0,0,0,0.8)", 24, y, SCREEN_W - 48, h);
  lines.forEach(([text, color], i) => drawText(ctx, text, SCREEN_W / 2, y + 6 + i * 9, color, { align: "center" }));
};

/** Which controls the on-screen hints name. */
export type Hints = "keys" | "touch" | "pad";

export const hintsFor = ({ touch, gamepad }: RenderContext): Hints => (touch ? "touch" : gamepad ? "pad" : "keys");

const HELP: Readonly<Record<Hints, readonly string[]>> = {
  touch: ["LEFT THUMB: MOVE    RIGHT THUMB: JUMP", "HOLD A DIRECTION AND TAP JUMP", "TO JUMP SIDEWAYS", "TAP TO START"],
  keys: ["ARROWS / A D: MOVE    SPACE / UP: JUMP", "PRACTICE: 1-6    M: SOUND    N: MUSIC", "F: FULLSCREEN    T: TOUCH CONTROLS", "PRESS SPACE TO START"],
  pad: ["D-PAD / STICK: MOVE    A / B: JUMP", "PRACTICE: 1-6    M: SOUND    N: MUSIC", "F: FULLSCREEN    T: TOUCH CONTROLS", "PRESS A OR START"],
};

/** The button that continues, for short prompts. */
const PRESS: Readonly<Record<Hints, string>> = { touch: "TAP", keys: "SPACE", pad: "A" };

const drawTitle = (ctx: CanvasRenderingContext2D, levels: readonly string[], now: number, hints: Hints): void => {
  rect(ctx, "#0b0d14", 0, 0, SCREEN_W, SCREEN_H);
  drawText(ctx, "AIR POCKET", SCREEN_W / 2, 18, "#ffd23f", { scale: 3, align: "center" });
  drawText(ctx, "A SHIFT IN SIX CAVERNS", SCREEN_W / 2, 40, DIM, { align: "center" });
  drawSprite(ctx, MINER.stand, MINER_PALETTE, 40, 56);
  drawSprite(ctx, CRYSTAL, { c: "#7dfcff", C: WHITE }, 60, 64);
  drawSprite(ctx, LAMPMOTH[Math.floor(now / 200) % 2] ?? LAMPMOTH[0], LAMPMOTH_PALETTE, 200, 60);
  drawText(ctx, "GRAB EVERY CRYSTAL, THEN", SCREEN_W / 2, 60, WHITE, { align: "center" });
  drawText(ctx, "RIDE THE LIFT OUT", SCREEN_W / 2, 68, WHITE, { align: "center" });
  drawText(ctx, "BEFORE YOUR AIR RUNS OUT.", SCREEN_W / 2, 76, WHITE, { align: "center" });
  levels.forEach((name, i) => drawText(ctx, `${i + 1}. ${name}`, SCREEN_W / 2, 87 + i * 8, "#9effa0", { align: "center" }));
  const help = HELP[hints];
  help.slice(0, 3).forEach((line, i) => drawText(ctx, line, SCREEN_W / 2, 136 + i * 9, DIM, { align: "center" }));
  if (Math.floor(now / 500) % 2 === 0) drawText(ctx, help[3] ?? "", SCREEN_W / 2, 172, WHITE, { align: "center" });
};

export type RenderContext = {
  readonly now: number;
  readonly hiScore: number;
  readonly muted: boolean;
  readonly music: MusicLevel;
  /** Touch layout: hints name taps and on-screen buttons instead of keys. */
  readonly touch: boolean;
  /** A game controller is connected: hints name its buttons (unless touch is on). */
  readonly gamepad: boolean;
};

const MUSIC_LABEL: Readonly<Record<MusicLevel, string>> = { Normal: "ON", Low: "LOW", Off: "OFF" };

export const soundLabel = ({ muted, music, touch }: RenderContext): string =>
  `${touch ? "" : "M: "}SOUND ${muted ? "OFF" : "ON"}  ${touch ? "" : "N: "}MUSIC ${muted ? "OFF" : MUSIC_LABEL[music]}`;

export const render = (ctx: CanvasRenderingContext2D, view: View, rc: RenderContext): void => {
  const { now, hiScore } = rc;
  switch (view.kind) {
    case "Title":
      drawTitle(ctx, view.levels, now, hintsFor(rc));
      return;
    case "GameOver":
      rect(ctx, "#000", 0, 0, SCREEN_W, SCREEN_H);
      drawText(ctx, "GAME OVER", SCREEN_W / 2, 60, "#ff5a5a", { scale: 3, align: "center" });
      drawText(ctx, `SCORE ${view.score}`, SCREEN_W / 2, 96, WHITE, { align: "center" });
      drawText(ctx, `HI ${Math.max(hiScore, view.score)}`, SCREEN_W / 2, 106, DIM, { align: "center" });
      if (Math.floor(now / 500) % 2 === 0) drawText(ctx, hintsFor(rc) === "touch" ? "TAP" : `PRESS ${PRESS[hintsFor(rc)]}`, SCREEN_W / 2, 140, WHITE, { align: "center" });
      return;
    case "Playing":
    case "Dying":
    case "Completing":
    case "Victory": {
      drawScene(ctx, view);
      drawHud(ctx, view, THEMES[view.theme], hiScore, soundLabel(rc));
      if (view.kind === "Dying" && Math.floor(now / 80) % 2 === 0) rect(ctx, "rgba(255,40,40,0.45)", 0, 0, SCREEN_W, PLAY_H);
      if (view.kind === "Completing") panel(ctx, [["LIFT ACTIVATED", WHITE], ["COUNTING AIR...", DIM]], 44);
      if (view.kind === "Victory")
        panel(ctx, [["ALL CAVERNS CLEARED!", "#ffd23f"], [`SCORE ${view.score}`, WHITE], [`${PRESS[hintsFor(rc)]}: ANOTHER SHIFT`, DIM]], 40);
      return;
    }
    default:
      assertNever(view);
  }
};
