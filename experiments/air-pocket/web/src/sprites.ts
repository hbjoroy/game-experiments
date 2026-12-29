// Original pixel art for this experiment. Each sprite is rows of palette keys; "." is transparent.
// Sprites face right; the renderer mirrors them for "Left".

export type Sprite = readonly string[];
export type Palette = Readonly<Record<string, string>>;

const MINER_TOP: Sprite = [
  "..hhhh..",
  ".hhhhhhl",
  "..ssss..",
  "..ssse..",
  "..ssss..",
  "...ss...",
  ".bbbbbb.",
  "bbbbbbbb",
  "s.bbbb.s",
  "s.bbbb.s",
  "..bbbb..",
  "..dddd..",
];

export const MINER = {
  stand: [...MINER_TOP, "..d..d..", "..d..d..", "..d..d..", ".kk..kk."],
  walkA: [...MINER_TOP, ".d....d.", ".d....d.", "d......d", "k......k"],
  walkB: [...MINER_TOP, "...dd...", "...dd...", "...dd...", "...kkk.."],
  air: [...MINER_TOP, ".dd..dd.", "dd....dd", "k......k", "........"],
} as const satisfies Record<string, Sprite>;

export const MINER_PALETTE: Palette = {
  h: "#ffd23f", l: "#ffffff", s: "#f2c094", e: "#1a1a1a", b: "#3a7bd5", d: "#2b3a55", k: "#6b4424",
};

export const ROCKLING: readonly [Sprite, Sprite] = [
  ["..rrrr..", ".rRRRRr.", ".rerrer.", "rrrrrrrr", "rRrrrrRr", ".rrrrrr.", "f.f..f.f", "........"],
  ["..rrrr..", ".rRRRRr.", ".rerrer.", "rrrrrrrr", "rRrrrrRr", ".rrrrrr.", ".f.ff.f.", "........"],
];
export const ROCKLING_PALETTE: Palette = { r: "#9c7e66", R: "#c9ab8f", e: "#ff3b3b", f: "#5a4636" };

const DRILLBOT_TOP: Sprite = [
  "...aa...", "...a....", ".mmmmmm.", ".mEmmEm.", ".mmmmmm.", "..mmmm..",
  "gggggggg", "gGggggGg", "gggggggg", "g.gggg.g", "g.gggg.g", "..gggg..",
];
export const DRILLBOT: readonly [Sprite, Sprite] = [
  [...DRILLBOT_TOP, ".oOoOoO.", "..oOoO..", "...oO...", "...Oo..."],
  [...DRILLBOT_TOP, ".OoOoOo.", "..OoOo..", "...Oo...", "...oO..."],
];
export const DRILLBOT_PALETTE: Palette = {
  a: "#ff4d6d", m: "#8aa0b8", E: "#7dfcff", g: "#6b7a8c", G: "#9fb0c4", o: "#d8d8d8", O: "#6a6a6a",
};

export const LAMPMOTH: readonly [Sprite, Sprite] = [
  ["w......w", "ww.yy.ww", "wwwyywww", ".wwyyww.", "..wyyw..", "...yy...", "..y..y..", "........"],
  ["........", "...yy...", ".wwyyww.", "wwwyywww", "ww.yy.ww", "w..yy..w", "..y..y..", "........"],
];
export const LAMPMOTH_PALETTE: Palette = { w: "#d9c7ff", y: "#ffe066" };

export const CRYSTAL: Sprite = [
  "...c....", "..cCc...", ".cCCcc..", ".cCcccc.", "..cccc..", "..ccc...", "...c....", "........",
];

export const SPIKES: Sprite = [
  "........", "...h....", "...h..h.", "..hh..h.", ".hhh.hh.", ".hhhhhh.", "hhhhhhhh", "hhhhhhhh",
];

export const RUBBLE: Sprite = [
  ".rr.rrr.", "rRrrrRRr", "rrrdrrrr", "drrrRrrd", "rrRrrrrr", "rRrrdrRr", "rrrrrrrr", "drr.rrrd",
];
export const RUBBLE_PALETTE: Palette = { r: "#a86a50", R: "#d09a7c", d: "#5a3024" };

/** Handle to the left: shut. Mirrored: open. */
export const LEVER: Sprite = [
  "r.......", "rr......", ".s......", "..s.....", "...s....", "...s....", ".gggggg.", "gggggggg",
];

export const DYNAMITE: Sprite = [
  "....y...", "...w....", "..rrrr..", "..rRrr..", "..kkkk..", "..rRrr..", "..rRrr..", "..rrrr..",
];
export const DYNAMITE_PALETTE: Palette = { r: "#e0301c", R: "#ff8a70", k: "#1a1a1a", w: "#e8d9b0", y: "#ffe066" };

/** A powder barrel with a flame painted on it, and its cord. */
export const KEG: Sprite = ["....y...", ".kkkkkk.", ".rrYrrr.", ".rYYrrr.", ".rYwYrr.", ".rrwYrr.", ".kkkkkk.", ".rrrrrr."];
export const KEG_PALETTE: Palette = { k: "#3a2a22", r: "#d0402a", Y: "#ffb020", w: "#fff0c0", y: "#e8d9b0" };
/** The box that lights the cord: before and after. */
export const PLUNGER: readonly [Sprite, Sprite] = [
  [".hhhhhh.", "...ss...", "...ss...", "...ss...", ".rrrrrr.", ".rRRRRr.", ".rrrrrr.", ".rrrrrr."],
  ["........", "........", "........", ".hhhhhh.", ".rrrrrr.", ".rRRRRr.", ".rrrrrr.", ".rrrrrr."],
];
export const PLUNGER_PALETTE: Palette = { h: "#ffd23f", s: "#d8d8d8", r: "#c8281c", R: "#ff8a70" };
export const ICE: Sprite = ["iWWiiiii", "W......i", "W.W....i", "i......i", "i....W.i", "i......i", "i......i", "iiiiiiii"];
export const ICE_PALETTE: Palette = { i: "#5ab8d8", W: "#e8fbff" };
/** Two tiles long. It rolls to the left, lamp first. */
export const CART: readonly [Sprite, Sprite] = [
  ["...g..gg..g.....", "bbbbbbbbbbbbbbbb", "ybmmmmmmmmmmmmb.", "ybmmmmmmmmmmmmb.", "..bmmmmmmmmmmb..", "..bbbbbbbbbbbb..", "...kkk....kkk...", "...kwk....kkk..."],
  ["...g..gg..g.....", "bbbbbbbbbbbbbbbb", "ybmmmmmmmmmmmmb.", "ybmmmmmmmmmmmmb.", "..bmmmmmmmmmmb..", "..bbbbbbbbbbbb..", "...kwk....kkk...", "...kkk....kwk..."],
];
export const CART_PALETTE: Palette = { g: "#39f0a0", b: "#e0a040", m: "#8a5a3a", y: "#fff6c0", k: "#5a6068", w: "#e8e8e8" };

export const drawSprite = (
  ctx: CanvasRenderingContext2D,
  sprite: Sprite,
  palette: Palette,
  x: number,
  y: number,
  mirror = false,
): void =>
  sprite.forEach((row, ry) =>
    [...row].forEach((key, rx) => {
      const color = palette[key];
      if (color === undefined) return;
      ctx.fillStyle = color;
      ctx.fillRect(x + (mirror ? row.length - 1 - rx : rx), y + ry, 1, 1);
    }),
  );
