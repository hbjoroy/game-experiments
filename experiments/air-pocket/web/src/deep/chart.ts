// The map of a cavern that is more than one picture: of a round one all of it unrolled, the player always in the
// middle, to show what is behind the tower; of a tall one everything from the roof to the bottom. In the pixels the
// game began with.
import { across, type Point, type Scene } from "../types";

/** Page pixels per tile, by how much room there is. */
const scaleFor = (width: number, height: number): number => (height < 500 ? 3 : width >= 1100 ? 5 : width >= 700 ? 4 : Math.max(3, Math.floor((width - 24) / 64)));

/** The same for a tall one, which has to fit beside the picture. */
const smallFor = (width: number, height: number): number => (height < 800 || width < 1500 ? 3 : 4);

const TILES: Readonly<Record<number, string>> = { 1: "#e08a48", 2: "#4a7a68", 19: "#8fdcf4" };
const DEEP_TILES: Readonly<Record<number, string>> = { 1: "#5fa4f4", 2: "#5a4038", 3: "#a8b4c4", 4: "#a8b4c4", 20: "#2f8a6a" };
/** What fills its whole tile. */
const SOLID = new Set([19, 20]);

export const createChart = (canvas: HTMLCanvasElement) => {
  const c = canvas.getContext("2d");
  let drawn = "";
  const draw = (s: Scene, unit: number, seen: number): void => {
    if (!c) return;
    const u = unit;
    const round = s.space.kind === "Round";
    const x = (px: number): number => Math.round((round ? s.cols / 2 - 0.5 + across(s, s.player.x, px) / 8 : px / 8) * u);
    const colors = round ? TILES : DEEP_TILES;
    const box = (color: string, left: number, row: number, w: number, h: number): void => {
      c.fillStyle = color;
      c.fillRect(left, Math.round(row * u), Math.max(1, Math.round(w * u)), Math.max(1, Math.round(h * u)));
    };
    const dot = (color: string, p: Point, w = 1, h = 1): void => box(color, x(p.x), p.y / 8, w, h);
    c.clearRect(0, 0, canvas.width, canvas.height);
    if (round) {
      // What the picture shows.
      c.fillStyle = "rgba(159, 240, 208, 0.16)";
      c.fillRect(Math.round((s.cols / 2 - seen) * u), 0, Math.round(2 * seen * u), canvas.height);
    }
    s.tiles.forEach((code, i) => {
      const [col, row] = [i % s.cols, Math.floor(i / s.cols)];
      if (code !== 0) box(colors[code] ?? "#b07a50", x(col * 8), row, 1, SOLID.has(code) ? 1 : 0.4);
    });
    if (s.engine.kind === "Running") {
      const { x: left, top, bottom, wide, stroke, raised } = s.engine;
      [[left, raised], [left + wide, stroke - raised]].forEach(([at = 0, up = 0]) => {
        for (let y = bottom; y > top; y -= stroke) dot("#ffc62e", { x: at + 2, y: y - up }, wide / 8 - 0.5, 0.4);
      });
    }
    s.hammers.forEach((h) => dot("#e8eef4", { x: h.x, y: h.y - h.lift - 8 }, 2, 1));
    if (s.works === "Belts") s.levers.forEach((p) => dot("#ff9a4a", p, 1, 1));
    s.items.forEach((p) => dot("#7dfcff", { x: p.x + 2, y: p.y + 2 }, 0.6, 0.6));
    if (s.powder.kind === "Laid") {
      const { plunger, kegs, cord } = s.powder;
      const gone = cord.kind === "Whole" ? 0 : cord.kind === "Burnt" ? kegs.length : cord.gone;
      const blink = cord.kind === "Burning" && Math.floor(s.tick / 8) % 2 === 0;
      kegs.slice(gone).forEach((p, i) => dot(blink && i === 0 ? "#fff0c0" : "#ff5a30", p));
      if (cord.kind === "Whole") dot("#ff5a30", { x: plunger.x, y: plunger.y + 4 }, 1, 0.5);
    }
    s.guardians.forEach((g) => dot(g.look === "Cart" ? "#ffe6a0" : "#c79bff", g, g.look === "Cart" ? 2 : 1, g.look === "Drillbot" ? 2 : 1));
    dot(s.exit.lock === "Open" && Math.floor(s.tick / 12) % 2 === 0 ? "#ffffff" : "#59ffa8", s.exit, 2, 2);
    dot("#ffe14d", s.player, 1, 2);
  };
  return {
    /** `seen`: how many tiles to each side the picture shows. */
    update: (s: Scene, seen: number): void => {
      const round = s.space.kind === "Round";
      const shown = round || s.space.kind === "Tall";
      canvas.classList.toggle("shown", shown);
      canvas.classList.toggle("beside", shown && !round);
      // It is small: ten times a second will do.
      const key = `${s.level} ${Math.floor(s.tick / 6)} ${s.items.length} ${window.innerWidth} ${window.innerHeight}`;
      if (!shown || key === drawn) return;
      drawn = key;
      const scale = (round ? scaleFor : smallFor)(window.innerWidth, window.innerHeight);
      const unit = scale * Math.min(3, Math.ceil(devicePixelRatio));
      // The ground needs no more than a line.
      const [w, h] = [s.cols * unit, (s.rows - 1) * unit + Math.ceil(unit * 0.5)];
      if (canvas.width !== w || canvas.height !== h) Object.assign(canvas, { width: w, height: h });
      canvas.style.width = `${s.cols * scale}px`;
      // What is written below it has to know how high it is.
      canvas.parentElement?.style.setProperty("--map", `${Math.round(h / (unit / scale)) + 8}px`);
      draw(s, unit, Math.min(seen, s.cols / 4));
    },
  };
};
