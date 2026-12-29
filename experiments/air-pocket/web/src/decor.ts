// What a cavern owes to the place its tune comes from: a dim picture behind the pixel caverns and a
// border in the score panel. Kept darker than anything that matters for play.
import { drawSprite, type Sprite } from "./sprites";
import { assertNever, type Culture } from "./types";

const [W, H] = [256, 128];

type Ctx = CanvasRenderingContext2D;
const rect = (c: Ctx, color: string, x: number, y: number, w: number, h: number): void => {
  c.fillStyle = color;
  c.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
};
const range = (n: number): readonly number[] => [...Array(n).keys()];
/** Repeatable values in [0, 1). */
const scatter = (i: number): number => (Math.sin(i * 127.1 + 3.7) * 43758.5453) % 1 + (Math.sin(i * 127.1 + 3.7) < 0 ? 1 : 0);

// ── Norway: a mine that opens on a fjord ────────────────────────────────────

const STAVE_CHURCH: Sprite = [
  "...............t...............",
  "...............t...............",
  "..............ttt..............",
  "..............ttt..............",
  ".............ttttt.............",
  "............ttttttt............",
  ".............twtwt.............",
  "..........t..ttttt..t..........",
  "...........ttttttttt...........",
  "..........ttttttttttt..........",
  ".........ttttttttttttt.........",
  "............ttttttt............",
  ".......t....twttwtt....t.......",
  "........ttttttttttttttt........",
  ".......ttttttttttttttttt.......",
  "......ttttttttttttttttttt......",
  ".....ttttttttttttttttttttt.....",
  "........ttttttttttttttt........",
  "....t...twttwttttwttwtt...t....",
  ".....ttttttttttttttttttttt.....",
  "....ttttttttttttttttttttttt....",
  "...ttttttttttttttttttttttttt...",
  "......ttttttttttttttttttt......",
  "......twttwtttwwwtttwttwt......",
  "......ttttttttwwwttttttttt.....",
  "......ttttttttwwwtttttttt......",
];

/** The mouth of the mine, left and right of the middle at a given height. */
const mouth = (y: number, side: -1 | 1): number => {
  const t = (y - 66) / 58;
  return 128 + side * (104 * Math.sqrt(Math.max(0, 1 - t * t * t * t)) + Math.round(scatter(Math.floor(y / 5) + (side > 0 ? 90 : 0)) * 9));
};
const HORIZON = 98;
const peak = (x: number, at: number, height: number, steep: number): number => height - Math.abs(x - at) * steep;

const fjord = (c: Ctx): void => {
  range(110).forEach((i) => {
    const y = 12 + i;
    const [left, right] = [mouth(y, -1), mouth(y, 1)];
    rect(c, y < HORIZON ? (y < 50 ? "#080e18" : "#0b1420") : "#0a1622", left, y, right - left, 1);
  });
  c.globalCompositeOperation = "source-atop"; // from here on only inside the mouth
  range(46).forEach((i) => rect(c, i % 5 === 0 ? "#56657a" : "#2a3648", 26 + scatter(i) * 204, 14 + scatter(i + 200) * 44, 1, 1));
  const ranges = [
    { color: "#152234", snow: "#3a4a60", top: (x: number) => Math.max(peak(x, 60, 52, 0.8), peak(x, 118, 60, 1), peak(x, 200, 56, 0.75), 16) },
    { color: "#0e1826", snow: "#26344a", top: (x: number) => Math.max(peak(x, 28, 46, 0.7), peak(x, 92, 30, 0.6), peak(x, 236, 44, 0.65), 6) },
  ];
  ranges.forEach(({ color, snow, top }) =>
    range(W).forEach((x) => {
      const h = top(x) + scatter(Math.floor(x / 3)) * 3;
      rect(c, color, x, HORIZON - h, 1, h);
      if (h > 34) rect(c, snow, x, HORIZON - h, 1, (h - 34) * 0.55 + scatter(x) * 3);
    }),
  );
  // The shore, the church on it, and its lights in the water.
  range(76).forEach((i) => rect(c, "#0a0f12", 150 + i, HORIZON - Math.min(7, i / 3, (76 - i) / 3), 1, 9));
  drawSprite(c, STAVE_CHURCH, { t: "#1d1510", w: "#a8722a" }, 171, HORIZON - 32);
  [178, 184, 192].forEach((x, i) => rect(c, "#3c2c18", x, HORIZON + 6 + i * 3, 5, 1));
  range(26).forEach((i) => rect(c, "#13263a", 30 + scatter(i + 50) * 190, HORIZON + 2 + scatter(i + 90) * 20, 4 + scatter(i) * 9, 1));
  c.globalCompositeOperation = "source-over";
};

/** Northern lights: curtains that drift along, above the mountains. */
const aurora = (c: Ctx, tick: number): void =>
  range(84).forEach((i) => {
    const x = 44 + i * 2;
    const wave = Math.sin(x * 0.045 + tick * 0.006) * 7 + Math.sin(x * 0.11 - tick * 0.009) * 3;
    const strength = 0.5 + 0.5 * Math.sin(x * 0.07 + tick * 0.013) * Math.sin(x * 0.021 - tick * 0.004);
    const length = 6 + strength * 12;
    c.globalAlpha = 0.1 + strength * 0.2;
    rect(c, "#39d98a", x, 26 + wave, 2, length);
    rect(c, "#7a5ad0", x, 26 + wave - 4, 2, 4);
    c.globalAlpha = 1;
  });

// ── Greece: a colonnade over the sea ────────────────────────────────────────

const AMPHORA: Sprite = [
  "...aaaa...", "....aa....", ".a.aaaa.a.", "a..aaaa..a", "a.aaaaaa.a", ".aaaaaaaa.", "aakakakakk", "aaaaaaaaaa",
  "akkkkkkkka", "aaaaaaaaaa", ".aaaaaaaa.", "..aaaaaa..", "..aaaaaa..", "...aaaa...", "....aa....", "...aaaa...",
];
const OLIVE: Sprite = [
  "..b.....", ".lbl....", "..bbl...", ".l.b.l..", "..lbo...", ".l.bb.l.", "..o.bl..", "...lb...", "..l.b.l.", "....bl..", "...lbo..", "....b...", "...l.l..",
];
const COLUMNS = [20, 64, 108, 152, 196, 236] as const;

const temple = (c: Ctx): void => {
  rect(c, "#081a1c", 8, 34, W - 16, 62);
  rect(c, "#0a2228", 8, 96, W - 16, 24);
  // Moon, and a village on the hill across the bay.
  c.fillStyle = "#4e5e52";
  c.beginPath();
  c.arc(131, 52, 7, 0, 7);
  c.fill();
  const hill = (x: number): number => 34 * Math.pow(Math.max(0, Math.sin(((x - 158) / 90) * Math.PI)), 0.7);
  range(90).forEach((i) => rect(c, "#0c1a18", 158 + i, 96 - hill(158 + i), 1, hill(158 + i)));
  [0.9, 0.62, 0.34].forEach((up, row) =>
    range(9).forEach((i) => {
      const x = 172 + i * 7 + row * 3;
      const y = 96 - hill(x + 3) * up;
      if (scatter(i + row * 20) < 0.2) return;
      rect(c, i % 2 === 0 ? "#2b3b3a" : "#243231", x, y, 6, 6);
      if (scatter(i + row * 31) > 0.62) rect(c, "#1e4664", x + 1, y - 2, 4, 2);
      if (scatter(i + row * 47) > 0.4) rect(c, "#75622c", x + 2, y + 2, 1, 2);
    }));
  COLUMNS.forEach((x) => {
    range(80).forEach((i) => {
      const half = 5 + Math.round(i / 40); // columns taper towards the top
      rect(c, "#12281b", x - half, 40 + i, half * 2, 1);
      [-3, 0, 3].forEach((dx) => rect(c, "#0b1a11", x + dx, 40 + i, 1, 1));
      rect(c, "#1b3a28", x - half, 40 + i, 1, 1);
    });
    rect(c, "#1b3a28", x - 9, 34, 18, 3);
    rect(c, "#12281b", x - 7, 37, 14, 3);
    rect(c, "#1b3a28", x - 9, 117, 18, 3);
  });
  // The beam they carry, with its key pattern.
  rect(c, "#12281b", 8, 16, W - 16, 18);
  rect(c, "#1b3a28", 8, 16, W - 16, 1);
  rect(c, "#1b3a28", 8, 33, W - 16, 1);
  border(c, "Greek", 10, 21, W - 20, "#254d36");
  drawSprite(c, AMPHORA, { a: "#2a1c12", k: "#140f0a" }, 81, 104);
  drawSprite(c, AMPHORA, { a: "#2a1c12", k: "#140f0a" }, 211, 104);
  [[34, 34], [90, 34], [166, 34], [221, 34]].forEach(([x = 0, y = 0], i) =>
    drawSprite(c, OLIVE, { b: "#33402a", l: "#2f5a36", o: "#4a3a56" }, x, y, i % 2 === 1));
};

/** Moonlight on the water. */
const glitter = (c: Ctx, tick: number): void =>
  range(16).forEach((i) => {
    const twinkle = Math.sin(tick * 0.03 + i * 2.4);
    if (twinkle > -0.2) rect(c, twinkle > 0.6 ? "#4e6a60" : "#25443e", 131 - 2 - i * 0.5 + Math.sin(i * 1.9) * (3 + i * 0.4), 97 + i * 1.4, 4 + i * 0.6, 1);
  });

// ── The Arab world: arches and lanterns ─────────────────────────────────────

/** Where the lamps of Furnace Deep hang: middle (in tiles, 0 is the middle of the cavern) and the map row
 *  of the catwalk below. The 3D view hangs its lanterns in the same places. */
export const LAMPS: readonly (readonly [x: number, row: number])[] = [
  [-9.4, 12], [8.6, 12], [-14.6, 9], [14.6, 9], [-9.6, 6], [9.6, 6], [-13.6, 3], [13.4, 3], [-5, 15], [5, 15], [12, 15],
];
const LANTERN: Sprite = ["...b...", "..bbb..", ".bbbbb.", ".bgrgb.", ".brgrb.", ".bgrgb.", "..bbb..", "...b..."];

const arcade = (c: Ctx): void => {
  rect(c, "#200a07", 8, 24, W - 16, 96);
  range(5).forEach((i) => {
    const x = 32 + i * 48;
    // A round arch that closes in again below its middle, with striped stones.
    range(23).forEach((k) => {
      const a = ((k - 11) / 11) * 2.15 - Math.PI / 2;
      c.strokeStyle = k % 2 === 0 ? "#451a10" : "#5e3320";
      c.lineWidth = 6;
      c.beginPath();
      c.arc(x, 62, 19, a - 0.1, a + 0.1);
      c.stroke();
    });
    c.fillStyle = "#0d0403";
    c.beginPath();
    c.arc(x, 62, 16, 0, 7);
    c.fill();
    rect(c, "#0d0403", x - 13, 70, 26, 50);
    [-17, 14].forEach((dx) => rect(c, "#451a10", x + dx, 76, 3, 44));
    [-18, 13].forEach((dx) => rect(c, "#5e3320", x + dx, 73, 5, 3));
  });
  border(c, "Arabic", 10, 28, W - 20, "#5e3320");
};

const lanterns = (c: Ctx, tick: number): void =>
  LAMPS.forEach(([x, row], i) => {
    const [px, py] = [Math.round((x + 16) * 8), (row - 2) * 8];
    c.globalAlpha = 0.1 + 0.03 * Math.sin(tick * 0.09 + i * 2);
    c.fillStyle = "#ffb040";
    c.beginPath();
    c.arc(px, py + 4, 11, 0, 7);
    c.fill();
    c.globalAlpha = 1;
    rect(c, "#4a3010", px, py - 4, 1, 4);
    drawSprite(c, LANTERN, { b: "#8a5a1c", g: "#e0902c", r: "#a83a1c" }, px - 3, py);
  });

// ── The Balkans: an old bridge at night ─────────────────────────────────────

const bridge = (c: Ctx): void => {
  rect(c, "#070b1c", 8, 24, W - 16, 96);
  range(26).forEach((i) => rect(c, "#26304e", 10 + scatter(i) * 236, 26 + scatter(i + 40) * 40, 1, 1));
  // Hills with a few houses under tiled roofs.
  range(W - 16).forEach((i) => {
    const y = 62 + Math.sin(i * 0.035) * 9 + Math.sin(i * 0.09 + 2) * 4;
    rect(c, "#0d142a", 8 + i, y, 1, 120 - y);
  });
  [22, 38, 56, 196, 214, 232].forEach((x, i) => {
    const y = 60 + (i % 3) * 5;
    rect(c, "#1a2038", x - 5, y, 10, 9);
    range(4).forEach((k) => rect(c, "#3a1c1a", x - 7 + k, y - k, 14 - 2 * k, 1));
    rect(c, "#6a4a1c", x - 2, y + 3, 2, 3);
  });
  // One tall arch, and molten brass below it.
  rect(c, "#3a2408", 8, 112, W - 16, 8);
  range(161).forEach((i) => {
    const x = i - 80;
    const top = 44 + Math.abs(x) * 0.12;
    const arch = Math.abs(x) < 54 ? 52 + (1 - Math.sqrt(1 - (x / 54) ** 2)) * 60 : 118;
    rect(c, "#23243a", 128 + x, top, 1, arch - top);
    rect(c, "#34344c", 128 + x, top, 1, 2);
    if (Math.abs(x) < 54) rect(c, "#34344c", 128 + x, arch - 3, 1, 3);
  });
};

const festoon = (c: Ctx, tick: number): void =>
  range(27).forEach((i) => {
    const t = i / 26;
    const lit = (Math.floor(tick / 33) + i) % 3 === 0;
    rect(c, lit ? "#a06a24" : "#4a3012", 14 + t * 226, 30 + Math.abs(Math.sin(t * Math.PI * 3)) * 9, 2, 2);
  });

// ── Russia: a hall of malachite in the snow ─────────────────────────────────

/** A log house with a carved window frame. */
const IZBA: Sprite = [
  "............w............", "...........wbw...........", "..........wbbbw..........", ".........wbbbbbw.........", "........wbbbbbbbw........", ".......wbbblllbbbw.......",
  "......wbbbblylbbbbw......", ".....wbbbbblllbbbbbw.....", "....wbbbbbbbbbbbbbbbw....", "...wbbbbbbbbbbbbbbbbbw...", "..wwwwwwwwwwwwwwwwwwwww..",
  "...bbbblbbbbbbbbblbbbb...", "...cccllllcccccllllccc...", "...bbblyylbbbbblyylbbb...", "...ccclyylccccclyylccc...", "...bbbllllbbbbbllllbbb...",
  "...bbblyylbbbbblyylbbb...", "...ccclyylccccclyylccc...", "...bbbllllbbbbbllllbbb...", "...ccccccccccccccccccc...", "...bbbbbbbbbbbbbbbbbbb...",
];

const snowHall = (c: Ctx): void => {
  rect(c, "#071a1c", 8, 24, W - 16, 96);
  c.fillStyle = "#42605e";
  c.beginPath();
  c.arc(196, 46, 8, 0, 7);
  c.fill();
  // Birches: pale trunks with dark marks, between hills of snow.
  range(W - 16).forEach((i) => {
    const y = 90 + Math.sin(i * 0.04 + 1) * 7 + Math.sin(i * 0.11) * 2;
    rect(c, "#0f2a2c", 8 + i, y - 10, 1, 120 - y);
    rect(c, "#17383a", 8 + i, y + 8, 1, 112 - y);
  });
  [30, 44, 66, 90, 158, 172, 206, 226].forEach((x, i) => {
    const top = 40 + scatter(i) * 14;
    rect(c, "#35504e", x, top, 2, 112 - top);
    range(8).forEach((k) => rect(c, "#0a1c1c", x + (k % 2), top + 6 + k * 8 + scatter(i * 9 + k) * 4, 1, 1));
    range(5).forEach((k) => rect(c, "#26403e", x + (k % 2 === 0 ? 2 : -4), top + 4 + k * 6, 4, 1));
  });
  drawSprite(c, IZBA, { w: "#35524f", b: "#2a1c14", c: "#1e140e", l: "#3d6a70", y: "#8a6424" }, 112, 82);
  // Pillars of banded stone, and copper arches between them.
  [16, 92, 168, 244].forEach((x) =>
    range(86).forEach((i) => {
      const band = Math.sin(i * 0.55 + Math.sin(i * 0.17 + x) * 2.2);
      rect(c, band > 0.5 ? "#1c5a48" : band > -0.4 ? "#124034" : "#0b2c25", x - 6, 34 + i, 12, 1);
    }));
  [54, 130, 206].forEach((x) =>
    range(77).forEach((i) => {
      const y = 36 - Math.sqrt(1 - ((i - 38) / 38.5) ** 2) * 14;
      rect(c, "#4a2a18", x - 38 + i, y, 1, 3);
      rect(c, "#6a4022", x - 38 + i, y, 1, 1);
    }));
  [16, 92, 168, 244].forEach((x) => [[33, 16], [36, 14], [116, 16]].forEach(([y = 0, w = 0]) => rect(c, "#5a3520", x - w / 2, y, w, 3)));
};

const snowfall = (c: Ctx, tick: number): void =>
  range(54).forEach((i) => {
    const y = 28 + ((scatter(i) * 90 + tick * (0.09 + scatter(i + 60) * 0.1)) % 90);
    rect(c, scatter(i + 7) > 0.6 ? "#5a7674" : "#33504e", 10 + ((scatter(i + 20) * 236 + Math.sin(tick * 0.012 + i) * 5 + 236) % 236), y, 1, 1);
  });

// ── Germany: a machine hall on top of its mine ──────────────────────────────

/** Where the floor of the hall is, and the end of the picture. */
const [HALL_FLOOR, DEEP] = [96, 224];

const gear = (c: Ctx, x: number, y: number, r: number, color: string, trim: string): void => {
  c.lineWidth = 3;
  c.strokeStyle = color;
  c.beginPath();
  c.arc(x, y, r, 0, 7);
  c.stroke();
  c.lineWidth = 1;
  range(4).forEach((i) => {
    const [dx, dy] = [Math.cos((i * Math.PI) / 4) * r, Math.sin((i * Math.PI) / 4) * r];
    c.beginPath();
    c.moveTo(x - dx, y - dy);
    c.lineTo(x + dx, y + dy);
    c.stroke();
  });
  c.strokeStyle = trim;
  c.beginPath();
  c.arc(x, y, r - 3, 0, 7);
  c.stroke();
  rect(c, trim, x - 2, y - 2, 4, 4);
};

const hammerHall = (c: Ctx): void => {
  // Brick, and windows with the last of the evening in them.
  rect(c, "#1e0f0d", 8, 8, W - 16, HALL_FLOOR - 8);
  range(22).forEach((row) =>
    range(20).forEach((i) => rect(c, scatter(row * 20 + i) > 0.5 ? "#281412" : "#221110", 8 + i * 12 + (row % 2) * 6, 8 + row * 4, 11, 3)));
  [34, 78, 128, 178, 222].forEach((x) => {
    range(62).forEach((i) => {
      const half = i < 12 ? Math.round(Math.sqrt(144 - (12 - i) ** 2)) : 12;
      rect(c, i < 14 ? "#2a3350" : i < 30 ? "#4a3a4e" : i < 46 ? "#6a4638" : "#7a5030", x - half, 20 + i, half * 2, 1);
    });
    [-8, -3, 3, 8].forEach((dx) => rect(c, "#120c10", x + dx, 20, 1, 62));
    [34, 46, 58, 70].forEach((y) => rect(c, "#120c10", x - 12, y, 24, 1));
  });
  gear(c, 200, 62, 26, "#12402f", "#6a5020");
  gear(c, 52, 70, 18, "#12402f", "#6a5020");
  rect(c, "#2a2e36", 8, HALL_FLOOR, W - 16, 2);
  // Below: layers of rock, seams of coal and timber.
  range(DEEP - HALL_FLOOR).forEach((i) => {
    const y = HALL_FLOOR + 2 + i;
    range(32).forEach((k) => {
      const seam = ((y + k * 0.4 + scatter(Math.floor(k / 3)) * 5) % 34) < 6;
      rect(c, seam ? "#030406" : scatter(Math.floor(y / 5) * 32 + k) > 0.6 ? "#12151c" : "#0e1016", k * 8, y, 8, 1);
    });
  });
  [120, 144, 168, 192, 216].forEach((y) =>
    [30, 78, 178, 226].forEach((x) => {
      rect(c, "#2c1c12", x, y - 20, 3, 20);
      rect(c, "#2c1c12", x - 6, y - 21, 15, 3);
      if (scatter(x + y) > 0.5) rect(c, "#7a5420", x + 5, y - 17, 2, 3);
    }));
};

/** Steam that drifts up under the roof. */
const steam = (c: Ctx, tick: number): void => {
  c.globalAlpha = 0.12;
  range(14).forEach((i) => {
    const t = (scatter(i) + tick * 0.0016) % 1;
    rect(c, "#c8d0dc", 40 + scatter(i + 30) * 170 + Math.sin(tick * 0.01 + i) * 6, 90 - t * 76, 6 + t * 8, 3 + t * 3);
  });
  c.globalAlpha = 1;
};

// ── Borders ─────────────────────────────────────────────────────────────────

/** Repeating borders, seven pixels high: the Selbu star of knitted mittens, the meander, the eight-pointed
 *  star of tiles, berries between leaves, and the links of a chain. */
const BORDERS: Readonly<Record<Culture, Sprite>> = {
  Norwegian: ["..#...#.......", ".##...##...#..", "..##.##...#.#.", "....#....#...#", "..##.##...#.#.", ".##...##...#..", "..#...#......."],
  Greek: ["#######.", "#.....#.", "#.###.#.", "#.#...#.", "#.#####.", "#.......", "########"],
  Balkan: ["#.....#.....", ".#...#.#...#", "..#.#...#.#.", "...#..#..#..", "..#.#...#.#.", ".#...#.#...#", "#.....#....."],
  Arabic: ["...#........", ".##.##......", ".#...#...#..", "#..#..#.#.#.", ".#...#...#..", ".##.##......", "...#........"],
  German: ["..##....", ".####...", "##..##..", "#....###", "##..##..", ".####...", "..##...."],
  Russian: ["..#.......#.", ".#.#..#..#..", "#...#.##.#..", "..##...##...", "..#.##.#...#", "..#..#..#.#.", ".#.......#.."],
};

/** As many whole repeats of the border as fit in `width`, in the middle of it. */
export const border = (c: Ctx, culture: Culture, x: number, y: number, width: number, color: string): void => {
  const sprite = BORDERS[culture];
  const period = sprite[0]?.length ?? 1;
  const count = Math.max(0, Math.floor(width / period));
  const from = x + Math.floor((width - count * period) / 2);
  range(count).forEach((i) => drawSprite(c, sprite, { "#": color }, from + i * period, y));
};

// ── All together ────────────────────────────────────────────────────────────

const still = (culture: Culture): ((c: Ctx) => void) => ({ Norwegian: fjord, Greek: temple, Arabic: arcade, Balkan: bridge, Russian: snowHall, German: hammerHall })[culture];
const painted = new Map<Culture, HTMLCanvasElement>();

/** The part that does not move is painted once and kept. */
const backdrop = (culture: Culture): HTMLCanvasElement => {
  const known = painted.get(culture);
  if (known) return known;
  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = culture === "German" ? DEEP : H;
  const c = canvas.getContext("2d");
  if (c) still(culture)(c);
  painted.set(culture, canvas);
  return canvas;
};

export const drawDecor = (ctx: Ctx, culture: Culture, tick: number): void => {
  ctx.drawImage(backdrop(culture), 0, 0);
  switch (culture) {
    case "Norwegian":
      aurora(ctx, tick);
      return;
    case "Greek":
      glitter(ctx, tick);
      return;
    case "Arabic":
      lanterns(ctx, tick);
      return;
    case "Balkan":
      festoon(ctx, tick);
      return;
    case "Russian":
      snowfall(ctx, tick);
      return;
    case "German":
      steam(ctx, tick);
      return;
    default:
      assertNever(culture);
  }
};
